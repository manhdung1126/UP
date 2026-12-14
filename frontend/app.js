(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const state = {
    token: null,
    userId: null,
    userTimezone: null,
    reauth: false,
    generation: 0,
    page: "planner",
    taskPage: 1,
    eventPage: 1,
    sessionPage: 1,
    exercisePage: 1,
    foodPage: 1,
    mealPage: 1,
    taskEdit: null,
    eventEdit: null,
    setEdit: null,
    mealEdit: null,
    planPage: 1,
    session: null,
    sessionEtag: null,
    profileEtag: null,
    exercises: [],
    foods: [],
    mealItems: [],
    mealFormDefaults: null,
    plannedMeal: null,
    plan: null,
    planEtag: null,
    pendingPlanAccept: null,
    timelineRequest: 0,
  };
  const dirtyForms = new Set();
  let aiConnection = null;
  let aiProvider = null;
  let aiSelectedSource = null;
  let aiRequest = 0;
  let aiConnectAttempt = 0;
  function activeAIProvider() {
    const active = aiConnection?.profiles.find(
      (p) => p.id === aiConnection.activeProfileId,
    );
    const hasChatGPT = Boolean(active?.canGenerate);
    const hasApiKey = Boolean(
      aiProvider?.enabled && aiProvider.models?.length,
    );
    if (hasChatGPT && hasApiKey) {
      return $("ai-source").value === "api-key" ? "api-key" : "chatgpt";
    }
    if (hasChatGPT) return "chatgpt";
    if (hasApiKey) return "api-key";
    return null;
  }
  function canGenerateAI() {
    return activeAIProvider() !== null && Boolean($("ai-model").value);
  }
  const guardedForms = new Set([
    "task-form",
    "event-form",
    "session-form",
    "set-form",
    "meal-form",
    "profile-form",
    "plan-form",
    "ai-plan-form",
  ]);
  function markDirty(form) {
    if (form) dirtyForms.add(form.id);
  }
  function clearDirty(form) {
    if (form) dirtyForms.delete(form.id);
  }
  function discardForm(id) {
    if (busy.has($(id))) throw new Error("Đang lưu dữ liệu. Hãy chờ lưu xong.");
    return (
      !dirtyForms.has(id) ||
      confirm("Thay nội dung đang nhập? Phần chưa lưu sẽ bị bỏ.")
    );
  }
  async function prepareEdit(id, load) {
    if (!discardForm(id)) return null;
    const form = $(id);
    form.inert = true;
    busy.add(form);
    try {
      return await load();
    } finally {
      form.inert = false;
      busy.delete(form);
    }
  }
  document.addEventListener("input", (event) => {
    const form = event.target.closest("form");
    if (guardedForms.has(form?.id) && !event.target.matches(".picker-search"))
      markDirty(form);
  });
  window.addEventListener("beforeunload", (event) => {
    if ((state.token || state.reauth) && dirtyForms.size) {
      event.preventDefault();
      event.returnValue = "";
    }
  });
  const pageSize = 10;
  const busy = new WeakSet();
  let authMode = "login";
  const labels = {
    todo: "Cần làm",
    doing: "Đang làm",
    done: "Hoàn thành",
    low: "Thấp",
    medium: "Vừa",
    high: "Cao",
    in_progress: "Đang tập",
    completed: "Đã hoàn tất",
    planned: "Dự kiến",
    skipped: "Đã bỏ qua",
    logged: "Đã ghi nhật ký",
    breakfast: "Bữa sáng",
    lunch: "Bữa trưa",
    dinner: "Bữa tối",
    snack: "Bữa phụ",
    draft: "Bản nháp",
    accepted: "Đã nhận toàn bộ",
    partially_accepted: "Đã nhận một phần",
    rejected: "Đã từ chối phần còn lại",
    "awaiting-input": "Chờ nhập JSON",
    mock: "Kế hoạch có sẵn",
    "byoai-import": "Nhập từ trợ lý AI",
    "official-connector": "Trình kết nối",
    "local-llm": "AI cục bộ",
    task: "Công việc",
    workout: "Tập luyện",
    meal: "Bữa ăn",
  };
  const sessionPillClass = {
    in_progress: "pill is-active",
    completed: "pill is-done",
    planned: "pill is-planned",
    skipped: "pill is-skipped",
  };
  const taskPillClass = {
    todo: "pill is-planned",
    doing: "pill is-active",
    done: "pill is-done",
  };
  const priorityPillClass = {
    high: "pill priority-high",
    medium: "pill priority-medium",
    low: "pill priority-low",
  };
  const num = (value) =>
    new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 }).format(
      value ?? 0,
    );
  const when = (value) =>
    value
      ? new Date(value).toLocaleString("vi-VN", {
          dateStyle: "short",
          timeStyle: "short",
        })
      : "Chưa đặt";
  const localInput = (date = new Date()) => {
    const d = new Date(date);
    return new Date(d.getTime() - d.getTimezoneOffset() * 60000)
      .toISOString()
      .slice(0, 16);
  };
  const localDate = (date = new Date()) => localInput(date).slice(0, 10);
  const field = (form, name) => form.elements.namedItem(name);
  const value = (form, name) => field(form, name).value.trim();
  const iso = (form, name) =>
    value(form, name) ? new Date(value(form, name)).toISOString() : null;
  const split = (text) =>
    text
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  function node(tag, text, className) {
    const item = document.createElement(tag);
    if (text != null) item.textContent = String(text);
    if (className) item.className = className;
    return item;
  }
  function button(text, action, className = "secondary") {
    const item = node("button", text, className);
    item.type = "button";
    item.addEventListener("click", action);
    return item;
  }
  function message(id, text = "", error = false) {
    const target = $(id);
    target.textContent = text;
    target.classList.toggle("error", error);
    target.setAttribute("role", error ? "alert" : "status");
    if (text && text !== "Đang xử lý…")
      window.dispatchEvent(
        new CustomEvent("up:feedback", { detail: { text, error } }),
      );
  }
  function revealControl(control) {
    for (
      let parent = control?.parentElement;
      parent;
      parent = parent.parentElement
    )
      if (parent.tagName === "DETAILS") parent.open = true;
  }
  document.addEventListener(
    "invalid",
    (event) => revealControl(event.target),
    true,
  );
  function humanContent(kind, payload) {
    const content = node("div", null, "human-content");
    if (kind === "task") {
      content.append(
        node(
          "p",
          `Ưu tiên ${labels[payload.priority] || "Vừa"} · ${num(payload.estimateMinutes)} phút`,
        ),
      );
    } else {
      const list = node("ul");
      if (kind === "workout") {
        for (const [i, e] of payload.exercises.entries()) {
          const name =
            state.exercises.find((x) => x.id === e.exerciseId)?.name ||
            `Bài tập ${i + 1}`;
          list.append(
            node(
              "li",
              `${name} · ${e.sets} hiệp × ${e.reps} lần${e.weightKg != null ? ` · ${num(e.weightKg)} kg` : ""}`,
            ),
          );
        }
        if (payload.estimatedDurationMinutes)
          content.append(
            node("p", `${payload.estimatedDurationMinutes} phút dự kiến`),
          );
      } else {
        content.append(node("p", labels[payload.mealType] || "Bữa ăn"));
        for (const item of payload.items) {
          const food = state.foods.find((f) => f.id === item.foodId);
          list.append(
            node(
              "li",
              `${food ? displayFoodName(food.name) : "Thực phẩm đã chọn"} · ${num(item.servings)} phần${food ? ` (${food.servingSize} ${food.servingUnit}/phần)` : ""}${food && sampleFood(food) ? " · mẫu tham khảo" : ""}`,
            ),
          );
        }
      }
      content.append(list);
    }
    return content;
  }
  function empty(id, text) {
    $(id).replaceChildren(node("p", text, "empty"));
    const actions = {
      "task-list": ["Thêm việc đầu tiên", "task-form"],
      "session-list": ["Bắt đầu buổi tập", "session-form"],
      "routine-list": ["Tạo buổi tập mẫu", "routine-form"],
      "template-list": ["Tạo bữa ăn mẫu", "template-form"],
      "meal-list": ["Ghi bữa ăn đầu tiên", "meal-form"],
    };
    if (actions[id]) {
      const [label, formId] = actions[id];
      $(id).append(
        button(label, () => {
          const form = $(formId);
          revealControl(form);
          form.scrollIntoView({ block: "center" });
          form.querySelector("input,select,textarea")?.focus();
        }),
      );
    }
  }
  function loading(id) {
    $(id).replaceChildren(node("p", "Đang tải dữ liệu…", "loading"));
  }
  function query(params) {
    const q = new URLSearchParams();
    for (const [key, val] of Object.entries(params))
      if (val !== "" && val != null) q.set(key, val);
    return `?${q}`;
  }
  let refreshPromise = null;
  async function api(
    path,
    {
      method = "GET",
      body,
      etag,
      idempotencyKey,
      authenticated = true,
      retry = true,
      accessToken,
    } = {},
  ) {
    const generation = state.generation;
    const headers = { Accept: "application/json, application/problem+json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (authenticated && (accessToken || state.token))
      headers.Authorization = `Bearer ${accessToken || state.token}`;
    if (etag) headers["If-Match"] = etag;
    if (idempotencyKey) headers["Idempotency-Key"] = idempotencyKey;
    let response;
    try {
      response = await fetch(`/api/v1${path}`, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        cache: "no-store",
      });
    } catch {
      throw new Error(
        "Không kết nối được máy chủ. Kiểm tra kết nối rồi thử lại.",
      );
    }
    if (authenticated && generation !== state.generation)
      throw Object.assign(new Error("Phiên đã thay đổi."), { cancelled: true });
    const raw = await response.text();
    if (authenticated && generation !== state.generation)
      throw Object.assign(new Error("Phiên đã thay đổi."), { cancelled: true });
    let data = null;
    if (raw) {
      try {
        data = JSON.parse(raw);
      } catch {
        throw new Error(
          "Máy chủ chưa phản hồi đúng. Bạn thử lại sau một lát nhé.",
        );
      }
    }
    if (!response.ok) {
      if (response.status === 401 && authenticated && retry) {
        await renewSession();
        return api(path, {
          method,
          body,
          etag,
          idempotencyKey,
          authenticated,
          retry: false,
        });
      }
      if (response.status === 401 && authenticated) requireLogin();
      const sessionExpired = authenticated || path === "/auth/refresh";
      const hints = {
        401: sessionExpired
          ? "Phiên đã hết hạn. Vui lòng đăng nhập lại."
          : "Email hoặc mật khẩu chưa đúng.",
        403: "Bạn chưa được phép thực hiện thao tác này.",
        404: "Mục này không còn tồn tại. Hãy làm mới danh sách.",
        409: "Lịch hoặc dữ liệu đã thay đổi. Hãy làm mới và kiểm tra lại trước khi lưu.",
        412: "Dữ liệu đã thay đổi ở nơi khác. Hủy sửa rồi mở lại để lấy bản mới; nội dung bạn đang nhập vẫn được giữ.",
        428: "Cần tải lại mục này trước khi lưu. Nội dung bạn đang nhập vẫn được giữ.",
        422: "Thông tin chưa hợp lệ. Kiểm tra các trường vừa nhập.",
        429: "Bạn thao tác hơi nhanh. Chờ một phút rồi thử lại nhé.",
      };
      let detail = typeof data?.detail === "string" ? data.detail : "";
      if (
        /If-Match|Idempotency|UUID|optionId|activityIds|resource|context|revision|JSON|foodId|exerciseId|version/i.test(
          detail,
        )
      )
        detail = "";
      if (
        [401, 412, 428].includes(response.status) ||
        ([403, 404, 429].includes(response.status) && !path.startsWith("/ai/"))
      )
        detail = "";
      const error = new Error(
        detail ||
          hints[response.status] ||
          "Chưa thể lưu lúc này. Nội dung bạn đang nhập vẫn còn; hãy thử lại sau.",
      );
      error.status = response.status;
      if (response.status === 401 && authenticated) error.cancelled = true;
      throw error;
    }
    return { data, etag: response.headers.get("ETag") };
  }
  async function run(scope, control, work) {
    if (control && busy.has(control)) return;
    if (control) busy.add(control);
    const controls = control
      ? ["FORM", "DIV"].includes(control.tagName)
        ? [...control.querySelectorAll("button")]
        : [control]
      : [];
    const previous = controls.map((el) => el.disabled);
    controls.forEach((el) => {
      el.disabled = true;
    });
    message(scope, "Đang xử lý…");
    try {
      await work();
      if ($(scope).textContent === "Đang xử lý…") message(scope);
    } catch (error) {
      if (!error.cancelled) {
        message(scope, error.message, true);
        const page = $(`page-${scope.split("-")[0]}`);
        page?.querySelectorAll(".loading").forEach((item) => {
          item.className = "empty";
          item.textContent = "Chưa tải được dữ liệu. Bấm Làm mới để thử lại.";
        });
      }
    } finally {
      controls.forEach((el, i) => {
        el.disabled = previous[i];
      });
      if (control) busy.delete(control);
      if (control?.id === "ai-plan-form") {
        $("ai-generate").disabled = !canGenerateAI();
      }
    }
  }
  function formAction(id, scope, handler) {
    $(id).addEventListener("submit", (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      run(scope, form, async () => {
        await handler(form);
        clearDirty(form);
      });
    });
  }
  function paginate(id, result, current, onPage) {
    const total = result.total ?? result.items.length;
    const pages = Math.max(1, Math.ceil(total / pageSize));
    const target = $(id);
    target.replaceChildren();
    if (!total) return;
    const prev = button("← Trước", () => onPage(current - 1));
    prev.disabled = current <= 1;
    const next = button("Sau →", () => onPage(current + 1));
    next.disabled = current >= pages;
    target.append(
      prev,
      node("span", `Trang ${current}/${pages} · ${total} mục`),
      next,
    );
  }
  function fillOptions(id, options, placeholder) {
    const target = $(id),
      selected = target.value;
    const selectedValues = [...target.selectedOptions].map(
      (option) => option.value,
    );
    target.replaceChildren();
    if (placeholder != null) target.append(new Option(placeholder, ""));
    options.forEach((item) =>
      target.append(new Option(item.name || item.title, item.id)),
    );
    if ([...target.options].some((option) => option.value === selected))
      target.value = selected;
    if (target.multiple)
      for (const option of target.options)
        option.selected = selectedValues.includes(option.value);
    target.disabled = !options.length;
  }
  function stats(entries) {
    const wrap = node("div", null, "stats");
    for (const [amount, title] of entries) {
      const stat = node("div", null, "stat");
      stat.append(node("strong", amount), node("span", title));
      wrap.append(stat);
    }
    return wrap;
  }
  function configureAuth(mode) {
    authMode = mode;
    const register = mode === "register";
    $("show-login").setAttribute("aria-pressed", String(!register));
    $("show-register").setAttribute("aria-pressed", String(register));
    $("display-name-field").hidden = !register;
    field($("auth-form"), "displayName").required = register;
    field($("auth-form"), "password").minLength = register ? 12 : 1;
    field($("auth-form"), "password").autocomplete = register
      ? "new-password"
      : "current-password";
    $("password-help").hidden = !register;
    $("auth-title").textContent = register
      ? "Bắt đầu nhịp sống mới"
      : "Chào bạn trở lại";
    $("auth-description").textContent = register
      ? "Tạo không gian riêng cho mục tiêu của bạn."
      : "Đăng nhập để tiếp tục nhịp sống của bạn.";
    $("auth-submit").textContent = register ? "Tạo tài khoản" : "Đăng nhập";
    message("auth-message");
  }
  function signOut(note = "Đã đăng xuất trên tab này.") {
    window.dispatchEvent(new Event("up:account-cleared"));
    resetRescue();
    resetLibrary();
    document.querySelectorAll("#app-view details[open]").forEach((el) => {
      el.open = false;
    });
    for (const id of ["set-exercise-search", "meal-food-search"])
      $(id).value = "";
    dirtyForms.clear();
    state.token = null;
    state.userId = null;
    state.reauth = false;
    refreshPromise = null;
    state.generation++;
    state.timelineRequest++;
    state.session = null;
    state.sessionEtag = null;
    state.taskEdit = null;
    state.eventEdit = null;
    state.setEdit = null;
    state.mealEdit = null;
    state.profileEtag = null;
    state.plan = null;
    state.planEtag = null;
    state.pendingPlanAccept = null;
    state.mealItems = [];
    aiConnection = null;
    aiProvider = null;
    aiSelectedSource = null;
    aiRequest++;
    aiConnectAttempt++;
    $("ai-status").textContent =
      "Đã đăng xuất UP. Kết nối AI riêng tư chỉ hiển thị sau khi đăng nhập.";
    $("ai-intro-target").textContent = "ChatGPT";
    $("ai-model-label").textContent = "Model từ tài khoản của bạn";
    $("ai-consent-target").textContent = "ChatGPT";
    $("ai-profile").replaceChildren();
    $("ai-source").replaceChildren();
    $("ai-source-wrap").hidden = true;
    $("ai-model").replaceChildren();
    $("ai-connections").hidden = true;
    $("ai-generate").disabled = true;
    state.mealFormDefaults = null;
    state.plannedMeal = null;
    renderMealLink();
    state.exercises = [];
    state.foods = [];
    for (const name of [
      "taskPage",
      "eventPage",
      "sessionPage",
      "exercisePage",
      "foodPage",
      "mealPage",
    ])
      state[name] = 1;
    $("app-view").hidden = true;
    $("auth-view").hidden = false;
    $("account").hidden = true;
    $("user-name").textContent = "";
    document.querySelectorAll("form").forEach((form) => form.reset());
    [
      "task-list",
      "task-pagination",
      "event-list",
      "event-pagination",
      "session-list",
      "session-pagination",
      "exercise-list",
      "exercise-pagination",
      "food-list",
      "food-pagination",
      "meal-list",
      "meal-pagination",
      "meal-draft",
      "nutrition-target",
      "plan-list",
      "plan-pagination",
      "timeline-list",
      "timeline-coverage",
      "timeline-conflicts",
    ].forEach((id) => $(id).replaceChildren());
    empty("session-detail", "Chọn một buổi tập để xem hiệp và thêm kết quả.");
    empty("plan-detail", "Bản nháp mới sẽ xuất hiện ở đây.");
    $("plan-id").value = "";
    fillOptions("event-task", [], "Không liên kết");
    fillOptions("set-exercise", []);
    fillOptions("meal-food", []);
    [
      "global-message",
      "planner-message",
      "fitness-message",
      "nutrition-message",
      "weekplan-message",
      "timeline-message",
    ].forEach((id) => message(id));
    $("profile-note").textContent = "Chưa tải hồ sơ.";
    $("task-filter").value = "";
    $("event-filter").value = "";
    cancelTaskEdit();
    cancelEventEdit();
    cancelSetEdit();
    resetMealForm();
    $("set-form").hidden = true;
    $("complete-session").hidden = true;
    configureAuth("login");
    message("auth-message", note);
    field($("auth-form"), "email").focus();
  }
  function setDefaults() {
    $("timeline-date").value = localDate();
    $("summary-date").value = localDate();
    field($("session-form"), "startedAt").value = localInput();
    setMealFormDefaults();
    const monday = new Date();
    monday.setDate(monday.getDate() + ((8 - monday.getDay()) % 7 || 7));
    field($("plan-form"), "weekStart").value = localDate(monday);
  }
  async function openPage(page) {
    window.dispatchEvent(new Event("up:page-changed"));
    state.page = page;
    document.querySelectorAll(".page").forEach((el) => {
      el.hidden = el.id !== `page-${page}`;
    });
    document.querySelectorAll("[data-page]").forEach((el) => {
      if (el.dataset.page === page) el.setAttribute("aria-current", "page");
      else el.removeAttribute("aria-current");
    });
    const loaders = {
      planner: loadPlanner,
      fitness: loadFitness,
      nutrition: loadNutrition,
      weekplan: loadPlans,
    };
    if (loaders[page]) await run(`${page}-message`, null, loaders[page]);
  }
  $("show-login").addEventListener("click", () => configureAuth("login"));
  $("show-register").addEventListener("click", () => configureAuth("register"));
  $("logout").addEventListener("click", (event) =>
    run("global-message", event.currentTarget, async () => {
      if (dirtyForms.size && !confirm("Đăng xuất và bỏ các phần chưa lưu?"))
        return;
      await api("/auth/logout", { method: "POST", authenticated: false });
      signOut("Đã đăng xuất và thu hồi phiên trên trình duyệt này.");
    }),
  );
  document
    .querySelectorAll("[data-page]")
    .forEach((el) =>
      el.addEventListener("click", () => openPage(el.dataset.page)),
    );
  formAction("auth-form", "auth-message", async (form) => {
    const credentials = {
      email: value(form, "email"),
      password: field(form, "password").value,
    };
    if (authMode === "register") {
      await api("/auth/register", {
        method: "POST",
        authenticated: false,
        body: { ...credentials, displayName: value(form, "displayName") },
      });
      configureAuth("login");
      field(form, "password").value = "";
      message("auth-message", "Đã tạo tài khoản. Nhập mật khẩu để đăng nhập.");
      field(form, "password").focus();
      return;
    }
    const { data } = await api("/auth/login", {
      method: "POST",
      authenticated: false,
      body: credentials,
    });
    state.token = data.accessToken;
    state.generation++;
    const me = await api("/users/me");
    const resume = state.reauth && state.userId === me.data.id;
    if (state.userId && state.userId !== me.data.id) {
      const token = state.token;
      signOut();
      state.token = token;
    }
    state.userId = me.data.id;
    state.userTimezone = me.data.timezone;
    state.reauth = false;
    [
      "global-message",
      "planner-message",
      "fitness-message",
      "nutrition-message",
      "weekplan-message",
    ].forEach((id) => message(id));
    $("user-name").textContent = me.data.displayName;
    $("auth-view").hidden = true;
    $("app-view").hidden = false;
    $("account").hidden = false;
    field(form, "password").value = "";
    if (!resume) setDefaults();
    const opening = openPage(resume ? state.page : "planner");
    if (!resume) {
      $("planner-heading").tabIndex = -1;
      $("planner-heading").focus();
    }
    // Move initial focus before loading finishes, so a late response cannot
    // take focus away from a form the user has already started using.
    await opening;
  });
  function requireLogin() {
    state.token = null;
    state.reauth = true;
    state.generation++;
    $("app-view").hidden = true;
    $("auth-view").hidden = false;
    $("account").hidden = true;
    configureAuth("login");
    message(
      "auth-message",
      "Phiên đã hết hạn. Đăng nhập lại cùng tài khoản để tiếp tục phần đang nhập.",
    );
  }
  async function renewSession() {
    if (refreshPromise) return refreshPromise;
    const generation = state.generation;
    const rotate = async () => {
      const result = await api("/auth/session", {
        method: "POST",
        authenticated: false,
      });
      if (generation !== state.generation)
        throw Object.assign(new Error("Phiên đã thay đổi."), {
          cancelled: true,
        });
      // A shared cookie may now belong to another account signed in on another
      // tab. Verify identity before retrying any request with the new access token.
      const identity = await api("/users/me", {
        accessToken: result.data.accessToken,
        retry: false,
      });
      if (generation !== state.generation)
        throw Object.assign(new Error("Phiên đã thay đổi."), {
          cancelled: true,
        });
      if (state.userId && state.userId !== identity.data.id) {
        signOut(
          "Tài khoản đã đổi ở tab khác. Đã xóa nội dung cũ khỏi tab này; hãy đăng nhập để tiếp tục.",
        );
        throw Object.assign(new Error("Tài khoản đã thay đổi."), {
          cancelled: true,
        });
      }
      state.token = result.data.accessToken;
    };
    refreshPromise = (
      navigator.locks
        ? navigator.locks.request("up-session-rotation", rotate)
        : rotate()
    )
      .catch((error) => {
        if (error.status === 401 && generation === state.generation)
          requireLogin();
        throw error;
      })
      .finally(() => {
        refreshPromise = null;
      });
    return refreshPromise;
  }
  $("refresh-auth").addEventListener("click", (event) =>
    run("global-message", event.currentTarget, async () => {
      await renewSession();
      message("global-message", "Đã gia hạn phiên đăng nhập.");
    }),
  );
  async function restoreSession() {
    $("auth-submit").disabled = true;
    try {
      await renewSession();
      const { data: me } = await api("/users/me");
      state.userId = me.id;
      state.userTimezone = me.timezone;
      state.reauth = false;
      $("user-name").textContent = me.displayName;
      $("auth-view").hidden = true;
      $("app-view").hidden = false;
      $("account").hidden = false;
      await openPage("planner");
    } catch (error) {
      if (error.status === 401) {
        state.reauth = false;
        message("auth-message");
      } else message("auth-message", error.message, true);
    } finally {
      $("auth-submit").disabled = false;
    }
  }

  // Planner: keep the ETag captured when editing; a concurrent update must fail visibly.
  async function loadTasks() {
    loading("task-list");
    const { data } = await api(
      `/tasks${query({ page: state.taskPage, size: pageSize, status: $("task-filter").value })}`,
    );
    renderTasks(data.items);
    paginate("task-pagination", data, state.taskPage, (page) => {
      state.taskPage = page;
      run("planner-message", null, loadTasks);
    });
  }
  async function loadTaskOptions() {
    const { data } = await api("/tasks?page=1&size=100");
    fillOptions("event-task", data.items, "Không liên kết");
    $("event-task").disabled = false;
  }
  function renderTasks(items) {
    if (!items.length)
      return empty(
        "task-list",
        "Chưa có công việc phù hợp. Thêm một việc nhỏ để bắt đầu.",
      );
    $("task-list").replaceChildren(
      ...items.map((task) => {
        const card = node("article", null, "item");
        card.dataset.taskId = task.id;
        const head = node("div", null, "item-head");
        head.append(
          node("h3", task.title),
          node(
            "span",
            labels[task.status] || task.status,
            taskPillClass[task.status] || "pill",
          ),
        );
        const metaRow = node("div", null, "item-meta-row");
        metaRow.append(
          node(
            "span",
            `Ưu tiên ${labels[task.priority] || task.priority}`,
            priorityPillClass[task.priority] || "pill",
          ),
        );
        if (task.estimateMinutes)
          metaRow.append(
            node("span", `${task.estimateMinutes} phút`, "small muted"),
          );
        card.append(head, metaRow);
        if (task.dueAt) card.append(node("p", `Hạn: ${when(task.dueAt)}`));
        if (task.description) card.append(node("p", task.description));
        const actions = node("div", null, "actions");
        if (task.status !== "done")
          actions.append(
            button("Hoàn thành", (event) =>
              run("planner-message", event.currentTarget, async () => {
                await api(`/tasks/${task.id}`, {
                  method: "PATCH",
                  etag: `"${task.version}"`,
                  body: { status: "done" },
                });
                if (state.taskEdit?.id === task.id) cancelTaskEdit();
                await loadTasks();
                await loadTaskOptions();
                message("planner-message", "Đã hoàn thành công việc.");
              }),
            ),
          );
        actions.append(
          button("Xếp vào lịch", (event) =>
            run("planner-message", event.currentTarget, async () => {
              if (!discardForm("event-form")) return;
              cancelEventEdit();
              await loadTaskOptions();
              const form = $("event-form"),
                start = new Date();
              const end = new Date(
                start.getTime() + (task.estimateMinutes || 30) * 60000,
              );
              field(form, "title").value = task.title;
              field(form, "taskId").value = task.id;
              field(form, "startAt").value = localInput(start);
              field(form, "endAt").value = localInput(end);
              markDirty(form);
              form.scrollIntoView({ block: "center" });
              field(form, "startAt").focus();
            }),
          ),
        );
        actions.append(
          button("Sửa", (event) =>
            run("planner-message", event.currentTarget, async () => {
              const result = await prepareEdit("task-form", () =>
                api(`/tasks/${task.id}`),
              );
              if (!result) return;
              state.taskEdit = { id: task.id, etag: result.etag };
              const form = $("task-form");
              fillTaskForm(result.data);
              $("task-form-title").textContent = "Sửa công việc";
              $("task-submit").textContent = "Lưu thay đổi";
              $("cancel-task-edit").hidden = false;
              form.scrollIntoView({ block: "center", behavior: "auto" });
              field(form, "title").focus();
            }),
          ),
          button(
            "Xóa",
            (event) =>
              run("planner-message", event.currentTarget, async () => {
                if (!window.confirm(`Xóa công việc “${task.title}”?`)) return;
                await api(`/tasks/${task.id}`, {
                  method: "DELETE",
                  etag: `"${task.version}"`,
                });
                if (state.taskEdit?.id === task.id) cancelTaskEdit();
                state.taskPage = 1;
                await Promise.all([
                  loadTasks(),
                  loadTaskOptions(),
                  loadEvents(),
                ]);
                message("planner-message", "Đã xóa công việc.");
              }),
            "danger",
          ),
        );
        card.append(actions);
        return card;
      }),
    );
  }
  function fillTaskForm(task) {
    const form = $("task-form");
    $("task-options").open = true;
    for (const name of [
      "title",
      "status",
      "priority",
      "description",
      "estimateMinutes",
    ])
      field(form, name).value = task[name] ?? "";
    field(form, "dueAt").value = task.dueAt ? localInput(task.dueAt) : "";
  }
  function cancelTaskEdit() {
    state.taskEdit = null;
    $("task-form").reset();
    clearDirty($("task-form"));
    $("task-form-title").textContent = "Thêm công việc";
    $("task-submit").textContent = "Lưu công việc";
    $("cancel-task-edit").hidden = true;
    $("task-options").open = false;
  }
  $("cancel-task-edit").addEventListener("click", cancelTaskEdit);
  formAction("task-form", "planner-message", async (form) => {
    const body = {
      title: value(form, "title"),
      description: value(form, "description") || null,
      status: value(form, "status"),
      priority: value(form, "priority"),
      dueAt: iso(form, "dueAt"),
      estimateMinutes: value(form, "estimateMinutes")
        ? Number(value(form, "estimateMinutes"))
        : null,
    };
    const edit = state.taskEdit;
    await api(edit ? `/tasks/${edit.id}` : "/tasks", {
      method: edit ? "PATCH" : "POST",
      body,
      etag: edit?.etag,
    });
    cancelTaskEdit();
    state.taskPage = 1;
    await Promise.all([loadTasks(), loadTaskOptions()]);
    message(
      "planner-message",
      edit ? "Đã lưu thay đổi công việc." : "Đã lưu công việc.",
    );
  });
  async function loadEvents() {
    loading("event-list");
    const date = $("event-filter").value;
    const start = date ? new Date(`${date}T00:00:00`) : null;
    const end = start ? new Date(start) : null;
    if (end) end.setDate(end.getDate() + 1);
    const { data } = await api(
      `/events${query({ page: state.eventPage, size: pageSize, from: start?.toISOString(), to: end?.toISOString() })}`,
    );
    if (!data.items.length)
      empty("event-list", "Chưa có sự kiện trong khoảng đã chọn.");
    else
      $("event-list").replaceChildren(
        ...data.items.map((event) => {
          const card = node("article", null, "item");
          const head = node("div", null, "item-head");
          head.append(node("h3", event.title));
          if (event.category) head.append(node("span", event.category, "pill"));
          card.append(
            head,
            node(
              "p",
              `${when(event.startAt)} → ${when(event.endAt)}`,
              "item-time",
            ),
          );
          if (event.taskId)
            card.append(node("p", "Đã liên kết với công việc."));
          card.dataset.eventId = event.id;
          const actions = node("div", null, "actions");
          actions.append(
            button("Sửa", (click) =>
              run("planner-message", click.currentTarget, () =>
                editEvent(event.id),
              ),
            ),
            button(
              "Xóa",
              (click) =>
                run("planner-message", click.currentTarget, async () => {
                  if (
                    !confirm(
                      `Xóa sự kiện “${event.title}”? Công việc liên kết vẫn được giữ.`,
                    )
                  )
                    return;
                  await api(`/events/${event.id}`, {
                    method: "DELETE",
                    etag: `"${event.version}"`,
                  });
                  if (state.eventEdit?.id === event.id) cancelEventEdit();
                  await loadEvents();
                  await loadTimeline();
                  message("planner-message", "Đã xóa sự kiện.");
                }),
              "danger",
            ),
          );
          card.append(actions);
          return card;
        }),
      );
    paginate("event-pagination", data, state.eventPage, (page) => {
      state.eventPage = page;
      run("planner-message", null, loadEvents);
    });
  }
  function cancelEventEdit() {
    state.eventEdit = null;
    $("event-form").reset();
    clearDirty($("event-form"));
    $("event-form-title").textContent = "Dành một khoảng thời gian";
    $("event-submit").textContent = "Lưu sự kiện";
    $("cancel-event-edit").hidden = true;
    $("event-options").open = false;
  }
  async function editEvent(id) {
    const result = await prepareEdit("event-form", async () => {
      const data = await api(`/events/${id}`);
      await loadTaskOptions();
      return data;
    });
    if (!result) return;
    state.eventEdit = { id, etag: result.etag };
    const form = $("event-form");
    for (const name of ["title", "category", "taskId"])
      field(form, name).value = result.data[name] ?? "";
    for (const name of ["startAt", "endAt"])
      field(form, name).value = localInput(result.data[name]);
    $("event-form-title").textContent = "Sửa sự kiện";
    $("event-submit").textContent = "Lưu thay đổi";
    $("cancel-event-edit").hidden = false;
    $("event-options").open = true;
    clearDirty(form);
    form.scrollIntoView({ block: "center" });
    field(form, "title").focus();
  }
  $("cancel-event-edit").addEventListener("click", cancelEventEdit);
  formAction("event-form", "planner-message", async (form) => {
    if (new Date(value(form, "endAt")) <= new Date(value(form, "startAt")))
      throw new Error("Thời gian kết thúc phải sau thời gian bắt đầu.");
    const edit = state.eventEdit;
    await api(edit ? `/events/${edit.id}` : "/events", {
      method: edit ? "PATCH" : "POST",
      etag: edit?.etag,
      body: {
        title: value(form, "title"),
        startAt: iso(form, "startAt"),
        endAt: iso(form, "endAt"),
        category: value(form, "category") || null,
        taskId: value(form, "taskId") || null,
      },
    });
    cancelEventEdit();
    state.eventPage = 1;
    await loadEvents();
    await loadTimeline();
    message("planner-message", "Đã lưu sự kiện.");
  });
  async function loadPlanner() {
    await loadTogether([
      loadTasks,
      loadEvents,
      loadTaskOptions,
      loadTimeline,
      loadRescueChoices,
    ]);
  }
  async function loadTimeline() {
    const request = ++state.timelineRequest;
    const date = $("timeline-date").value;
    if (!date) {
      empty("timeline-list", "Chọn ngày để xem lịch.");
      $("timeline-conflicts").replaceChildren();
      $("timeline-coverage").replaceChildren();
      return;
    }
    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    const next = new Date(`${date}T12:00:00`);
    next.setDate(next.getDate() + 1);
    $("timeline-zone").textContent = `Múi giờ: ${timezone}`;
    loading("timeline-list");
    $("timeline-conflicts").replaceChildren();
    $("timeline-coverage").replaceChildren();
    try {
      const { data } = await api(
        `/timeline${query({ fromDate: date, toDate: localDate(next), timezone })}`,
      );
      if (request !== state.timelineRequest) return;
      const names = {
        event: "Sự kiện",
        workout: "Buổi tập",
        meal: "Bữa dự kiến",
      };
      $("timeline-coverage").textContent =
        "Chưa có thông tin giờ rảnh. Khoảng trống trong lịch có thể chưa phản ánh đủ cam kết của bạn.";
      if (!data.coverage.nutritionProfileKnown)
        $("timeline-coverage").append(
          node(
            "p",
            "Chưa có hồ sơ dinh dưỡng. Bạn có thể bổ sung trong Dinh dưỡng.",
          ),
        );
      if (data.coverage.missingContext.includes("workoutEnd"))
        $("timeline-coverage").append(
          node(
            "p",
            "Có buổi tập đang diễn ra chưa rõ giờ kết thúc. Lịch tạm giữ chỗ đến cuối ngày.",
          ),
        );
      $("timeline-conflicts").replaceChildren(
        node(
          "p",
          data.conflicts.length
            ? `Có ${data.conflicts.length} nhóm lịch trùng giờ. Xem các mục được đánh dấu bên dưới.`
            : "Chưa phát hiện lịch trùng giờ trong các mục đã ghi.",
          data.conflicts.length ? "message error" : "muted",
        ),
      );
      const conflicted = new Set(
        data.conflicts.flatMap((group) => group.blockIds),
      );
      const potential = new Set(
        data.conflicts
          .filter((group) => group.certainty === "potential")
          .flatMap((group) => group.blockIds),
      );
      $("timeline-list").replaceChildren(
        ...data.blocks.map((block) => {
          const card = node("article", null, "item");
          card.dataset.timelineBlock = block.blockId;
          card.append(
            node("span", names[block.kind], "pill"),
            node("h3", block.title),
            node(
              "p",
              `${when(block.startAt)} → ${when(block.endAt)}${block.endEstimated ? " (tạm tính)" : ""}`,
            ),
          );
          card.append(
            node(
              "p",
              block.flexibility === "fixed"
                ? "Khung giờ cố định"
                : "Dự kiến · Mọi điều chỉnh cần bạn xác nhận",
              "small muted",
            ),
          );
          if (conflicted.has(block.blockId))
            card.append(
              node(
                "p",
                potential.has(block.blockId)
                  ? "Có thể trùng giờ · Cần kiểm tra giờ kết thúc buổi tập"
                  : "Trùng giờ với mục khác",
                "message error",
              ),
            );
          card.append(
            button(
              block.kind === "event"
                ? "Sửa sự kiện"
                : block.kind === "workout"
                  ? "Mở buổi tập"
                  : "Ghi bữa đã ăn",
              (click) =>
                run("global-message", click.currentTarget, async () => {
                  const path = block.resourceUri.replace(/^\/api\/v1/, "");
                  if (block.kind === "event") await editEvent(block.resourceId);
                  else if (block.kind === "workout") {
                    await openPage("fitness");
                    await loadSession(block.resourceId);
                    $("session-detail").scrollIntoView({ block: "center" });
                  } else {
                    const result = await api(path);
                    await openPlannedMealForm(result.data);
                  }
                }),
            ),
          );
          return card;
        }),
      );
      if (!data.blocks.length)
        empty("timeline-list", "Chưa có lịch đã ghi trong ngày này.");
      message("timeline-message");
    } catch (error) {
      if (request !== state.timelineRequest || error.cancelled) return;
      empty("timeline-list", "Chưa tải được lịch. Bấm Làm mới để thử lại.");
      message("timeline-message", error.message, true);
    }
  }
  $("timeline-date").addEventListener("change", loadTimeline);
  $("reload-planner").addEventListener("click", (event) =>
    run("planner-message", event.currentTarget, async () => {
      const edit = state.taskEdit;
      await loadPlanner();
      if (edit) {
        const result = await api(`/tasks/${edit.id}`);
        state.taskEdit = { id: edit.id, etag: result.etag };
        fillTaskForm(result.data);
        message(
          "planner-message",
          "Đã tải bản mới nhất. Kiểm tra công việc rồi sửa lại nếu cần.",
        );
      }
    }),
  );
  $("task-filter").addEventListener("change", () => {
    state.taskPage = 1;
    run("planner-message", null, loadTasks);
  });
  $("event-filter").addEventListener("change", () => {
    state.eventPage = 1;
    run("planner-message", null, loadEvents);
  });

  // Fitness: server computes volume; each set write uses the currently viewed session ETag.
  async function loadSessions() {
    loading("session-list");
    const { data } = await api(
      `/workout-sessions?page=${state.sessionPage}&size=${pageSize}`,
    );
    if (!data.items.length)
      empty(
        "session-list",
        "Chưa có buổi tập. Bắt đầu buổi đầu tiên khi bạn sẵn sàng.",
      );
    else
      $("session-list").replaceChildren(
        ...data.items.map((session) => {
          const card = node(
            "article",
            null,
            `item${session.id === state.session?.id ? " selected" : ""}`,
          );
          card.dataset.sessionId = session.id;
          const head = node("div", null, "item-head");
          const status = session.status;
          head.append(
            node("h3", session.title),
            node(
              "span",
              labels[status] || status,
              sessionPillClass[status] || "pill",
            ),
          );
          card.append(
            head,
            node(
              "p",
              when(session.startedAt || session.scheduledAt),
              "item-time",
            ),
            node(
              "p",
              `${session.sets?.length ?? 0} hiệp · ${num(session.totalVolumeKg)} kg volume`,
            ),
          );
          const actions = node("div", null, "actions");
          actions.append(
            button("Xem buổi tập", (event) =>
              run("fitness-message", event.currentTarget, () =>
                loadSession(session.id),
              ),
            ),
          );
          card.append(actions);
          return card;
        }),
      );
    paginate("session-pagination", data, state.sessionPage, (page) => {
      state.sessionPage = page;
      run("fitness-message", null, loadSessions);
    });
  }
  async function loadSession(id) {
    if (state.session?.id !== id && !discardForm("set-form")) return;
    if (state.session?.id !== id) cancelSetEdit();
    const result = await api(`/workout-sessions/${id}`);
    state.session = result.data;
    state.sessionEtag = result.etag;
    renderSession();
    document
      .querySelectorAll("[data-session-id]")
      .forEach((el) =>
        el.classList.toggle("selected", el.dataset.sessionId === id),
      );
  }
  function renderSession() {
    const session = state.session;
    if (!session) return;
    const target = $("session-detail");
    const status = session.status;
    const head = node("div", null, "item-head");
    head.append(
      node("h3", session.title),
      node(
        "span",
        labels[status] || status,
        sessionPillClass[status] || "pill",
      ),
    );
    const timeMeta =
      status === "planned" && !session.startedAt
        ? `Dự kiến: ${when(session.scheduledAt)}`
        : `Bắt đầu: ${when(session.startedAt)}${session.endedAt ? ` · Kết thúc: ${when(session.endedAt)}` : ""}`;
    target.replaceChildren(head, node("p", timeMeta, "detail-meta"));
    if (session.note) target.append(node("p", session.note, "detail-meta"));
    target.append(
      stats([
        [String(session.sets?.length ?? 0), "hiệp đã tập"],
        [`${num(session.totalVolumeKg)} kg`, "tổng reps × tạ ngoài"],
      ]),
    );
    if (session.sets?.length) {
      const wrap = node("div", null, "set-table-wrap");
      const table = node("table", null, "set-table");
      const thead = node("thead");
      const headRow = node("tr");
      for (const [title, cls] of [
        ["#", "col-idx"],
        ["Bài tập", "col-ex"],
        ["Tạ (kg)", "num"],
        ["Reps", "num"],
        ["RPE", "num"],
        ["Thao tác", ""],
      ]) {
        headRow.append(node("th", title, cls));
      }
      thead.append(headRow);
      const tbody = node("tbody");
      for (const [index, set] of session.sets.entries()) {
        const exercise = state.exercises.find(
          (item) => item.id === set.exerciseId,
        );
        const row = node("tr");
        row.append(
          node("td", String(index + 1), "col-idx"),
          node("td", set.exerciseName || exercise?.name || "Bài tập", "col-ex"),
          node("td", num(set.weightKg), "num"),
          node("td", num(set.reps), "num"),
          node("td", set.rpe != null ? num(set.rpe) : "-", "num"),
        );
        const actions = node("td");
        row.dataset.setId = set.id;
        actions.append(
          button("Sửa", () => {
            if (!discardForm("set-form")) return;
            state.setEdit = {
              id: set.id,
              sessionId: session.id,
              etag: state.sessionEtag,
            };
            const form = $("set-form");
            for (const name of ["exerciseId", "reps", "weightKg", "rpe"])
              field(form, name).value = set[name] ?? "";
            $("set-submit").textContent = "Lưu thay đổi hiệp";
            $("cancel-set-edit").hidden = false;
            form.hidden = false;
            clearDirty(form);
            field(form, "reps").focus();
          }),
          button(
            "Xóa",
            (click) =>
              run("fitness-message", click.currentTarget, async () => {
                if (!confirm("Xóa hiệp này và tính lại volume?")) return;
                await api(`/workout-sessions/${session.id}/sets/${set.id}`, {
                  method: "DELETE",
                  etag: state.sessionEtag,
                });
                if (state.setEdit?.id === set.id) cancelSetEdit();
                await loadSession(session.id);
                await loadSessions();
                message("fitness-message", "Đã xóa hiệp và tính lại volume.");
              }),
            "danger",
          ),
        );
        row.append(actions);
        tbody.append(row);
      }
      table.append(thead, tbody);
      wrap.append(table);
      target.append(wrap);
    } else
      target.append(
        node(
          "p",
          "Chưa ghi hiệp nào. Chỉ thêm kết quả sau khi thực hiện.",
          "small muted",
        ),
      );
    if (session.plannedContent || session.sets?.length) {
      target.append(
        button("Lưu thành buổi tập mẫu", (click) =>
          run("fitness-message", click.currentTarget, async () => {
            let exercises = session.plannedContent?.exercises;
            if (!exercises)
              exercises = session.sets.map((set) => ({
                exerciseId: set.exerciseId,
                sets: 1,
                reps: set.reps,
                weightKg: set.weightKg,
              }));
            if (exercises.length > 30)
              throw new Error(
                "Buổi có hơn 30 hiệp riêng. Hãy chọn những bài cần lưu vào mẫu.",
              );
            await routineDraft({
              title: session.title,
              estimatedDurationMinutes: session.estimatedDurationMinutes || 60,
              exercises,
            });
          }),
        ),
      );
    }
    if (session.plannedContent) {
      const details = node("details", null, "plan-details below");
      details.append(
        node("summary", "Các bài tập dự kiến"),
        humanContent("workout", session.plannedContent),
      );
      target.append(details);
    }
    $("set-form").hidden = status !== "in_progress" && !state.setEdit;
    $("complete-session").hidden = status !== "in_progress";
    $("complete-session").disabled = false;
    if (status === "planned") {
      const controls = node("div", null, "actions below");
      for (const [label, body, styleClass] of [
        [
          "Bắt đầu buổi tập",
          () => ({
            status: "in_progress",
            startedAt: new Date().toISOString(),
          }),
          "primary",
        ],
        ["Bỏ qua buổi dự kiến", () => ({ status: "skipped" }), "secondary"],
      ]) {
        controls.append(
          button(
            label,
            () =>
              run("fitness-message", controls, async () => {
                await api(`/workout-sessions/${session.id}`, {
                  method: "PATCH",
                  etag: state.sessionEtag,
                  body: body(),
                });
                await loadSession(session.id);
                await loadSessions();
              }),
            styleClass,
          ),
        );
      }
      target.append(controls);
    }
  }
  formAction("session-form", "fitness-message", async (form) => {
    const { data } = await api("/workout-sessions", {
      method: "POST",
      body: {
        title: value(form, "title"),
        startedAt: iso(form, "startedAt"),
        note: value(form, "note") || null,
      },
    });
    form.reset();
    field(form, "startedAt").value = localInput();
    state.sessionPage = 1;
    await loadSession(data.id);
    await loadSessions();
    message(
      "fitness-message",
      "Đã bắt đầu buổi tập. Bạn có thể ghi hiệp vừa thực hiện.",
    );
  });
  function cancelSetEdit() {
    state.setEdit = null;
    clearDirty($("set-form"));
    $("set-submit").textContent = "Lưu hiệp";
    $("cancel-set-edit").hidden = true;
    $("set-form").hidden = state.session?.status !== "in_progress";
  }
  $("cancel-set-edit").addEventListener("click", () => {
    cancelSetEdit();
    $("set-form").reset();
  });
  formAction("set-form", "fitness-message", async (form) => {
    if (!state.session) throw new Error("Hãy chọn buổi tập trước.");
    if (!value(form, "exerciseId"))
      throw new Error(
        "Chưa chọn được bài tập. Thử từ khóa khác rồi chọn bài trước khi lưu.",
      );
    const edit = state.setEdit;
    await api(
      `/workout-sessions/${state.session.id}/sets${edit ? `/${edit.id}` : ""}`,
      {
        method: edit ? "PATCH" : "POST",
        etag: edit?.etag || state.sessionEtag,
        body: {
          exerciseId: value(form, "exerciseId"),
          reps: Number(value(form, "reps")),
          weightKg: Number(value(form, "weightKg")),
          rpe: value(form, "rpe") ? Number(value(form, "rpe")) : null,
        },
      },
    );
    cancelSetEdit();
    await loadSession(state.session.id);
    await loadSessions();
    message("fitness-message", "Đã lưu hiệp tập của bạn.");
  });
  $("complete-session").addEventListener("click", (event) =>
    run("fitness-message", event.currentTarget, async () => {
      if (!state.session) return;
      const endedAt = new Date().toISOString();
      if (new Date(endedAt) < new Date(state.session.startedAt))
        throw new Error(
          "Thời điểm bắt đầu đang ở tương lai. Chưa thể hoàn tất buổi tập.",
        );
      await api(`/workout-sessions/${state.session.id}`, {
        method: "PATCH",
        etag: state.sessionEtag,
        body: { endedAt },
      });
      await loadSession(state.session.id);
      await loadSessions();
      message("fitness-message", "Đã hoàn tất buổi tập. Kết quả đã được lưu.");
    }),
  );
  const catalogRequests = { exercise: 0, food: 0 };
  function mergeCatalog(current, incoming) {
    return [
      ...new Map(
        [...current, ...incoming].map((item) => [item.id, item]),
      ).values(),
    ];
  }
  async function loadExerciseOptions() {
    const request = ++catalogRequests.exercise;
    const q = $("set-exercise-search").value.trim();
    const { data } = await api(`/exercises${query({ page: 1, size: 100, q })}`);
    if (request !== catalogRequests.exercise) return;
    state.exercises = mergeCatalog(state.exercises, data.items);
    fillOptions("set-exercise", data.items);
    if (!data.items.length)
      $("set-exercise").append(
        new Option("Không có bài phù hợp. Thử từ khóa khác.", ""),
      );
    if (state.session) renderSession();
  }
  async function loadExercises() {
    loading("exercise-list");
    const { data } = await api(
      `/exercises${query({ page: state.exercisePage, size: pageSize, q: $("exercise-query").value.trim() })}`,
    );
    if (!data.items.length)
      empty("exercise-list", "Không có bài tập phù hợp. Thử từ khóa khác.");
    else
      $("exercise-list").replaceChildren(
        ...data.items.map((exercise) => {
          const card = node("article");
          card.append(
            node("h3", exercise.name),
            node(
              "p",
              `${exercise.primaryMuscles.join(", ")} · ${exercise.equipment || "Không dụng cụ"}`,
            ),
          );
          const details = node("details");
          details.append(node("summary", "Cách thực hiện"));
          const instructions = node("ol");
          exercise.instructions.forEach((text) =>
            instructions.append(node("li", text)),
          );
          details.append(instructions);
          card.append(details);
          return card;
        }),
      );
    paginate("exercise-pagination", data, state.exercisePage, (page) => {
      state.exercisePage = page;
      run("fitness-message", null, loadExercises);
    });
  }
  formAction("exercise-search", "fitness-message", async () => {
    state.exercisePage = 1;
    await loadExercises();
  });
  async function loadFitness() {
    await loadTogether([
      loadSessions,
      loadRoutines,
      loadExercises,
      loadExerciseOptions,
      ...(state.session ? [() => loadSession(state.session.id)] : []),
    ]);
  }
  $("reload-fitness").addEventListener("click", (event) =>
    run("fitness-message", event.currentTarget, loadFitness),
  );

  // Nutrition: the server owns all calorie/macro arithmetic and historical food snapshots.
  async function loadProfile() {
    if (dirtyForms.has("profile-form")) {
      await loadTarget().catch((error) => {
        if (error.status !== 404) throw error;
      });
      return;
    }
    try {
      const result = await api("/nutrition-profile");
      state.profileEtag = result.etag;
      const profile = result.data;
      const form = $("profile-form");
      for (const name of [
        "age",
        "sex",
        "heightCm",
        "weightKg",
        "activityLevel",
        "goal",
      ])
        field(form, name).value = profile[name];
      field(form, "allergies").value = profile.allergies.join(", ");
      field(form, "dietaryRestrictions").value =
        profile.dietaryRestrictions.join(", ");
      $("profile-note").textContent =
        `Đã lưu · Cập nhật ${when(profile.updatedAt)}`;
      await loadTarget();
    } catch (error) {
      if (error.status !== 404) throw error;
      state.profileEtag = null;
      $("profile-note").textContent =
        "Điền hồ sơ nếu bạn muốn xem mục tiêu dinh dưỡng tham khảo.";
      $("nutrition-target").replaceChildren();
    }
  }
  async function loadTarget() {
    const { data: target } = await api("/nutrition-profile/targets");
    const card = node("div", null, "target-card");
    card.append(
      node("h3", "Mục tiêu mỗi ngày"),
      stats([
        [`${num(target.targetCaloriesKcal)} kcal`, "năng lượng"],
        [`${num(target.proteinG)} g`, "đạm"],
        [`${num(target.carbsG)} g`, "tinh bột"],
        [`${num(target.fatG)} g`, "chất béo"],
      ]),
    );
    card.append(
      node(
        "p",
        `BMR ${num(target.bmrKcal)} kcal · TDEE ${num(target.tdeeKcal)} kcal · ${target.formula}`,
      ),
      node("p", target.disclaimer),
    );
    $("nutrition-target").replaceChildren(card);
  }
  formAction("profile-form", "nutrition-message", async (form) => {
    const body = {
      age: Number(value(form, "age")),
      sex: value(form, "sex"),
      heightCm: Number(value(form, "heightCm")),
      weightKg: Number(value(form, "weightKg")),
      activityLevel: value(form, "activityLevel"),
      goal: value(form, "goal"),
      allergies: split(value(form, "allergies")),
      dietaryRestrictions: split(value(form, "dietaryRestrictions")),
    };
    const result = await api("/nutrition-profile", {
      method: "PUT",
      etag: state.profileEtag,
      body,
    });
    state.profileEtag = result.etag;
    $("profile-note").textContent =
      `Đã lưu · Cập nhật ${when(result.data.updatedAt)}`;
    await loadTarget();
    message(
      "nutrition-message",
      "Đã lưu hồ sơ và tính lại mục tiêu dinh dưỡng.",
    );
  });
  function displayFoodName(name) {
    return name.replace(/ — mẫu demo$/, "");
  }
  function sampleFood(food) {
    return /UP Week12 OpenAPI fixture/.test(food.source || "");
  }
  function foodLabel(food) {
    return `${displayFoodName(food.name)} · ${food.servingSize} ${food.servingUnit}/phần${sampleFood(food) ? " · mẫu tham khảo" : ""}`;
  }
  async function loadFoodOptions() {
    const request = ++catalogRequests.food;
    const q = $("meal-food-search").value.trim();
    const { data } = await api(`/foods${query({ page: 1, size: 100, q })}`);
    if (request !== catalogRequests.food) return;
    state.foods = mergeCatalog(state.foods, data.items);
    fillOptions(
      "meal-food",
      data.items.map((food) => ({ id: food.id, name: foodLabel(food) })),
    );
    $("add-meal-item").disabled = !data.items.length;
    if (!data.items.length)
      $("meal-food").append(
        new Option("Không có món phù hợp. Thử từ khóa khác.", ""),
      );
  }
  async function loadFoods() {
    loading("food-list");
    const { data } = await api(
      `/foods${query({ page: state.foodPage, size: pageSize, q: $("food-query").value.trim() })}`,
    );
    if (!data.items.length)
      empty("food-list", "Không tìm thấy thực phẩm phù hợp.");
    else
      $("food-list").replaceChildren(
        ...data.items.map((food) => {
          const card = node("article");
          card.append(
            node("h3", displayFoodName(food.name)),
            node(
              "p",
              `${food.servingSize} ${food.servingUnit} / phần · ${num(food.caloriesKcal)} kcal`,
            ),
            node(
              "p",
              `Đạm ${num(food.proteinG)} g · Carb ${num(food.carbsG)} g · Béo ${num(food.fatG)} g`,
            ),
          );
          const known = food.allergenDataKnown === true;
          card.append(
            node(
              "p",
              food.allergens?.length
                ? `Dị ứng: ${food.allergens.join(", ")}`
                : known
                  ? "Chưa ghi nhận chất gây dị ứng."
                  : "Dị ứng: chưa xác định đầy đủ.",
            ),
          );
          if (sampleFood(food))
            card.append(node("span", "Dữ liệu mẫu", "sample-badge"));
          return card;
        }),
      );
    paginate("food-pagination", data, state.foodPage, (page) => {
      state.foodPage = page;
      run("nutrition-message", null, loadFoods);
    });
  }
  formAction("food-search", "nutrition-message", async () => {
    state.foodPage = 1;
    await loadFoods();
  });
  $("add-meal-item").addEventListener("click", () => {
    const food = state.foods.find((item) => item.id === $("meal-food").value);
    if (!food)
      return message(
        "nutrition-message",
        "Chưa có thực phẩm để chọn. Bấm Làm mới để thử lại.",
        true,
      );
    const input = $("meal-servings");
    if (!input.reportValidity()) return;
    if (state.mealItems.length >= 30)
      return message("nutrition-message", "Một bữa ăn tối đa 30 món.", true);
    markDirty($("meal-form"));
    state.mealItems.push({
      foodId: food.id,
      foodName: displayFoodName(food.name),
      servings: Number(input.value),
    });
    renderMealDraft();
    message("nutrition-message");
  });
  function renderMealDraft() {
    $("meal-draft").replaceChildren(
      ...state.mealItems.map((item, index) => {
        const row = node("div", null, "meal-row");
        const remove = button(
          "Bỏ",
          () => {
            markDirty($("meal-form"));
            state.mealItems.splice(index, 1);
            renderMealDraft();
          },
          "text-button",
        );
        remove.setAttribute("aria-label", `Bỏ ${item.foodName}`);
        const amount = node("input");
        amount.type = "number";
        amount.min = "0.1";
        amount.max = "50";
        amount.step = "any";
        amount.required = true;
        amount.value = item.servings;
        amount.setAttribute("aria-label", `Số phần ${item.foodName}`);
        amount.addEventListener("input", () => {
          item.servings = Number(amount.value);
          markDirty($("meal-form"));
        });
        row.append(
          node("span", item.foodName),
          amount,
          node("span", "phần"),
          remove,
        );
        return row;
      }),
    );
  }
  function renderMealLink() {
    const meal = state.plannedMeal;
    $("meal-plan-link").hidden = !meal;
    $("meal-plan-summary").textContent = meal
      ? `Bữa dự kiến: ${meal.title} · ${when(meal.scheduledAt)}`
      : "";
  }

  $("unlink-planned-meal").addEventListener("click", () => {
    state.plannedMeal = null;
    renderMealLink();
    field($("meal-form"), "mealType").focus();
  });

  function setMealFormDefaults(mealType) {
    const form = $("meal-form");
    field(form, "loggedAt").value = localInput();
    if (mealType) field(form, "mealType").value = mealType;
    state.mealFormDefaults = {
      loggedAt: value(form, "loggedAt"),
      mealType: value(form, "mealType"),
    };
  }

  function resetMealForm(plannedMeal = null) {
    state.mealEdit = null;
    $("meal-submit").textContent = "Lưu bữa ăn";
    $("cancel-meal-edit").hidden = true;
    $("meal-options").open = false;
    clearDirty($("meal-form"));
    state.mealItems = [];
    state.plannedMeal = plannedMeal;
    renderMealDraft();
    renderMealLink();
    $("meal-form").reset();
    setMealFormDefaults(plannedMeal?.mealType);
  }

  async function openPlannedMealForm(meal) {
    const form = $("meal-form");
    if (busy.has(form))
      throw new Error("Đang lưu bữa ăn. Hãy chờ lưu xong rồi thử lại.");
    if (state.plannedMeal?.id !== meal.id) {
      const defaults = state.mealFormDefaults;
      const hasDraft =
        state.mealItems.length ||
        value(form, "note") ||
        value(form, "loggedAt") !== defaults?.loggedAt ||
        value(form, "mealType") !== defaults?.mealType;
      if (
        hasDraft &&
        !confirm("Thay bữa ăn đang nhập bằng form cho bữa dự kiến này?")
      )
        return;
      resetMealForm(meal);
    }
    await openPage("nutrition");
    if (state.page === "nutrition" && state.token) {
      form.scrollIntoView({ block: "center", behavior: "auto" });
      $("meal-food").focus();
    }
  }

  $("cancel-meal-edit").addEventListener("click", () => resetMealForm());
  async function editMeal(id) {
    const result = await prepareEdit("meal-form", () =>
      api(`/meal-logs/${id}`),
    );
    if (!result) return;
    const meal = result.data;
    resetMealForm();
    state.mealEdit = { id, etag: result.etag };
    state.mealItems = meal.items.map((i) => ({
      itemId: i.id,
      foodId: i.foodId,
      foodName: displayFoodName(i.foodName),
      servings: i.servings,
    }));
    const form = $("meal-form");
    field(form, "mealType").value = meal.mealType;
    field(form, "loggedAt").value = localInput(meal.loggedAt);
    field(form, "note").value = meal.note || "";
    $("meal-submit").textContent = "Lưu thay đổi bữa ăn";
    $("cancel-meal-edit").hidden = false;
    $("meal-options").open = true;
    renderMealDraft();
    form.scrollIntoView({ block: "center" });
    field(form, "mealType").focus();
  }
  formAction("meal-form", "nutrition-message", async (form) => {
    if (!state.mealItems.length)
      throw new Error("Chọn thực phẩm và bấm Thêm món trước khi lưu bữa ăn.");
    if (
      state.mealItems.some(
        (i) =>
          !Number.isFinite(i.servings) || i.servings < 0.1 || i.servings > 50,
      )
    )
      throw new Error("Số phần mỗi món phải từ 0,1 đến 50.");
    const edit = state.mealEdit;
    await api(edit ? `/meal-logs/${edit.id}` : "/meal-logs", {
      method: edit ? "PUT" : "POST",
      etag: edit?.etag,
      body: {
        mealType: value(form, "mealType"),
        loggedAt: iso(form, "loggedAt"),
        note: value(form, "note") || null,
        ...(!edit && state.plannedMeal
          ? { plannedMealId: state.plannedMeal.id }
          : {}),
        items: state.mealItems.map(({ itemId, foodId, servings }) => ({
          ...(edit && itemId ? { itemId } : {}),
          foodId,
          servings,
        })),
      },
    });
    resetMealForm();
    state.mealPage = 1;
    await loadMeals();
    await loadDaySummary();
    message(
      "nutrition-message",
      "Đã lưu bữa ăn và cập nhật dinh dưỡng trong ngày.",
    );
  });
  async function loadMeals() {
    loading("meal-list");
    const { data } = await api(
      `/meal-logs?page=${state.mealPage}&size=${pageSize}`,
    );
    if (!data.items.length)
      empty("meal-list", "Chưa ghi bữa ăn. Thêm các món bạn đã ăn ở trên.");
    else
      $("meal-list").replaceChildren(
        ...data.items.map((meal) => {
          const card = node("article", null, "item");
          const head = node("div", null, "item-head");
          head.append(
            node("h3", labels[meal.mealType] || meal.mealType),
            node("span", `${num(meal.totalCaloriesKcal)} kcal`, "pill"),
          );
          card.append(
            head,
            node("p", when(meal.loggedAt)),
            node(
              "p",
              meal.items
                .map(
                  (item) =>
                    `${displayFoodName(item.foodName)} (${num(item.servings)} phần)`,
                )
                .join(" · "),
            ),
            node(
              "p",
              `Đạm ${num(meal.totalProteinG)} g · Tinh bột ${num(meal.totalCarbsG)} g · Béo ${num(meal.totalFatG)} g`,
            ),
          );
          if (meal.note) card.append(node("p", meal.note));
          card.append(
            button("Lưu thành bữa mẫu", (click) =>
              run("nutrition-message", click.currentTarget, () =>
                templateDraft({
                  title: labels[meal.mealType],
                  mealType: meal.mealType,
                  items: meal.items,
                }),
              ),
            ),
          );
          card.dataset.mealId = meal.id;
          const actions = node("div", null, "actions");
          actions.append(
            button("Sửa", (click) =>
              run("nutrition-message", click.currentTarget, () =>
                editMeal(meal.id),
              ),
            ),
            button(
              "Xóa",
              (click) =>
                run("nutrition-message", click.currentTarget, async () => {
                  if (
                    !confirm(
                      "Xóa nhật ký bữa ăn này? Bữa dự kiến liên kết sẽ trở về dự kiến để ghi lại.",
                    )
                  )
                    return;
                  await api(`/meal-logs/${meal.id}`, {
                    method: "DELETE",
                    etag: `"${meal.version}"`,
                  });
                  if (state.mealEdit?.id === meal.id) resetMealForm();
                  await loadMeals();
                  await loadDaySummary();
                  message("nutrition-message", "Đã xóa nhật ký bữa ăn.");
                }),
              "danger",
            ),
          );
          card.append(actions);
          return card;
        }),
      );
    paginate("meal-pagination", data, state.mealPage, (page) => {
      state.mealPage = page;
      run("nutrition-message", null, loadMeals);
    });
  }
  async function loadNutrition() {
    await loadTogether([
      loadProfile,
      loadFoods,
      loadFoodOptions,
      loadMeals,
      loadTemplates,
      loadDaySummary,
    ]);
  }
  $("reload-nutrition").addEventListener("click", (event) =>
    run("nutrition-message", event.currentTarget, loadNutrition),
  );

  async function loadPlans() {
    // Connection failures must not prevent the manual planning workflow.
    loadAIConnection().catch((error) => {
      if (!error.cancelled) $("ai-status").textContent = error.message;
    });
    await loadWeeklyChoices();
    loading("plan-list");
    const { data } = await api(
      `/week-plans${query({ page: state.planPage, size: pageSize, status: $("plan-filter").value })}`,
    );
    $("plan-list").replaceChildren(
      ...data.items.map((plan) => {
        const card = node("article", null, "item");
        card.dataset.savedPlanId = plan.id;
        card.append(
          node("h3", `Tuần ${plan.weekStart} · ${plan.focus}`),
          node(
            "p",
            `${labels[plan.status]} · Cập nhật ${when(plan.updatedAt)}`,
          ),
          button("Mở kế hoạch", (click) =>
            run("weekplan-message", click.currentTarget, () =>
              readPlan(plan.id),
            ),
          ),
        );
        return card;
      }),
    );
    if (!data.items.length)
      empty(
        "plan-list",
        "Chưa có kế hoạch phù hợp. Tạo bản nháp đầu tiên ở bên cạnh.",
      );
    paginate("plan-pagination", data, state.planPage, (page) => {
      state.planPage = page;
      run("weekplan-message", null, loadPlans);
    });
  }
  $("plan-filter").addEventListener("change", () => {
    state.planPage = 1;
    run("weekplan-message", null, loadPlans);
  });
  async function loadAIConnection(refreshModels = false) {
    const current = ++aiRequest;
    const [connResult, provResult] = await Promise.all([
      api("/ai/chatgpt"),
      api("/ai/provider"),
    ]);
    if (current !== aiRequest) return;
    const data = connResult.data;
    const provider = provResult.data;
    const previous = aiConnection?.activeProfileId;
    const previousSource = aiSelectedSource;
    aiConnection = data;
    aiProvider = provider;
    const active = data.profiles.find((p) => p.id === data.activeProfileId);
    const hasChatGPT = Boolean(active?.canGenerate);
    const hasApiKey = Boolean(provider?.enabled && provider.models?.length);
    $("ai-connect").disabled = !data.enabled;
    $("ai-connections").hidden = !data.profiles.length;
    fillOptions(
      "ai-profile",
      data.profiles.map((p) => ({
        id: p.id,
        name: p.label + (p.connected ? "" : " · cần đăng nhập lại"),
      })),
    );
    if (data.activeProfileId) $("ai-profile").value = data.activeProfileId;
    if (hasChatGPT && hasApiKey) {
      const selectedSource =
        $("ai-source").value === "api-key" ? "api-key" : "chatgpt";
      fillOptions("ai-source", [
        { id: "chatgpt", name: active.label },
        { id: "api-key", name: provider.label },
      ]);
      $("ai-source").value = selectedSource;
      $("ai-source-wrap").hidden = false;
    } else {
      $("ai-source-wrap").hidden = true;
      $("ai-source").replaceChildren();
    }
    const selected = activeAIProvider();
    aiSelectedSource = selected;
    if (selected === "api-key") {
      $("ai-intro-target").textContent = provider.label;
      $("ai-model-label").textContent = "Model AI";
      $("ai-consent-target").textContent = `${provider.label} (API key máy chủ)`;
      fillOptions("ai-model", provider.models);
      $("ai-status").textContent =
        `Đang sẵn sàng với ${provider.label} (API key máy chủ). Bạn có thể tạo bản nháp AI ngay.`;
      $("ai-generate").disabled =
        !canGenerateAI() || busy.has($("ai-plan-form"));
      return;
    }
    $("ai-intro-target").textContent = "ChatGPT";
    $("ai-model-label").textContent = "Model từ tài khoản của bạn";
    $("ai-consent-target").textContent = "ChatGPT";
    if (selected === "chatgpt") {
      $("ai-status").textContent =
        `Đang dùng ${active.label}. Hạn mức được quản lý trong ChatGPT.`;
      $("ai-generate").disabled =
        !canGenerateAI() || busy.has($("ai-plan-form"));
      if (
        refreshModels ||
        previous !== data.activeProfileId ||
        previousSource !== "chatgpt" ||
        !$("ai-model").value
      ) {
        $("ai-generate").disabled = true;
        if (previous !== data.activeProfileId || previousSource !== "chatgpt")
          fillOptions("ai-model", [], "Đang tải model của kết nối này…");
        const result = await api("/ai/models");
        if (current !== aiRequest) return;
        fillOptions("ai-model", result.data.models);
        $("ai-generate").disabled =
          !result.data.models.length || busy.has($("ai-plan-form"));
        if (!result.data.models.length)
          $("ai-status").textContent =
            "Kết nối chưa có model khả dụng. Kiểm tra quyền sử dụng tại ChatGPT.";
      }
      return;
    }
    let statusText = !data.enabled
      ? "Kết nối ChatGPT hỗ trợ bản UP local tại 127.0.0.1 trên máy của bạn. Bạn vẫn dùng được mọi thao tác thủ công."
      : active?.connected
        ? "Đã đăng nhập nhưng chưa cấp quyền sử dụng AI. Chọn Đăng nhập lại để cấp quyền, hoặc tiếp tục dùng kế hoạch có sẵn."
        : "Chưa kết nối ChatGPT. Chọn Continue with ChatGPT để dùng tài khoản của bạn.";
    if (
      window.location.hostname === "localhost" &&
      !data.enabled &&
      !provider.enabled
    ) {
      statusText +=
        " Nếu chạy local trên máy, mở http://127.0.0.1:8000 hoặc cấu hình UP_LLM_API_KEY trong .env.";
    }
    $("ai-status").textContent = statusText;
    $("ai-generate").disabled = true;
    fillOptions("ai-model", [], "Kết nối và cấp quyền ChatGPT trước");
  }
  $("ai-source").addEventListener("change", () => {
    loadAIConnection(false).catch((error) => {
      if (!error.cancelled) $("ai-status").textContent = error.message;
    });
  });
  async function connectChatGPT(profileId = null) {
    const popup = window.open("about:blank", "_blank");
    if (popup) popup.opener = null;
    const attempt = ++aiConnectAttempt;
    const generation = state.generation;
    const before = aiConnection?.connectionRevision || 0;
    try {
      const { data } = await api("/ai/chatgpt/connect", {
        method: "POST",
        body: { profileId },
      });
      if (popup) popup.location.href = data.authorizationUrl;
      else {
        const link = node("a", "Mở trang đăng nhập ChatGPT ↗");
        link.href = data.authorizationUrl;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        $("ai-status").replaceChildren(
          "Trình duyệt đã chặn cửa sổ đăng nhập. ",
          link,
        );
      }
      const until = Date.now() + data.expiresIn * 1000;
      const poll = async () => {
        if (
          attempt !== aiConnectAttempt ||
          generation !== state.generation ||
          !state.token ||
          Date.now() >= until
        )
          return;
        try {
          const result = await api("/ai/chatgpt");
          if (attempt !== aiConnectAttempt || generation !== state.generation)
            return;
          if (result.data.connectionRevision > before) {
            await loadAIConnection(true);
            message(
              "weekplan-message",
              "Kết nối đã được cập nhật. Kiểm tra tài khoản và model trước khi tạo bản nháp.",
            );
            return;
          }
        } catch (error) {
          if (!error.cancelled) $("ai-status").textContent = error.message;
          return;
        }
        setTimeout(poll, 3000);
      };
      setTimeout(poll, 1500);
    } catch (error) {
      popup?.close();
      throw error;
    }
  }
  $("ai-connect").addEventListener("click", (event) =>
    run("weekplan-message", event.currentTarget, () => connectChatGPT()),
  );
  $("ai-reconnect").addEventListener("click", (event) =>
    run("weekplan-message", event.currentTarget, () =>
      connectChatGPT($("ai-profile").value),
    ),
  );
  $("ai-refresh").addEventListener("click", (event) =>
    run("weekplan-message", event.currentTarget, () => loadAIConnection(true)),
  );
  $("ai-select").addEventListener("click", (event) =>
    run("weekplan-message", event.currentTarget, async () => {
      await api("/ai/chatgpt/select", {
        method: "POST",
        body: { profileId: $("ai-profile").value },
      });
      await loadAIConnection(true);
    }),
  );
  $("ai-disconnect").addEventListener("click", (event) =>
    run("weekplan-message", event.currentTarget, async () => {
      if (
        !confirm(
          "Ngắt kết nối ChatGPT này? Dữ liệu và bản nháp trong UP được giữ lại.",
        )
      )
        return;
      const { data } = await api(
        `/ai/chatgpt/${encodeURIComponent($("ai-profile").value)}`,
        { method: "DELETE" },
      );
      aiConnectAttempt++;
      await loadAIConnection(true);
      message(
        "weekplan-message",
        data.remoteRevoked
          ? "Đã ngắt kết nối ChatGPT."
          : "Đã xóa token trên máy. Chưa xác nhận được thu hồi từ xa; kiểm tra kết nối trong cài đặt ChatGPT.",
      );
    }),
  );
  formAction("ai-plan-form", "weekplan-message", async (form) => {
    const settings = $("plan-form");
    const weekStart = value(settings, "weekStart");
    if (!weekStart || new Date(`${weekStart}T12:00:00`).getDay() !== 1)
      throw new Error(
        "Chọn Thứ Hai đầu tuần trong phần Phác thảo tuần của bạn.",
      );
    if (!value(settings, "focus"))
      throw new Error("Điền mục tiêu tuần trong phần Phác thảo tuần của bạn.");
    const provider = activeAIProvider() || "chatgpt";
    const providerLabel =
      provider === "api-key" ? aiProvider?.label || "AI" : "ChatGPT";
    message(
      "weekplan-message",
      `${providerLabel} đang tạo đề xuất. Lịch chỉ thay đổi sau khi bạn xem và xác nhận.`,
    );
    const goals = {
      focus: value(settings, "focus"),
      workoutDaysPerWeek: Number(value(settings, "workoutDaysPerWeek")),
      maxStudyHoursPerDay: Number(value(settings, "maxStudyHoursPerDay")),
    };
    if (value(settings, "dailyCalorieTargetKcal"))
      goals.dailyCalorieTargetKcal = Number(
        value(settings, "dailyCalorieTargetKcal"),
      );
    const { data } = await api("/ai/week-plans", {
      method: "POST",
      body: {
        plan: { weekStart, mode: "byoai-export", goals },
        requestText: value(form, "requestText"),
        model: value(form, "model"),
        shareContext: field(form, "shareContext").checked,
        provider,
      },
    });
    await readPlan(data.plan.id);
    $("plan-detail").scrollIntoView({ block: "start" });
    message(
      "weekplan-message",
      `Đã lưu bản nháp từ ${providerLabel}. Xem từng mục, chỉnh nếu cần, rồi xác nhận các mục phù hợp.`,
    );
  });
  $("reload-plans").addEventListener("click", (event) =>
    run("weekplan-message", event.currentTarget, loadPlans),
  );
  // Proposals become scheduled resources only after explicit user confirmation.
  formAction("plan-form", "weekplan-message", async (form) => {
    const weekStart = value(form, "weekStart");
    if (new Date(`${weekStart}T12:00:00`).getDay() !== 1)
      throw new Error("Ngày bắt đầu tuần phải là Thứ Hai.");
    const goals = {
      focus: value(form, "focus"),
      workoutDaysPerWeek: Number(value(form, "workoutDaysPerWeek")),
      maxStudyHoursPerDay: Number(value(form, "maxStudyHoursPerDay")),
      notes: value(form, "notes") || null,
    };
    if (value(form, "dailyCalorieTargetKcal"))
      goals.dailyCalorieTargetKcal = Number(
        value(form, "dailyCalorieTargetKcal"),
      );
    const { data } = await api("/week-plans", {
      method: "POST",
      body: {
        weekStart,
        mode: value(form, "mode"),
        goals,
        ...(value(form, "mode") === "weekly"
          ? {
              routineId: value(form, "routineId") || null,
              mealTemplateIds: [...$("weekly-templates").selectedOptions].map(
                (o) => o.value,
              ),
            }
          : {}),
      },
    });
    $("plan-id").value = data.id;
    await readPlan(data.id);
    message(
      "weekplan-message",
      "Đã lưu bản nháp trong danh sách kế hoạch. Xem trước và xác nhận các mục để đưa vào lịch.",
    );
  });
  formAction("read-plan-form", "weekplan-message", async (form) => {
    await readPlan(value(form, "id"));
  });
  async function readPlan(id) {
    const editor = document.querySelector(".draft-editor");
    if (editor && dirtyForms.has(editor.id) && !discardForm(editor.id)) return;
    const { data: plan, etag } = await api(
      `/week-plans/${encodeURIComponent(id)}`,
    );
    if (state.plan?.id !== plan.id || state.planEtag !== etag)
      state.pendingPlanAccept = null;
    state.plan = plan;
    state.planEtag = etag;
    $("plan-id").value = plan.id;
    await loadTogether([loadExerciseOptions, loadFoodOptions]);
    renderPlan(plan);
    await loadPlans();
  }

  function renderPlan(plan) {
    const target = $("plan-detail");
    for (const form of target.querySelectorAll(".draft-editor")) {
      clearDirty(form);
      guardedForms.delete(form.id);
    }
    target.replaceChildren();
    const head = node("div", null, "item-head");
    head.append(
      node("h3", `Tuần ${plan.weekStart}`),
      node("span", labels[plan.status] || plan.status, "badge"),
    );
    target.append(
      head,
      node(
        "p",
        `Trạng thái: ${labels[plan.status] || plan.status}`,
        "detail-meta",
      ),

      button("Làm mới kế hoạch", (event) =>
        run("weekplan-message", event.currentTarget, () => readPlan(plan.id)),
      ),
    );
    if (plan.rationale) target.append(node("p", plan.rationale, "small muted"));
    if (plan.failureReason)
      target.append(node("p", plan.failureReason, "message error"));
    if (plan.exportPrompt) {
      const label = node("label", "Hướng dẫn cho trợ lý AI");
      const prompt = node("textarea", null, "export-prompt");
      prompt.value = plan.exportPrompt;
      prompt.readOnly = true;
      prompt.id = "export-prompt";
      label.append(prompt);
      target.append(
        label,
        button("Sao chép hướng dẫn", (event) =>
          run("weekplan-message", event.currentTarget, async () => {
            try {
              await navigator.clipboard.writeText(plan.exportPrompt);
              message(
                "weekplan-message",
                "Đã sao chép hướng dẫn để dán vào trợ lý AI.",
              );
            } catch {
              prompt.focus();
              prompt.select();
              message(
                "weekplan-message",
                "Hướng dẫn đã được chọn. Nhấn Ctrl+C hoặc ⌘C để sao chép.",
              );
            }
          }),
        ),
      );
    }
    if (!plan.items.length && !plan.exportPrompt)
      target.append(node("p", "Bản nháp chưa có mục đề xuất.", "empty below"));
    if (plan.status === "awaiting-input") {
      const form = node("form", null, "below");
      form.id = "import-plan-form";
      const label = node("label", "JSON từ trợ lý AI");
      const input = node("textarea");
      input.id = "plan-json";
      input.name = "json";
      input.rows = 10;
      input.required = true;
      input.maxLength = 250000;
      input.placeholder =
        '{"items": [{"kind": "task", "dayDate": "…", "startAt": "…", "endAt": "…", "title": "…", "payload": {"priority": "high", "estimateMinutes": 60}}]}';
      label.append(input);
      const submit = node("button", "Nhập JSON để xem trước", "primary");
      submit.type = "submit";
      form.append(label, submit);
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        run("weekplan-message", form, () => importPlan(plan.id, input.value));
      });
      target.append(form);
    }
    const canAccept = ["draft", "partially_accepted"].includes(plan.status);
    let previousDay;
    for (const item of [...plan.items].sort((a, b) =>
      a.startAt.localeCompare(b.startAt),
    )) {
      if (previousDay !== item.dayDate) {
        target.append(
          node(
            "h3",
            new Intl.DateTimeFormat("vi-VN", {
              weekday: "long",
              day: "2-digit",
              month: "2-digit",
              timeZone: "UTC",
            }).format(new Date(item.dayDate + "T12:00:00Z")),
            "below",
          ),
        );
        previousDay = item.dayDate;
      }
      const block = node("article", null, "plan-item");
      block.dataset.planItemId = item.id;
      if (canAccept && !item.accepted) {
        const label = node("label", null, "plan-selection");
        const check = node("input");
        check.type = "checkbox";
        check.name = "plan-item";
        check.value = item.id;
        label.append(check, node("span", `Chọn ${item.title}`));
        block.append(label);
      }
      block.append(
        node("span", labels[item.kind] || item.kind, "pill"),
        node("p", `${when(item.startAt)} → ${when(item.endAt)}`),
        node("strong", item.title),
      );
      if (item.summary) block.append(node("p", item.summary));
      const details = node("details", null, "plan-details");
      details.append(
        node("summary", "Nội dung đề xuất"),
        humanContent(item.kind, item.payload),
      );
      block.append(details);
      if (canAccept && !item.accepted)
        block.append(
          button("Chỉnh mục đề xuất", (click) =>
            run("weekplan-message", click.currentTarget, () =>
              openItemEditor(plan, item, block),
            ),
          ),
        );
      if (item.accepted) {
        block.append(node("p", "Đã thêm vào lịch", "pill is-done"));
        const refs = node("div", null, "resource-links");
        for (const ref of item.createdResources || []) {
          const label = ref.resourceUri.includes("/events/")
            ? "Lịch công việc"
            : ref.resourceUri.includes("/tasks/")
              ? "Công việc"
              : labels[ref.kind];
          refs.append(
            button(`Xem ${label}`, (event) =>
              run("weekplan-message", event.currentTarget, () =>
                showPlanResource(ref, block),
              ),
            ),
          );
        }
        block.append(refs);
      }
      target.append(block);
    }
    if (canAccept) {
      const controls = node("div", null, "actions below");
      controls.append(
        button("Thêm các mục đã chọn", () => confirmPlan(false), "primary"),
        button("Thêm tất cả vào lịch", () => confirmPlan(true), "primary"),
      );
      target.append(controls);
    }
    if (
      ["awaiting-input", "draft", "partially_accepted"].includes(plan.status)
    ) {
      const reject = button(
        "Từ chối phần còn lại",
        (event) =>
          run("weekplan-message", event.currentTarget, () =>
            rejectPlan(plan.id),
          ),
        "danger below-sm",
      );
      reject.id = "reject-plan";
      target.append(reject);
    }
    target.append(
      node(
        "p",
        "Các mục đã chọn sẽ được thêm vào lịch. Ghi kết quả tập và bữa ăn sau khi thực hiện.",
        "small muted below",
      ),
    );
  }

  async function importPlan(id, json) {
    let body;
    try {
      body = JSON.parse(json);
    } catch {
      throw new Error("JSON chưa hợp lệ. Kiểm tra dấu ngoặc và dấu phẩy.");
    }
    await api(`/week-plans/${id}:import`, {
      method: "POST",
      body,
      etag: state.planEtag,
    });
    await readPlan(id);
    message(
      "weekplan-message",
      "Đã nhập bản nháp. Xem từng mục trước khi nhận; chưa tạo lịch hoặc nhật ký.",
    );
  }

  async function rejectPlan(id) {
    if (!confirm("Từ chối các mục chưa nhận? Các mục đã nhận vẫn được giữ."))
      return;
    await api(`/week-plans/${id}:reject`, {
      method: "POST",
      etag: state.planEtag,
    });
    await readPlan(id);
    message(
      "weekplan-message",
      "Đã từ chối phần chưa nhận. Dữ liệu từ các mục đã nhận vẫn được giữ.",
    );
  }

  async function showPlanResource(ref, block) {
    const path = ref.resourceUri.replace(/^\/api\/v1/, "");
    if (path.startsWith("/workout-sessions/")) {
      await openPage("fitness");
      if (!state.token) return;
      await run("fitness-message", null, () => loadSession(ref.resourceId));
      return;
    }
    const { data } = await api(path);
    const isPlannedMeal = path.startsWith("/planned-meals/");
    if (isPlannedMeal && data.status === "planned") {
      await openPlannedMealForm(data);
      return;
    }
    let output = block.querySelector(".saved-resource");
    if (!output) {
      output = node("div", null, "saved-resource human-content");
      block.append(output);
    }
    output.replaceChildren(node("strong", data.title));
    if (isPlannedMeal)
      output.append(node("p", labels[data.status] || data.status));
    else if (path.startsWith("/events/")) {
      output.append(
        node("p", `${when(data.startAt)} → ${when(data.endAt)}`),
        button("Sửa sự kiện", () =>
          run("weekplan-message", null, async () => {
            await openPage("planner");
            await editEvent(data.id);
          }),
        ),
      );
    } else {
      output.append(node("p", labels[data.status] || data.status));
      if (data.dueAt)
        output.append(node("p", `Hạn hoàn thành: ${when(data.dueAt)}`));
      if (data.estimateMinutes)
        output.append(node("p", `${data.estimateMinutes} phút dự kiến`));
      if (data.description) output.append(node("p", data.description));
    }
  }

  function confirmPlan(acceptAll) {
    run("weekplan-message", $("plan-detail"), async () => {
      const plan = state.plan;
      const ids = [
        ...document.querySelectorAll(
          '#plan-detail input[name="plan-item"]:checked',
        ),
      ].map((el) => el.value);
      if (!acceptAll && !ids.length)
        throw new Error("Hãy chọn ít nhất một mục.");
      const body = acceptAll
        ? { acceptAll: true }
        : { acceptAll: false, itemIds: ids };
      if (
        !confirm(
          acceptAll
            ? "Thêm tất cả mục còn lại vào lịch của bạn?"
            : `Thêm ${ids.length} mục đã chọn vào lịch của bạn?`,
        )
      )
        return;
      const signature = JSON.stringify({
        id: plan.id,
        etag: state.planEtag,
        body,
      });
      if (state.pendingPlanAccept?.signature !== signature) {
        state.pendingPlanAccept = {
          signature,
          key: crypto.randomUUID(),
          etag: state.planEtag,
          body,
        };
      }
      const pending = state.pendingPlanAccept;
      const result = await api(`/week-plans/${plan.id}:accept`, {
        method: "POST",
        body: pending.body,
        etag: pending.etag,
        idempotencyKey: pending.key,
      });
      await readPlan(plan.id);
      message(
        "weekplan-message",
        `Đã thêm ${result.data.acceptedCount} mục vào lịch của bạn.`,
      );
    });
  }

  const library = {
    routineEdit: null,
    templateEdit: null,
    routinePage: 1,
    templatePage: 1,
  };
  guardedForms.add("routine-form");
  guardedForms.add("template-form");
  guardedForms.add("food-create-form");
  function resetLibrary() {
    library.routineEdit = library.templateEdit = null;
    library.routinePage = library.templatePage = 1;
    for (const id of [
      "routine-list",
      "template-list",
      "routine-exercises",
      "template-items",
      "daily-summary",
      "routine-pagination",
      "template-pagination",
    ])
      $(id).replaceChildren();
    fillOptions("weekly-routine", [], "Bài minh họa");
    fillOptions("weekly-templates", []);
    $("routine-save").textContent = "Lưu buổi tập mẫu";
    $("template-save").textContent = "Lưu bữa mẫu";
    $("routine-cancel").hidden = $("template-cancel").hidden = true;
  }
  function control(label, name, type, value, min, max) {
    const wrap = node("label", label),
      input = node("input");
    input.name = name;
    input.type = type;
    input.value = value ?? "";
    if (min != null) input.min = min;
    if (max != null) input.max = max;
    if (type === "number") input.step = "any";
    input.required = true;
    wrap.append(input);
    return wrap;
  }
  function pickerSearch(select, kind) {
    const search = node("input", null, "picker-search");
    search.type = "search";
    search.maxLength = 100;
    search.placeholder = kind === "exercise" ? "Tìm bài tập…" : "Tìm món ăn…";
    search.setAttribute("aria-label", search.placeholder.replace("…", ""));
    let timer,
      sequence = 0;
    search.addEventListener("input", () => {
      clearTimeout(timer);
      const request = ++sequence;
      timer = setTimeout(async () => {
        try {
          const { data } = await api(
            `/${kind === "exercise" ? "exercises" : "foods"}${query({ page: 1, size: 100, q: search.value.trim() })}`,
          );
          if (request !== sequence || !select.isConnected) return;
          const key = kind === "exercise" ? "exercises" : "foods";
          state[key] = mergeCatalog(state[key], data.items);
          const old = select.value;
          select.replaceChildren(
            ...data.items.map(
              (item) =>
                new Option(
                  kind === "food" ? foodLabel(item) : item.name,
                  item.id,
                ),
            ),
          );
          if (data.items.some((item) => item.id === old)) select.value = old;
          select.disabled = !data.items.length;
          if (!data.items.length)
            select.append(
              new Option("Không có kết quả. Thử từ khóa khác.", ""),
            );
        } catch (error) {
          if (!error.cancelled && select.isConnected)
            message(
              kind === "exercise" ? "fitness-message" : "nutrition-message",
              error.message,
              true,
            );
        }
      }, 250);
    });
    return search;
  }
  function routineRow(exercise = {}) {
    const row = node("div", null, "item"),
      select = node("select");
    row.dataset.routineRow = "";
    select.name = "exerciseId";
    select.setAttribute("aria-label", "Bài tập");
    select.required = true;
    for (const e of state.exercises) select.append(new Option(e.name, e.id));
    if (exercise.exerciseId) select.value = exercise.exerciseId;
    const label = node("label", "Bài tập");
    label.append(pickerSearch(select, "exercise"), select);
    row.append(label);
    const numbers = node("div", null, "form-row");
    numbers.append(
      control("Hiệp", "sets", "number", exercise.sets ?? 3, 1, 50),
      control("Số lần", "reps", "number", exercise.reps ?? 10, 1, 10000),
      control(
        "Tạ (kg)",
        "weightKg",
        "number",
        exercise.weightKg ?? 0,
        0,
        10000,
      ),
    );
    const essential = node("label", "Bài thiết yếu "),
      check = node("input");
    check.type = "checkbox";
    check.name = "essential";
    check.checked = exercise.essential ?? true;
    essential.append(check);
    const policy = node("details", null, "form-options below-sm");
    policy.append(
      node("summary", "Khi dùng phiên bản ngắn"),
      control(
        "Hiệp tối thiểu",
        "minimumSets",
        "number",
        exercise.minimumSets ?? 1,
        1,
        50,
      ),
      essential,
    );
    row.append(
      numbers,
      policy,
      button(
        "Bỏ bài",
        () => {
          row.remove();
          markDirty($("routine-form"));
        },
        "text-button",
      ),
    );
    $("routine-exercises").append(row);
  }
  function templateRow(item = {}) {
    const row = node("div", null, "item"),
      select = node("select");
    row.dataset.templateRow = "";
    select.name = "foodId";
    select.setAttribute("aria-label", "Thực phẩm");
    select.required = true;
    for (const food of state.foods)
      select.append(
        new Option(
          `${displayFoodName(food.name)} · ${food.servingSize} ${food.servingUnit}`,
          food.id,
        ),
      );
    if (item.foodId) select.value = item.foodId;
    const label = node("label", "Thực phẩm");
    label.append(pickerSearch(select, "food"), select);
    row.append(
      label,
      control("Số phần", "servings", "number", item.servings ?? 1, 0.1, 50),
      button(
        "Bỏ món",
        () => {
          row.remove();
          markDirty($("template-form"));
        },
        "text-button",
      ),
    );
    $("template-items").append(row);
  }
  $("add-routine-exercise").addEventListener("click", () => {
    if (!state.exercises.length)
      return message("fitness-message", "Đợi thư viện bài tập tải xong.", true);
    routineRow();
    markDirty($("routine-form"));
  });
  $("template-add").addEventListener("click", () => {
    if (!state.foods.length)
      return message(
        "nutrition-message",
        "Đợi thư viện thực phẩm tải xong.",
        true,
      );
    templateRow();
    markDirty($("template-form"));
  });
  function cancelRoutine() {
    library.routineEdit = null;
    $("routine-form").reset();
    $("routine-exercises").replaceChildren();
    $("routine-save").textContent = "Lưu buổi tập mẫu";
    $("routine-cancel").hidden = true;
    $("routine-editor").open = false;
    clearDirty($("routine-form"));
  }
  function cancelTemplate() {
    library.templateEdit = null;
    $("template-form").reset();
    $("template-items").replaceChildren();
    $("template-save").textContent = "Lưu bữa mẫu";
    $("template-cancel").hidden = true;
    $("template-editor").open = false;
    clearDirty($("template-form"));
  }
  $("routine-cancel").addEventListener("click", cancelRoutine);
  $("template-cancel").addEventListener("click", cancelTemplate);
  async function routineDraft(data, edit = null) {
    if (!discardForm("routine-form")) return;
    cancelRoutine();
    library.routineEdit = edit;
    $("routine-editor").open = true;
    $("routine-options").open = data.shortDurationMinutes != null;
    field($("routine-form"), "title").value = data.title;
    field($("routine-form"), "duration").value = data.estimatedDurationMinutes;
    field($("routine-form"), "shortDuration").value =
      data.shortDurationMinutes ?? "";
    data.exercises.forEach(routineRow);
    $("routine-save").textContent = edit
      ? "Lưu thay đổi mẫu"
      : "Lưu buổi tập mẫu";
    $("routine-cancel").hidden = !edit;
    $("routine-library").scrollIntoView({ block: "start" });
    field($("routine-form"), "title").focus();
    if (!edit) markDirty($("routine-form"));
  }
  async function templateDraft(data, edit = null) {
    if (!discardForm("template-form")) return;
    cancelTemplate();
    library.templateEdit = edit;
    $("template-editor").open = true;
    $("template-options").open = !!edit;
    const form = $("template-form");
    field(form, "title").value = data.title;
    field(form, "mealType").value = data.mealType;
    field(form, "duration").value = data.estimatedDurationMinutes || 30;
    field(form, "cost").value = data.estimatedCostVnd ?? "";
    data.items.forEach(templateRow);
    $("template-save").textContent = edit ? "Lưu thay đổi mẫu" : "Lưu bữa mẫu";
    $("template-cancel").hidden = !edit;
    form.scrollIntoView({ block: "center" });
    field(form, "title").focus();
    if (!edit) markDirty(form);
  }
  formAction("routine-form", "fitness-message", async (form) => {
    const exercises = [
      ...$("routine-exercises").querySelectorAll("[data-routine-row]"),
    ].map((row) => {
      const get = (n) => row.querySelector(`[name=${n}]`);
      return {
        exerciseId: get("exerciseId").value,
        sets: Number(get("sets").value),
        reps: Number(get("reps").value),
        weightKg: Number(get("weightKg").value),
        minimumSets: Number(get("minimumSets").value),
        essential: get("essential").checked,
      };
    });
    if (!exercises.length)
      throw new Error("Thêm ít nhất một bài vào buổi tập mẫu.");
    const edit = library.routineEdit;
    await api(edit ? `/workout-routines/${edit.id}` : "/workout-routines", {
      method: edit ? "PUT" : "POST",
      etag: edit?.etag,
      body: {
        title: value(form, "title"),
        estimatedDurationMinutes: Number(value(form, "duration")),
        shortDurationMinutes: value(form, "shortDuration")
          ? Number(value(form, "shortDuration"))
          : null,
        exercises,
      },
    });
    cancelRoutine();
    library.routinePage = 1;
    await loadRoutines();
    message("fitness-message", "Đã lưu buổi tập mẫu.");
  });
  formAction("template-form", "nutrition-message", async (form) => {
    const items = [
      ...$("template-items").querySelectorAll("[data-template-row]"),
    ].map((row) => ({
      foodId: row.querySelector("[name=foodId]").value,
      servings: Number(row.querySelector("[name=servings]").value),
    }));
    if (!items.length) throw new Error("Thêm ít nhất một món vào mẫu.");
    const edit = library.templateEdit;
    await api(edit ? `/meal-templates/${edit.id}` : "/meal-templates", {
      method: edit ? "PUT" : "POST",
      etag: edit?.etag,
      body: {
        title: value(form, "title"),
        mealType: value(form, "mealType"),
        estimatedDurationMinutes: Number(value(form, "duration")),
        estimatedCostVnd: value(form, "cost")
          ? Number(value(form, "cost"))
          : null,
        items,
      },
    });
    cancelTemplate();
    library.templatePage = 1;
    await loadTemplates();
    message("nutrition-message", "Đã lưu bữa ăn mẫu.");
  });
  formAction("food-create-form", "nutrition-message", async (form) => {
    const body = {};
    for (const n of ["name", "servingUnit"]) body[n] = value(form, n);
    body.source = value(form, "source") || "Người dùng tự nhập";
    for (const n of [
      "servingSize",
      "caloriesKcal",
      "proteinG",
      "carbsG",
      "fatG",
    ])
      body[n] = Number(value(form, n));
    body.allergens = split(value(form, "allergens"));
    body.allergenDataKnown = field(form, "allergenDataKnown").checked;
    const created = await api("/foods", { method: "POST", body });
    state.foods = mergeCatalog(state.foods, [created.data]);
    form.reset();
    await loadFoods();
    await loadFoodOptions();
    message(
      "nutrition-message",
      "Đã lưu thực phẩm riêng. Có thể chọn món này khi ghi bữa hoặc tạo mẫu.",
    );
  });
  function scheduleControl(card, kind, id, version) {
    const form = node("form", null, "below-sm"),
      label = node("label", "Lên lịch lúc"),
      time = node("input");
    time.type = "datetime-local";
    time.required = true;
    time.value = localInput();
    label.append(time);
    const save = node("button", "Lưu lịch dự kiến", "secondary");
    save.type = "submit";
    form.append(label, save);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      run(
        kind === "workout-routines" ? "fitness-message" : "nutrition-message",
        form,
        async () => {
          await api(`/${kind}/${id}:schedule`, {
            method: "POST",
            etag: `"${version}"`,
            body: { scheduledAt: new Date(time.value).toISOString() },
          });
          if (kind === "workout-routines") await loadSessions();
          message(
            kind === "workout-routines"
              ? "fitness-message"
              : "nutrition-message",
            "Đã tạo lịch dự kiến. Kết quả thực tế chưa được ghi.",
          );
        },
      );
    });
    const disclosure = node("details", null, "form-options below-sm");
    disclosure.append(node("summary", "Lên lịch từ mẫu"), form);
    card.append(disclosure);
  }
  async function loadRoutines() {
    const { data } = await api(
      `/workout-routines?page=${library.routinePage}&size=${pageSize}`,
    );
    $("routine-list").replaceChildren(
      ...data.items.map((r) => {
        const card = node("article", null, "item");
        card.dataset.routineId = r.id;
        card.append(
          node("h3", r.title),
          node(
            "p",
            `${r.estimatedDurationMinutes} phút · ${r.exercises.length} bài${r.shortDurationMinutes ? ` · Bản ngắn ${r.shortDurationMinutes} phút` : ""}`,
          ),
        );
        const actions = node("div", null, "actions");
        actions.append(
          button("Sửa mẫu", (click) =>
            run("fitness-message", click.currentTarget, async () => {
              const x = await api(`/workout-routines/${r.id}`);
              await routineDraft(x.data, { id: r.id, etag: x.etag });
            }),
          ),
          button(
            "Xóa mẫu",
            (click) =>
              run("fitness-message", click.currentTarget, async () => {
                if (
                  !confirm(
                    `Xóa mẫu “${r.title}”? Các buổi đã lên lịch vẫn được giữ.`,
                  )
                )
                  return;
                await api(`/workout-routines/${r.id}`, {
                  method: "DELETE",
                  etag: `"${r.version}"`,
                });
                if (library.routineEdit?.id === r.id) cancelRoutine();
                await loadRoutines();
              }),
            "danger",
          ),
        );
        card.append(actions);
        scheduleControl(card, "workout-routines", r.id, r.version);
        return card;
      }),
    );
    if (!data.items.length)
      empty(
        "routine-list",
        "Chưa có buổi tập mẫu. Tạo một mẫu để lên lịch nhanh cho lần sau.",
      );
    paginate("routine-pagination", data, library.routinePage, (p) => {
      library.routinePage = p;
      run("fitness-message", null, loadRoutines);
    });
  }
  async function loadTemplates() {
    const { data } = await api(
      `/meal-templates?page=${library.templatePage}&size=${pageSize}`,
    );
    $("template-list").replaceChildren(
      ...data.items.map((t) => {
        const card = node("article", null, "item");
        card.dataset.templateId = t.id;
        card.append(
          node("h3", t.title),
          node(
            "p",
            `${labels[t.mealType]} · ${num(t.totalCaloriesKcal)} kcal · ${t.estimatedDurationMinutes} phút · ${t.estimatedCostVnd == null ? "Chưa rõ chi phí" : num(t.estimatedCostVnd) + " VND (ước tính)"}`,
          ),
        );
        const actions = node("div", null, "actions");
        actions.append(
          button("Điền bữa đã ăn", (click) =>
            run("nutrition-message", click.currentTarget, async () => {
              if (!discardForm("meal-form")) return;
              const { data: latest } = await api(`/meal-templates/${t.id}`);
              resetMealForm();
              field($("meal-form"), "mealType").value = latest.mealType;
              state.mealItems = latest.items.map((i) => ({
                ...i,
                servings: Number(i.servings),
                foodName: displayFoodName(
                  state.foods.find((f) => f.id === i.foodId)?.name ||
                    "Thực phẩm trong mẫu",
                ),
              }));
              renderMealDraft();
              markDirty($("meal-form"));
              $("meal-form").scrollIntoView({ block: "center" });
              message(
                "nutrition-message",
                "Đã điền từ mẫu. Kiểm lại khẩu phần bạn thực sự đã ăn trước khi lưu.",
              );
            }),
          ),
          button("Sửa mẫu", (click) =>
            run("nutrition-message", click.currentTarget, async () => {
              const x = await api(`/meal-templates/${t.id}`);
              await templateDraft(x.data, { id: t.id, etag: x.etag });
            }),
          ),
          button(
            "Xóa mẫu",
            (click) =>
              run("nutrition-message", click.currentTarget, async () => {
                if (
                  !confirm(
                    `Xóa mẫu “${t.title}”? Nhật ký và lịch đã tạo vẫn được giữ.`,
                  )
                )
                  return;
                await api(`/meal-templates/${t.id}`, {
                  method: "DELETE",
                  etag: `"${t.version}"`,
                });
                if (library.templateEdit?.id === t.id) cancelTemplate();
                await loadTemplates();
              }),
            "danger",
          ),
        );
        card.append(actions);
        scheduleControl(card, "meal-templates", t.id, t.version);
        return card;
      }),
    );
    if (!data.items.length)
      empty(
        "template-list",
        "Chưa có bữa mẫu. Thêm món hoặc lưu mẫu từ một nhật ký đã ghi.",
      );
    paginate("template-pagination", data, library.templatePage, (p) => {
      library.templatePage = p;
      run("nutrition-message", null, loadTemplates);
    });
  }
  async function loadDaySummary() {
    const date = $("summary-date").value;
    if (!date) return;
    const { data } = await api(`/nutrition-summary?date=${date}`);
    if ($("summary-date").value !== date) return;
    $("daily-summary").replaceChildren(
      stats([
        [`${num(data.totalCaloriesKcal)} kcal`, `${data.mealCount} bữa đã ghi`],
        [`${num(data.totalProteinG)} g`, "đạm"],
        [`${num(data.totalCarbsG)} g`, "carb"],
        [`${num(data.totalFatG)} g`, "béo"],
      ]),
      node(
        "p",
        data.targetCaloriesKcal
          ? `Mục tiêu tham khảo ${num(data.targetCaloriesKcal)} kcal · ${data.timezone}`
          : `Chưa có mục tiêu từ hồ sơ · ${data.timezone}`,
      ),
    );
  }
  $("summary-date").addEventListener("change", () =>
    run("nutrition-message", null, loadDaySummary),
  );
  async function loadWeeklyChoices() {
    const r = await api("/workout-routines?page=1&size=100"),
      m = await api("/meal-templates?page=1&size=100");
    fillOptions("weekly-routine", r.data.items, "Bài minh họa");
    $("weekly-routine").disabled = false;
    fillOptions("weekly-templates", m.data.items);
  }
  const previousSetButton = button("Dùng thông số lần gần nhất", (click) =>
    run("fitness-message", click.currentTarget, async () => {
      const id = value($("set-form"), "exerciseId");
      if (!id) return;
      const { data } = await api(`/exercises/${id}/last-set`);
      if (!data.item) throw new Error("Chưa có hiệp đã ghi cho bài này.");
      for (const n of ["reps", "weightKg", "rpe"])
        field($("set-form"), n).value = data.item[n] ?? "";
      markDirty($("set-form"));
      message(
        "fitness-message",
        "Đã điền thông số cũ. Sửa theo hiệp vừa thực hiện rồi lưu.",
      );
    }),
  );
  $("set-form").append(previousSetButton);
  async function openItemEditor(plan, item, block) {
    if (block.querySelector(".draft-editor")) return;
    const previous = document.querySelector(".draft-editor");
    if (previous) {
      if (!discardForm(previous.id)) return;
      clearDirty(previous);
      guardedForms.delete(previous.id);
      previous.remove();
    }
    await loadExerciseOptions();
    await loadFoodOptions();
    const form = node("form", null, "draft-editor below");
    form.id = `draft-editor-${item.id}`;
    guardedForms.add(form.id);
    form.append(control("Tiêu đề", "title", "text", item.title));
    form.querySelector("[name=title]").maxLength =
      item.kind === "workout" ? 120 : 200;
    form.append(
      control("Ngày", "dayDate", "date", item.dayDate),
      control("Bắt đầu", "startAt", "datetime-local", localInput(item.startAt)),
      control("Kết thúc", "endAt", "datetime-local", localInput(item.endAt)),
    );
    const payload = item.payload;
    if (item.kind === "task") {
      const label = node("label", "Ưu tiên"),
        select = node("select");
      select.name = "priority";
      for (const p of ["low", "medium", "high"])
        select.append(new Option(labels[p], p));
      select.value = payload.priority;
      label.append(select);
      form.append(
        label,
        control(
          "Ước lượng phút",
          "estimateMinutes",
          "number",
          payload.estimateMinutes,
          1,
          840,
        ),
      );
    } else if (item.kind === "workout") {
      for (const e of payload.exercises) {
        const row = node("div", null, "item"),
          label = node("label", "Bài tập"),
          select = node("select");
        row.dataset.exerciseEditor = "";
        select.name = "exerciseId";
        select.setAttribute("aria-label", "Bài tập");
        for (const x of state.exercises)
          select.append(new Option(x.name, x.id));
        select.value = e.exerciseId;
        label.append(select);
        row.append(
          label,
          control("Hiệp", "sets", "number", e.sets, 1, 50),
          control("Số lần", "reps", "number", e.reps, 1, 10000),
          control("Tạ (kg)", "weightKg", "number", e.weightKg ?? 0, 0, 10000),
        );
        form.append(row);
      }
    } else {
      const label = node("label", "Loại bữa"),
        select = node("select");
      select.name = "mealType";
      for (const p of ["breakfast", "lunch", "dinner", "snack"])
        select.append(new Option(labels[p], p));
      select.value = payload.mealType;
      label.append(select);
      form.append(label);
      for (const i of payload.items) {
        const row = node("div", null, "item"),
          label = node("label", "Thực phẩm"),
          select = node("select");
        row.dataset.foodEditor = "";
        select.name = "foodId";
        select.setAttribute("aria-label", "Thực phẩm");
        for (const f of state.foods)
          select.append(new Option(displayFoodName(f.name), f.id));
        select.value = i.foodId;
        label.append(select);
        row.append(
          label,
          control("Số phần", "servings", "number", i.servings, 0.1, 50),
        );
        form.append(row);
      }
    }
    if (payload.routineId || payload.templateId) {
      const label = node(
          "label",
          "Giữ liên kết mẫu (bỏ chọn khi thay nội dung) ",
        ),
        check = node("input");
      check.type = "checkbox";
      check.checked = true;
      check.name = "keepTemplate";
      label.append(check);
      form.append(label);
    }
    const save = node("button", "Lưu mục đề xuất", "primary");
    save.type = "submit";
    form.append(
      save,
      button("Hủy chỉnh mục", () => {
        if (!discardForm(form.id)) return;
        clearDirty(form);
        guardedForms.delete(form.id);
        form.remove();
      }),
    );
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      run("weekplan-message", form, async () => {
        let updated;
        const start = iso(form, "startAt"),
          end = iso(form, "endAt");
        if (item.kind === "task")
          updated = {
            ...payload,
            priority: value(form, "priority"),
            estimateMinutes: Number(value(form, "estimateMinutes")),
          };
        else if (item.kind === "workout")
          updated = {
            estimatedDurationMinutes: (new Date(end) - new Date(start)) / 60000,
            exercises: [...form.querySelectorAll("[data-exercise-editor]")].map(
              (row) => ({
                exerciseId: row.querySelector("[name=exerciseId]").value,
                sets: Number(row.querySelector("[name=sets]").value),
                reps: Number(row.querySelector("[name=reps]").value),
                weightKg: Number(row.querySelector("[name=weightKg]").value),
              }),
            ),
            ...(payload.routineId && field(form, "keepTemplate").checked
              ? { routineId: payload.routineId }
              : {}),
          };
        else
          updated = {
            mealType: value(form, "mealType"),
            items: [...form.querySelectorAll("[data-food-editor]")].map(
              (row) => ({
                foodId: row.querySelector("[name=foodId]").value,
                servings: Number(row.querySelector("[name=servings]").value),
              }),
            ),
            ...(payload.templateId && field(form, "keepTemplate").checked
              ? { templateId: payload.templateId }
              : {}),
          };
        await api(`/week-plans/${plan.id}/items/${item.id}`, {
          method: "PATCH",
          etag: state.planEtag,
          body: {
            kind: item.kind,
            title: value(form, "title"),
            dayDate: value(form, "dayDate"),
            startAt: start,
            endAt: end,
            payload: updated,
            summary: item.summary,
          },
        });
        clearDirty(form);
        await readPlan(plan.id);
        message(
          "weekplan-message",
          "Đã sửa bản nháp. Kiểm tra các ngày rồi xác nhận để đưa vào lịch.",
        );
      });
    });
    block.append(form);
    field(form, "title").focus();
  }
  const rescueState = { proposal: null, etag: null, pending: null };
  guardedForms.add("rescue-form");
  function resetRescue() {
    rescueState.proposal = rescueState.etag = rescueState.pending = null;
    for (const id of [
      "rescue-activities",
      "rescue-availability",
      "rescue-preview",
    ])
      $(id).replaceChildren();
    fillOptions("rescue-templates", []);
    message("rescue-message");
  }
  function availabilityRow(start = "", end = "") {
    const row = node("div", null, "item");
    row.dataset.availabilityWindow = "";
    row.append(
      control("Từ", "startAt", "datetime-local", start),
      control("Đến", "endAt", "datetime-local", end),
      button(
        "Bỏ khoảng",
        () => {
          row.remove();
          markDirty($("rescue-form"));
        },
        "text-button",
      ),
    );
    $("rescue-availability").append(row);
  }
  $("rescue-add-window").addEventListener("click", () => {
    availabilityRow();
    markDirty($("rescue-form"));
  });
  async function loadRescueChoices() {
    const zone =
      state.userTimezone || Intl.DateTimeFormat().resolvedOptions().timeZone;
    const parts = Object.fromEntries(
      new Intl.DateTimeFormat("en", {
        timeZone: zone,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
      })
        .formatToParts(new Date())
        .map((p) => [p.type, p.value]),
    );
    const today = `${parts.year}-${parts.month}-${parts.day}`,
      end = new Date(`${today}T12:00:00Z`);
    end.setUTCDate(end.getUTCDate() + 2);
    const timeline = await api(
      `/timeline${query({ fromDate: today, toDate: end.toISOString().slice(0, 10), timezone: zone })}`,
    );
    const selected = new Set(
      [...$("rescue-activities").querySelectorAll("input:checked")].map(
        (i) => i.value,
      ),
    );
    $("rescue-activities").replaceChildren(
      ...timeline.data.blocks
        .filter(
          (b) =>
            b.flexibility === "requires-confirmation" &&
            new Date(b.startAt) > new Date(),
        )
        .map((b) => {
          const label = node("label", null, "plan-selection"),
            check = node("input");
          check.type = "checkbox";
          check.value = b.blockId;
          check.checked = selected.has(b.blockId);
          label.append(
            check,
            node("span", `${b.title} · ${when(b.startAt)} → ${when(b.endAt)}`),
          );
          return label;
        }),
    );
    if (!$("rescue-activities").childElementCount)
      empty(
        "rescue-activities",
        "Chưa có hoạt động dự kiến còn ở tương lai trong hôm nay/ngày mai. Lên lịch từ routine hoặc bữa mẫu để bắt đầu.",
      );
    const templates = await api("/meal-templates?page=1&size=100");
    fillOptions("rescue-templates", templates.data.items);
    $("rescue-zone").textContent =
      `Chỉ xét phần còn lại của hôm nay/ngày mai theo ${zone}. Các cam kết cố định và kết quả thực tế được giữ.`;
  }
  function stateDescription(kind, scheduled) {
    if (scheduled.status === "skipped")
      return "Bỏ buổi dự kiến · Không tạo kết quả tập";
    let details = `${when(scheduled.startAt)} → ${when(scheduled.endAt)} · ${scheduled.estimatedDurationMinutes} phút`;
    if (kind === "workout")
      details += ` · ${scheduled.workoutContent.exercises.reduce((n, e) => n + e.sets, 0)} hiệp dự kiến`;
    else
      details += ` · ${scheduled.mealContent.items.map((i) => `${displayFoodName(state.foods?.find?.((f) => f.id === i.foodId)?.name || "Món trong mẫu")} × ${num(i.servings)}`).join(", ")} · ${scheduled.estimatedCostVnd == null ? "Chưa rõ chi phí" : num(scheduled.estimatedCostVnd) + " VND (ước tính)"}`;
    if (kind === "meal" && scheduled.totalCaloriesKcal != null)
      details += ` · ${num(scheduled.totalCaloriesKcal)} kcal · Đạm ${num(scheduled.totalProteinG)} g, carb ${num(scheduled.totalCarbsG)} g, béo ${num(scheduled.totalFatG)} g`;
    return details;
  }
  function renderRescue(proposal) {
    const target = $("rescue-preview");
    target.replaceChildren();
    target.append(
      node(
        "p",
        `Phương án ${labels[proposal.status] || proposal.status} · Xác nhận trước ${when(proposal.expiresAt)}`,
      ),
    );
    if (proposal.status !== "draft") {
      target.append(
        node(
          "p",
          proposal.status === "applied"
            ? "Đã cập nhật các hoạt động dự kiến. Nhật ký thực tế được giữ."
            : "Đã từ chối, lịch được giữ.",
        ),
      );
      return;
    }
    for (const option of proposal.options) {
      const card = node("article", null, "item");
      card.dataset.rescueOption = option.id;
      card.append(
        node("h3", option.title),
        node(
          "p",
          `${option.changedBlocks} mục đổi · Tổng độ dịch giờ ${num(option.shiftMinutes)} phút · ${option.goalPenalty ? "Có thay đổi nội dung mục tiêu, xem bên dưới" : "Giữ nội dung mục tiêu"}`,
        ),
      );
      for (const change of option.actions) {
        const section = node("section", null, "below-sm");
        section.append(node("strong", change.before.title));
        const table = node("table", null, "comparison-table");
        for (const [label, data] of [
          ["Hiện tại", change.before],
          ["Sau khi xác nhận", change.after],
        ]) {
          const row = node("tr"),
            th = node("th", label),
            td = node("td", stateDescription(change.kind, data));
          row.append(th, td);
          table.append(row);
        }
        section.append(table);
        if (change.variant === "short")
          section.append(
            node(
              "p",
              "Bản ngắn giữ các bài quan trọng và số hiệp tối thiểu bạn đã chọn.",
            ),
          );
        if (change.templateId)
          section.append(
            node(
              "p",
              `Đổi bữa sang “${change.after.title}”. Đây là khẩu phần dự kiến.`,
            ),
          );
        card.append(section);
      }
      for (const warning of option.warnings)
        card.append(node("p", warning, "small muted"));
      card.append(
        button(
          "Áp dụng phương án này",
          (click) =>
            run("rescue-message", click.currentTarget, async () => {
              if (
                !confirm(
                  `Áp dụng ${option.changedBlocks} thay đổi vào lịch dự kiến? Nhật ký thực tế vẫn được giữ.`,
                )
              )
                return;
              const signature = JSON.stringify({
                id: proposal.id,
                etag: rescueState.etag,
                optionId: option.id,
              });
              if (rescueState.pending?.signature !== signature)
                rescueState.pending = {
                  signature,
                  key: crypto.randomUUID(),
                  etag: rescueState.etag,
                  body: { optionId: option.id },
                };
              const pending = rescueState.pending;
              await api(`/rescue-proposals/${proposal.id}:apply`, {
                method: "POST",
                body: pending.body,
                etag: pending.etag,
                idempotencyKey: pending.key,
              });
              const latest = await api(`/rescue-proposals/${proposal.id}`);
              rescueState.proposal = latest.data;
              rescueState.etag = latest.etag;
              rescueState.pending = null;
              renderRescue(latest.data);
              await loadPlanner();
              message(
                "rescue-message",
                "Đã cập nhật lịch dự kiến theo phương án bạn chọn.",
              );
            }),
          "primary",
        ),
      );
      target.append(card);
    }
    target.append(
      button(
        "Từ chối phương án",
        (click) =>
          run("rescue-message", click.currentTarget, async () => {
            if (!confirm("Từ chối phương án này và giữ lịch hiện tại?")) return;
            const result = await api(
              `/rescue-proposals/${proposal.id}:reject`,
              { method: "POST", etag: rescueState.etag },
            );
            rescueState.proposal = result.data;
            rescueState.etag = result.etag;
            rescueState.pending = null;
            renderRescue(result.data);
            message("rescue-message", "Đã từ chối, lịch không thay đổi.");
          }),
        "secondary",
      ),
    );
    target.append(
      button("Tải lại phương án", (click) =>
        run("rescue-message", click.currentTarget, async () => {
          const result = await api(`/rescue-proposals/${proposal.id}`);
          if (rescueState.etag !== result.etag) rescueState.pending = null;
          rescueState.proposal = result.data;
          rescueState.etag = result.etag;
          renderRescue(result.data);
        }),
      ),
    );
  }
  formAction("rescue-form", "rescue-message", async (form) => {
    const ids = [
      ...$("rescue-activities").querySelectorAll("input:checked"),
    ].map((i) => i.value);
    if (!ids.length || ids.length > 3)
      throw new Error("Chọn từ 1 đến 3 hoạt động dự kiến.");
    const availability = [
      ...$("rescue-availability").querySelectorAll(
        "[data-availability-window]",
      ),
    ].map((row) => ({
      startAt: new Date(
        row.querySelector("[name=startAt]").value,
      ).toISOString(),
      endAt: new Date(row.querySelector("[name=endAt]").value).toISOString(),
    }));
    const body = {
      activityIds: ids,
      availability,
      mode: value(form, "mode"),
      maxMealCostVnd: value(form, "maxMealCostVnd")
        ? Number(value(form, "maxMealCostVnd"))
        : null,
    };
    for (const name of [
      "allowMoveWorkout",
      "allowMoveMeal",
      "allowNextDay",
      "allowShortWorkout",
      "allowSkipWorkout",
      "allowReplaceMeal",
    ])
      body[name] = field(form, name).checked;
    body.mealTemplateIds = body.allowReplaceMeal
      ? [...$("rescue-templates").selectedOptions].map((o) => o.value)
      : [];
    const result = await api("/rescue-proposals", { method: "POST", body });
    rescueState.pending = null;
    rescueState.proposal = result.data.proposal;
    rescueState.etag = result.etag;
    $("rescue-preview").replaceChildren();
    if (!result.data.proposal) {
      const missing = {
        availability: "Nhập ít nhất một khoảng giờ rảnh.",
        workoutEnd: "Hoàn tất hoặc bổ sung giờ kết thúc cho buổi đang tập.",
        unscheduledDeadline:
          "Xếp lịch công việc có hạn chót còn mở, hoặc cập nhật trạng thái/hạn chót của việc đó.",
        mealCost:
          "Bữa đang chọn chưa có giá ước tính phù hợp. Chọn bữa thay thế có giá, hoặc sửa giới hạn chi phí của bạn.",
      };
      message(
        "rescue-message",
        [
          result.data.reason,
          ...result.data.missingContext.map((key) => missing[key] || key),
        ].join(" "),
      );
      return;
    }
    await loadTogether([loadFoodOptions, loadExerciseOptions]);
    renderRescue(result.data.proposal);
    message("rescue-message", result.data.reason);
  });
  async function loadTogether(loaders) {
    const results = await Promise.allSettled(loaders.map((load) => load()));
    const failures = results.filter((result) => result.status === "rejected");
    if (failures.length) {
      // Keep successful sections visible while identifying every failed section.
      const messages = [
        ...new Set(failures.map((result) => result.reason.message)),
      ];
      const error = new Error(messages.join("\n"));
      error.cancelled = failures.every((result) => result.reason.cancelled);
      throw error;
    }
  }
  for (const button of document.querySelectorAll("[data-quick-page]"))
    button.addEventListener("click", () =>
      run("global-message", button, async () => {
        await openPage(button.dataset.quickPage);
        const form = $(button.dataset.quickFocus);
        revealControl(form);
        form.scrollIntoView({
          block: "center",
          behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
            ? "instant"
            : "smooth",
        });
        form
          .querySelector("input:not([type=hidden]),select,textarea")
          ?.focus({ preventScroll: true });
      }),
    );
  function bindPickerSearch(id, loader, scope) {
    let timer;
    $(id).addEventListener("input", () => {
      clearTimeout(timer);
      // Invalidate already-running searches immediately, before the debounce.
      catalogRequests[id === "set-exercise-search" ? "exercise" : "food"]++;
      timer = setTimeout(() => {
        if (state.token) run(scope, null, loader);
      }, 250);
    });
  }
  bindPickerSearch(
    "set-exercise-search",
    loadExerciseOptions,
    "fitness-message",
  );
  bindPickerSearch("meal-food-search", loadFoodOptions, "nutrition-message");
  function showDataInfo() {
    const target = $("data-info-content");
    target.replaceChildren(
      node(
        "p",
        "Dinh dưỡng được tính theo khẩu phần đã ghi. Thông tin dị ứng chưa đầy đủ sẽ được ghi rõ khi bạn chọn món.",
        "small muted",
      ),
    );
    for (const [title, items] of [
      ["Thực phẩm", state.foods],
      ["Bài tập", state.exercises],
    ]) {
      const section = node("details", null, "form-options");
      section.append(node("summary", `${title} (${items.length})`));
      const list = node("div", null, "item-list below-sm");
      for (const item of items) {
        const card = node("div", null, "item");
        card.append(
          node("strong", displayFoodName(item.name)),
          node("p", item.source || "Người dùng tự nhập"),
        );
        list.append(card);
      }
      if (!items.length)
        list.append(
          node("p", "Mở khu vực tương ứng để xem dữ liệu.", "small muted"),
        );
      section.append(list);
      target.append(section);
    }
    const license = node("a", "Giới thiệu dữ liệu và giấy phép ↗");
    license.href =
      "https://github.com/manhdung1126/UP/blob/main/docs/DATA-SOURCES.md";
    license.target = "_blank";
    license.rel = "noopener";
    target.append(license);
    $("data-info").showModal();
  }
  for (const id of ["open-data-info", "footer-data-info"])
    $(id).addEventListener("click", showDataInfo);
  $("close-data-info").addEventListener("click", () => $("data-info").close());
  configureAuth("login");
  setDefaults();
  restoreSession();
})();
