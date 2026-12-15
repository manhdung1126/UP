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
    nutritionTarget: null,
    lastSummary: null,
    exercises: [],
    foods: [],
    mealItems: [],
    mealFormDefaults: null,
    plannedMeal: null,
    plan: null,
    planEtag: null,
    planDayFilter: "all",
    planSelection: new Set(),
    planTimeline: null,
    planOrigin: null,
    planReadRequest: 0,
    planSelectedItem: null,
    planView: "grid",
    quickMealType: "breakfast",
    routinesCache: [],
    templatesCache: [],
    recentFoodIds: [],
    openMealSlots: { breakfast: true, lunch: true, dinner: true, snack: false },
    todayWorkout: null,
    activeWorkout: null,
    todaySummaryRequest: 0,
    mealsRequest: 0,
    daySummaryRequest: 0,
    pendingPlanAccept: null,
    timelineRequest: 0,
    shiftRequest: 0,
  };
  let restTimerInterval = null;
  let restTimerRemaining = 0;
  let restTimerTotal = 0;
  let timelineClockInterval = null;
  function stopTimelineClock() {
    if (timelineClockInterval) {
      clearInterval(timelineClockInterval);
      timelineClockInterval = null;
    }
  }
  const dirtyForms = new Set();
  let aiConnection = null;
  let aiProvider = null;
  let aiSelectedSource = null;
  let aiRequest = 0;
  let aiConnectAttempt = 0;
  function activeAIProvider() {
    if ($("ai-source").value !== "chatgpt") return "automatic";
    const active = aiConnection?.profiles.find(
      (p) => p.id === aiConnection.activeProfileId,
    );
    const hasChatGPT = Boolean(active?.canGenerate);
    if (hasChatGPT) return "chatgpt";
    return null;
  }
  function canGenerateAI() {
    return (
      activeAIProvider() === "automatic" ||
      (activeAIProvider() !== null && Boolean($("ai-model").value))
    );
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
  function nutritionDate(date = new Date()) {
    if (!state.userTimezone) return localDate(date);
    return new Intl.DateTimeFormat("sv-SE", { timeZone: state.userTimezone,
      year: "numeric", month: "2-digit", day: "2-digit",
    }).format(new Date(date));
  }
  function nutritionTime(day, mealType) {
    if (day === nutritionDate()) return new Date().toISOString();
    const hour = { breakfast: 8, lunch: 12, dinner: 19, snack: 15 }[mealType];
    return accountTime(day, String(hour).padStart(2, "0") + ":00");
  }
  function accountTime(day, clock) {
    const wallTime = Date.parse(day + "T" + clock + ":00Z");
    const format = new Intl.DateTimeFormat("en-US", {
      timeZone: state.userTimezone || undefined, timeZoneName: "longOffset",
    });
    let instant = wallTime;
    // Resolve the account's UTC offset, including daylight saving.
    for (let i = 0; i < 2; i++) {
      const zone = format.formatToParts(instant).find(({ type }) => type === "timeZoneName").value;
      const offset = zone.match(/([+-])(\d\d):(\d\d)/);
      const minutes = offset ? (Number(offset[2]) * 60 + Number(offset[3])) * (offset[1] === "-" ? -1 : 1) : 0;
      instant = wallTime - minutes * 60000;
    }
    return new Date(instant).toISOString();
  }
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
  function activateSubTab(panelId) {
    const panel = document.querySelector(`[data-subpanel="${panelId}"]`);
    if (!panel) return;
    const group = panel.dataset.tabGroup;
    document
      .querySelectorAll(`[data-subpanel][data-tab-group="${group}"]`)
      .forEach((el) => {
        el.hidden = el.dataset.subpanel !== panelId;
      });
    document
      .querySelectorAll(`[data-tab-group="${group}"] [data-subtab]`)
      .forEach((btn) => {
        btn.setAttribute(
          "aria-selected",
          String(btn.dataset.subtab === panelId),
        );
      });
  }
  function setWeekPlanMode(mode) {
    const isAi = mode === "ai";
    $("wp-mode-ai").setAttribute("aria-pressed", String(isAi));
    $("wp-mode-template").setAttribute("aria-pressed", String(!isAi));
    $("weekplan-ai-panel").hidden = !isAi;
    $("plan-manual-fields").hidden = isAi;
  }
  function openSheet(id) {
    const dlg = $(id);
    if (dlg && !dlg.open) dlg.showModal();
  }
  function closeSheet(id) {
    const dlg = $(id);
    if (dlg && dlg.open) dlg.close();
  }
  function setAvatarMenu(open) {
    const menu = $("avatar-dropdown");
    const trigger = $("avatar-trigger");
    if (!menu || !trigger) return;
    menu.hidden = !open;
    trigger.setAttribute("aria-expanded", String(open));
  }
  function revealControl(control) {
    const subpanel = control?.closest?.("[data-subpanel]");
    if (subpanel) activateSubTab(subpanel.dataset.subpanel);
    if (control?.closest?.("#plan-manual-fields")) setWeekPlanMode("template");
    if (control?.closest?.("#weekplan-ai-panel")) setWeekPlanMode("ai");
    if (control?.closest?.("#task-options-box")) {
      $("task-options-box").hidden = false;
      $("toggle-task-options")?.setAttribute("aria-expanded", "true");
    }
    const dlg = control?.closest?.("dialog");
    if (dlg && !dlg.open) dlg.showModal();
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
  const isRun = (payload) => payload?.exercises?.length === 1 &&
    payload.exercises[0].exerciseId === "87949f8f-2fdb-4f9e-85b7-2b919d3494a1";
  function humanContent(kind, payload) {
    const content = node("div", null, "human-content");
    if (kind === "workout" && isRun(payload)) {
      content.append(node("p", payload.estimatedDurationMinutes
        ? "Chạy bộ · " + num(payload.estimatedDurationMinutes) + " phút"
        : "Chạy bộ theo thời lượng"));
      return content;
    }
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
        const foods = payload.items.map((item) =>
          state.foods.find((food) => food.id === item.foodId),
        );
        const energy = foods.every(Boolean)
          ? foods.reduce((total, food, index) => total + food.caloriesKcal * payload.items[index].servings, 0)
          : null;
        content.append(node("p", (labels[payload.mealType] || "Bữa ăn")
          + (energy == null ? "" : " · khoảng " + num(Math.round(energy)) + " kcal")));
        for (const [index, item] of payload.items.entries()) {
          const food = foods[index];
          list.append(
            node(
              "li",
              food
                ? `${displayFoodName(food.name)} · ${num(item.servings * food.servingSize)} ${food.servingUnit}${sampleFood(food) ? " · mẫu tham khảo" : ""}`
                : `Thực phẩm đã chọn · ${num(item.servings)} phần`,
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
      "routine-list": ["Tạo buổi tập mẫu", "routine-form"],
      "template-list": ["Tạo bữa ăn mẫu", "template-form"],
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
      error.retryAfter = Number(response.headers.get("Retry-After"));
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
    const submitBtn =
      control?.tagName === "FORM"
        ? control.querySelector("button[type=submit]")
        : control?.tagName === "BUTTON"
          ? control
          : null;
    controls.forEach((el) => {
      el.disabled = true;
    });
    if (submitBtn) submitBtn.setAttribute("aria-busy", "true");
    try {
      await work();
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
      if (submitBtn) submitBtn.removeAttribute("aria-busy");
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
    closeSheet("schedule-sheet");
    clearScheduleImage();
    setBusySlots([]);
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
    state.shiftRequest++;
    $("shift-week").replaceChildren();
    $("shift-range").textContent = "";
    state.todaySummaryRequest++;
    state.mealsRequest++;
    state.daySummaryRequest++;
    state.session = null;
    state.sessionEtag = null;
    state.taskEdit = null;
    state.eventEdit = null;
    state.setEdit = null;
    state.mealEdit = null;
    state.profileEtag = null;
    state.nutritionTarget = null;
    state.lastSummary = null;
    state.plan = null;
    state.planSelection.clear();
    state.planTimeline = state.planOrigin = null;
    state.planReadRequest++;
    setWeekPlanStep("input");
    state.planEtag = null;
    state.planDayFilter = "all";
    state.lastAcceptedDay = null;
    state.pendingPlanAccept = null;
    state.mealItems = [];
    stopRestTimer();
    $("rest-timer-bar").hidden = true;
    $("set-exercise-suggestions").replaceChildren();
    $("set-exercise-suggestions").hidden = true;
    $("meal-food-suggestions").replaceChildren();
    $("meal-food-suggestions").hidden = true;
    $("meal-draft-summary").hidden = true;
    $("ai-oauth-bar").hidden = false;
    $("ai-live-dot")?.classList.remove("is-live");
    for (const sid of [
      "event-sheet",
      "session-create-sheet",
      "workout-sheet",
      "meal-sheet",
    ])
      closeSheet(sid);
    setAvatarMenu(false);
    stopTimelineClock();
    state.routinesCache = [];
    state.templatesCache = [];
    state.recentFoodIds = [];
    state.todayWorkout = null;
    state.activeWorkout = null;
    $("start-workout-cta").textContent = "+ Bắt đầu buổi tập";
    $("active-workout-title").textContent = "";
    setWeekPlanMode("ai");
    for (const tab of [
      "planner-today",
      "fitness-sessions",
      "nutrition-today",
      "weekplan-create",
    ])
      activateSubTab(tab);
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
    $("topbar-title").hidden = true;
    $("open-guide").hidden = false;
    $("user-name").textContent = "";
    $("user-avatar-initial").textContent = "U";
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
      "timeline-focus",
      "session-history",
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
    activateSubTab(matchMedia("(max-width: 760px)").matches ? "planner-shifts" : "planner-today");
    $("timeline-date").value = localDate();
    $("summary-date").value = nutritionDate();
    field($("session-form"), "startedAt").value = localInput();
    setMealFormDefaults();
    const monday = new Date();
    monday.setDate(monday.getDate() + ((8 - monday.getDay()) % 7 || 7));
    field($("plan-form"), "weekStart").value = localDate(monday);
  }
  const pageTitles = {
    planner: "Hôm nay",
    fitness: "Tập luyện",
    nutrition: "Dinh dưỡng",
    weekplan: "Kế hoạch tuần",
  };
  async function openPage(page) {
    window.dispatchEvent(new Event("up:page-changed"));
    if (state.page !== page && matchMedia("(max-width: 760px)").matches)
      window.scrollTo({ top: 0, behavior: "instant" });
    setAvatarMenu(false);
    state.page = page;
    $("topbar-title").textContent = pageTitles[page] || "UP";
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
  $("show-register").addEventListener("click", () => {
    configureAuth("register");
    updatePasswordHint();
  });
  function updatePasswordHint() {
    if (authMode !== "register") return;
    const len = field($("auth-form"), "password").value.length;
    $("password-help").textContent =
      len >= 12
        ? `Mật khẩu đạt độ dài tối thiểu (${len}/12 ký tự).`
        : `Mật khẩu từ 12 đến 72 ký tự (hiện tại: ${len}/12).`;
  }
  field($("auth-form"), "password").addEventListener(
    "input",
    updatePasswordHint,
  );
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
    $("user-avatar-initial").textContent =
      (me.data.displayName || "U").trim().charAt(0).toUpperCase() || "U";
    $("auth-view").hidden = true;
    $("app-view").hidden = false;
    $("account").hidden = false;
    $("topbar-title").hidden = false;
    $("open-guide").hidden = true;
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
    $("topbar-title").hidden = true;
    $("open-guide").hidden = false;
    setAvatarMenu(false);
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
  async function restoreSession() {
    $("auth-submit").disabled = true;
    try {
      await renewSession();
      const { data: me } = await api("/users/me");
      state.userId = me.id;
      state.userTimezone = me.timezone;
      setNutritionDay(nutritionDate());
      state.reauth = false;
      $("user-name").textContent = me.displayName;
      $("user-avatar-initial").textContent =
        (me.displayName || "U").trim().charAt(0).toUpperCase() || "U";
      $("auth-view").hidden = true;
      $("app-view").hidden = false;
      $("account").hidden = false;
      $("topbar-title").hidden = false;
      $("open-guide").hidden = true;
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
        "Chưa có việc nào. Gõ tên việc vào ô phía trên và nhấn Enter.",
      );
    $("task-list").replaceChildren(
      ...items.map((task) => {
        const card = node("article", null, "item");
        card.dataset.taskId = task.id;
        const isDone = task.status === "done";
        const row = node("div", null, "task-card-row");
        const checkBtn = button(
          isDone ? "✓" : "",
          (event) =>
            run("planner-message", event.currentTarget, async () => {
              await api(`/tasks/${task.id}`, {
                method: "PATCH",
                etag: `"${task.version}"`,
                body: { status: isDone ? "todo" : "done" },
              });
              if (state.taskEdit?.id === task.id) cancelTaskEdit();
              await loadTasks();
              await loadTaskOptions();
              message(
                "planner-message",
                isDone ? "Đã mở lại công việc." : "Đã hoàn thành công việc.",
              );
            }),
          `task-check-btn${isDone ? " is-done" : ""}`,
        );
        checkBtn.setAttribute(
          "aria-label",
          isDone ? `Mở lại ${task.title}` : `Hoàn thành ${task.title}`,
        );
        const body = node(
          "div",
          null,
          `task-card-body${isDone ? " is-done" : ""}`,
        );
        const head = node("div", null, "item-head");
        head.append(
          node("h3", task.title, "task-title-text"),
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
        body.append(head, metaRow);
        if (task.dueAt) body.append(node("p", `Hạn: ${when(task.dueAt)}`));
        if (task.description) body.append(node("p", task.description));
        const actions = node("div", null, "actions");
        actions.append(
          button("Xếp vào lịch", (event) =>
            run("planner-message", event.currentTarget, async () => {
              if (!discardForm("event-form")) return;
              cancelEventEdit();
              await loadTaskOptions();
              const form = $("event-form"),
                selectedDay = $("timeline-date").value,
                start = new Date();
              if (selectedDay && selectedDay !== localDate(start)) {
                const [y, m, d] = selectedDay.split("-").map(Number);
                start.setFullYear(y, m - 1, d);
                start.setHours(9, 0, 0, 0);
              }
              const end = new Date(
                start.getTime() + (task.estimateMinutes || 30) * 60000,
              );
              field(form, "title").value = task.title;
              field(form, "taskId").value = task.id;
              field(form, "startAt").value = localInput(start);
              field(form, "endAt").value = localInput(end);
              markDirty(form);
              openSheet("event-sheet");
              field(form, "startAt").focus();
            }),
          ),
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
        body.append(actions);
        row.append(checkBtn, body);
        card.append(row);
        return card;
      }),
    );
  }
  function fillTaskForm(task) {
    const form = $("task-form");
    $("task-options-box").hidden = false;
    $("toggle-task-options")?.setAttribute("aria-expanded", "true");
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
    $("task-submit").textContent = "Lưu";
    $("cancel-task-edit").hidden = true;
    $("task-options-box").hidden = true;
    $("toggle-task-options")?.setAttribute("aria-expanded", "false");
  }
  $("toggle-task-options").addEventListener("click", () => {
    const box = $("task-options-box");
    box.hidden = !box.hidden;
    $("toggle-task-options").setAttribute("aria-expanded", String(!box.hidden));
  });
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
    $("event-form-title").textContent = "Thêm sự kiện mới";
    $("event-submit").textContent = "Lưu sự kiện";
    $("cancel-event-edit").hidden = true;
    $("event-options").open = false;
    closeSheet("event-sheet");
  }
  function openNewEventSheet(startHour, date, shift) {
    cancelEventEdit();
    const form = $("event-form");
    const selectedDay = date || $("timeline-date").value || localDate();
    const hour =
      typeof startHour === "number" && startHour >= 0 && startHour <= 23
        ? startHour
        : 9;
    const start = new Date(`${selectedDay}T00:00:00`);
    start.setMinutes(shift ? shift.from : hour * 60);
    const end = new Date(`${selectedDay}T00:00:00`);
    if (shift) end.setMinutes(shift.to - shift.from > 180 ? shift.from + 60 : shift.to);
    else if (hour < 23) end.setHours(hour + 1, 0, 0, 0);
    else end.setHours(23, 59, 0, 0);
    field(form, "startAt").value = localInput(start);
    field(form, "endAt").value = localInput(end);
    openSheet("event-sheet");
    field(form, "title").focus();
  }
  $("toggle-event-form").addEventListener("click", () => openNewEventSheet());
  $("open-event-sheet-inline").addEventListener("click", () =>
    openNewEventSheet(),
  );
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
    openSheet("event-sheet");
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
  const shortDay = (day) => day.slice(8) + "/" + day.slice(5, 7);
  function shiftBoard({ days, events, zone, conflicts, onOpen, onDay, onAdd }) {
    const { shiftRows, parts, clock } = window.UPWeekTimeline;
    const today = parts(new Date(), zone).date;
    const board = node("div", null, "shift-board");
    board.setAttribute("role", "region");
    board.setAttribute("aria-label", "Lịch theo ca, cuộn ngang để xem các ngày");
    board.tabIndex = 0;
    const table = node("table");
    const header = table.createTHead().insertRow();
    const corner = node("th", "Ca");
    corner.scope = "col";
    header.append(corner);
    days.forEach((day, i) => {
      const cell = node("th");
      cell.scope = "col";
      cell.dataset.shiftDate = day;
      if (day === today) cell.setAttribute("aria-current", "date");
      const label = day === today ? "Hôm nay" : i === 6 ? "CN" : "Thứ " + (i + 2);
      const dayTitle = button("", () => onDay(day), "shift-day");
      dayTitle.append(node("span", label), node("strong", shortDay(day)));
      cell.append(dayTitle);
      header.append(cell);
    });
    const body = table.createTBody();
    const clashes = new Set((conflicts || []).flatMap((group) => group.blockIds));
    for (const shift of shiftRows(days, events, zone)) {
      const row = body.insertRow();
      const label = node("th");
      label.scope = "row";
      label.append(node("strong", shift.label), node("span", clock(shift.from)), node("span", clock(shift.to)));
      row.append(label);
      shift.cells.forEach((entries, i) => {
        const cell = row.insertCell();
        const day = days[i];
        if (today === day) cell.className = "shift-today";
        if (!entries.length && onAdd) {
          const add = button("+", () => onAdd(day, shift), "shift-empty");
          add.setAttribute("aria-label", "Thêm sự kiện " + shortDay(day) + " " + shift.label + " lúc " + clock(shift.from));
          cell.append(add);
        }
        for (const event of entries) {
          const proposed = event.item && !event.item.accepted;
          const clash = clashes.has(event.blockId) || event.columns > 1;
          const time = clock(event.from) + "–" + clock(event.to) + (event.endEstimated ? " ~" : "");
          const card = button("", (click) => onOpen(event, click.currentTarget, day), "shift-card");
          card.dataset.kind = event.kind;
          if (proposed) {
            card.dataset.proposal = event.item.id;
            card.classList.add("is-proposal");
          }
          if (clash) card.classList.add("is-clash");
          if (event.from < shift.from) {
            card.classList.add("is-continuation");
            card.append(node("span", "↳ Đến " + clock(event.to)));
            card.title = event.title;
          } else {
            card.append(node("strong", event.title), node("span", time));
          }
          if (clash) card.append(node("small", "Trùng giờ"));
          card.setAttribute("aria-label", [shortDay(day), event.title, time,
            proposed ? "đề xuất" : "đã có", clash ? "trùng giờ" : ""].filter(Boolean).join(", "));
          cell.append(card);
        }
      });
    }
    board.append(table);
    return board;
  }
  function focusShift(board, day, proposalId) {
    const cell = board.querySelector('[data-shift-date="' + day + '"]');
    if (!cell || !board.clientWidth) return;
    const head = board.querySelector("th");
    board.scrollLeft += cell.getBoundingClientRect().left - head.getBoundingClientRect().right;
    const proposal = proposalId && board.querySelector('[data-proposal="' + proposalId + '"]');
    if (proposal) {
      const bottom = proposal.getBoundingClientRect().bottom - board.getBoundingClientRect().top - board.clientHeight;
      if (bottom > 0) board.scrollTop += bottom + 14;
    }
  }
  function refreshShiftWeek() {
    const request = ++state.shiftRequest;
    const math = window.UPWeekTimeline;
    const date = $("timeline-date").value || localDate();
    const days = math.weekDays(math.mondayOf(date));
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    $("shift-range").textContent = shortDay(days[0]) + " – " + shortDay(days[6]);
    loading("shift-week");
    return run("planner-message", null, async () => {
      try {
        const { data } = await api("/timeline" + query({
          fromDate: days[0], toDate: nextDay(days[6]), timezone: zone,
        }));
        if (state.shiftRequest !== request) return;
        const board = shiftBoard({
          days, zone, events: data.blocks, conflicts: data.conflicts,
          onOpen: openTimelineBlock,
          onDay(day) {
            $("timeline-date").value = day;
            activateSubTab("planner-today");
            refreshSelectedDay();
          },
          onAdd(day, shift) {
            $("timeline-date").value = day;
            openNewEventSheet(null, day, shift);
          },
        });
        $("shift-week").replaceChildren(board);
        focusShift(board, date);
      } catch (error) {
        if (state.shiftRequest !== request || error.cancelled) return;
        $("shift-week").replaceChildren(button("Tải lại lịch", refreshShiftWeek));
        throw error;
      }
    });
  }
  function moveWeek(offset) {
    const date = new Date(($("timeline-date").value || localDate()) + "T12:00:00");
    date.setDate(date.getDate() + offset);
    $("timeline-date").value = offset ? window.UPWeekTimeline.mondayOf(localDate(date)) : localDate();
    refreshShiftWeek();
  }
  $("shift-prev").addEventListener("click", () => moveWeek(-7));
  $("shift-next").addEventListener("click", () => moveWeek(7));
  $("shift-today").addEventListener("click", () => moveWeek(0));
  $("shift-add").addEventListener("click", () => openNewEventSheet());

  function renderTodayWeekStrip() {
    const strip = $("today-week-strip");
    if (!strip) return;
    const selected = $("timeline-date").value || localDate();
    const todayStr = localDate();
    const anchor = new Date(`${selected}T12:00:00`);
    const dayOfWeek = anchor.getDay();
    const monday = new Date(anchor);
    monday.setDate(anchor.getDate() - ((dayOfWeek + 6) % 7));
    const names = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];
    const chips = [];
    for (let i = 0; i < 7; i++) {
      const d = new Date(monday);
      d.setDate(monday.getDate() + i);
      const isoDay = localDate(d);
      const btn = node(
        "button",
        null,
        `day-chip${isoDay === todayStr ? " is-today" : ""}`,
      );
      btn.type = "button";
      btn.dataset.weekDay = isoDay;
      btn.setAttribute("aria-pressed", String(isoDay === selected));
      btn.append(node("span", names[i]), node("strong", String(d.getDate())));
      btn.addEventListener("click", () => {
        $("timeline-date").value = isoDay;
        refreshSelectedDay();
      });
      chips.push(btn);
    }
    strip.replaceChildren(...chips);
  }
  const nextDay = (day) => {
    const date = new Date(`${day}T12:00:00`);
    date.setDate(date.getDate() + 1);
    return localDate(date);
  };
  const timelinePath = (date) =>
    `/timeline${query({ fromDate: date, toDate: nextDay(date), timezone: Intl.DateTimeFormat().resolvedOptions().timeZone })}`;

  function calorieBalance(actual, goal) {
    if (actual === goal) return "Đạt mục tiêu";
    return `${actual > goal ? "Vượt" : "Còn"} ${num(Math.abs(goal - actual))} kcal`;
  }

  function ongoingWorkout(blocks, now) {
    return blocks.find((block) =>
      block.kind === "workout" && block.endEstimated &&
      new Date(block.startAt) <= now && now < new Date(block.endAt),
    );
  }

  async function loadTodaySummaries(timeline) {
    const request = ++state.todaySummaryRequest;
    const generation = state.generation;
    const isCurrent = () =>
      request === state.todaySummaryRequest && generation === state.generation;
    const date = $("timeline-date").value;
    state.todayWorkout = null;
    $("today-kcal-value").textContent = "—";
    $("today-kcal-sub").textContent = date ? "Đang tải…" : "Chọn ngày";
    const circ = 2 * Math.PI * 19;
    $("today-kcal-ring").setAttribute("stroke-dashoffset", circ.toFixed(2));
    $("today-workout-title").textContent = date ? "Đang tải…" : "Chọn ngày";
    $("today-workout-sub").textContent = "";
    $("today-workout-start").disabled = true;
    if (!date) return;

    const summary = async () => {
      try {
        const { data } = await api(`/nutrition-summary?date=${date}`);
        if (!isCurrent()) return;
        const goal = data.targetCaloriesKcal;
        const actual = data.totalCaloriesKcal;
        $("today-kcal-value").textContent = goal
          ? `${num(actual)} / ${num(goal)}`
          : `${num(actual)} kcal`;
        $("today-kcal-sub").textContent = goal
          ? calorieBalance(actual, goal)
          : `${data.mealCount} bữa · Chưa có mục tiêu`;
        $("today-kcal-ring").setAttribute(
          "stroke-dashoffset",
          (circ * (1 - (goal ? Math.min(1, actual / goal) : 0))).toFixed(2),
        );
      } catch (error) {
        if (isCurrent() && !error.cancelled)
          $("today-kcal-sub").textContent = "Chưa tải được dinh dưỡng";
      }
    };
    const workouts = async () => {
      try {
        const from = new Date(`${date}T00:00:00`).toISOString();
        const to = new Date(`${nextDay(date)}T00:00:00`).toISOString();
        const blocks = await timeline;
        if (!isCurrent()) return;
        const now = new Date();
        const ongoing = date === localDate(now) && ongoingWorkout(blocks || [], now);
        const ranks = ["in_progress", "planned", "completed", "skipped"];
        let pick = ongoing
          ? { id: ongoing.resourceId, title: ongoing.title, status: "in_progress", startedAt: ongoing.startAt }
          : null;
        for (let page = 1; !ongoing; page++) {
          const { data } = await api(`/workout-sessions${query({ from, to, page, size: 20 })}`);
          if (!isCurrent()) return;
          for (const session of data.items) {
            if (session.status === "in_progress" && new Date(session.startedAt) > now) continue;
            if (!pick || ranks.indexOf(session.status) < ranks.indexOf(pick.status))
              pick = session;
          }
          if (pick?.status === "in_progress" || !data.items.length || page * data.size >= data.total) break;
        }
        state.todayWorkout = pick;
        $("today-workout-title").textContent = pick?.title || "Chưa có buổi tập";
        $("today-workout-sub").textContent = pick
          ? `${labels[pick.status]} · ${formatClockHm(new Date(pick.startedAt || pick.scheduledAt))}`
          : date === localDate() ? "Tạo buổi tập mới" : "Bắt đầu buổi mới hôm nay";
        $("today-workout-start").textContent =
          pick?.status === "in_progress" ? "Tiếp tục" :
            !pick || pick.status === "planned" ? "Bắt đầu" : "Xem chi tiết";
        $("today-workout-start").disabled = false;
      } catch (error) {
        if (isCurrent() && !error.cancelled)
          $("today-workout-title").textContent = "Chưa tải được buổi tập";
      }
    };
    await Promise.all([summary(), workouts()]);
  }
  async function loadSelectedDay() {
    const timeline = loadTimeline();
    await Promise.all([timeline, loadTodaySummaries(timeline)]);
  }
  function refreshSelectedDay() {
    run("planner-message", null, loadSelectedDay);
  }
  async function loadPlanner() {
    renderTodayWeekStrip();
    await loadTogether([
      loadTasks,
      loadEvents,
      loadTaskOptions,
      loadSelectedDay,
      loadRescueChoices,
    ]);
  }
  const DAYCAL_HOUR_PX = 56;
  function formatClockHm(dateObj) {
    return `${String(dateObj.getHours()).padStart(2, "0")}:${String(
      dateObj.getMinutes(),
    ).padStart(2, "0")}`;
  }
  function layoutDayCalBlocks(entries) {
    const sorted = [...entries].sort(
      (a, b) => a.startMin - b.startMin || b.endMin - a.endMin,
    );
    const clusters = [];
    let current = [];
    let clusterEnd = -1;
    for (const item of sorted) {
      const visualEnd = Math.max(item.endMin, item.startMin + 45);
      if (!current.length || item.startMin < clusterEnd) {
        current.push({ item, visualEnd });
        clusterEnd = Math.max(clusterEnd, visualEnd);
      } else {
        clusters.push(current);
        current = [{ item, visualEnd }];
        clusterEnd = visualEnd;
      }
    }
    if (current.length) clusters.push(current);
    for (const cluster of clusters) {
      const colEnds = [];
      for (const entry of cluster) {
        let col = colEnds.findIndex((end) => end <= entry.item.startMin);
        if (col === -1) {
          col = colEnds.length;
          colEnds.push(entry.visualEnd);
        } else {
          colEnds[col] = entry.visualEnd;
        }
        entry.item.col = col;
      }
      for (const entry of cluster) entry.item.cols = colEnds.length;
    }
    return sorted;
  }
  async function loadTimeline() {
    if (!$("shift-week").closest("[data-subpanel]").hidden) refreshShiftWeek();
    const request = ++state.timelineRequest;
    const date = $("timeline-date").value;
    renderTodayWeekStrip();
    stopTimelineClock();
    if (!date) {
      empty("timeline-focus", "Chọn ngày để xem lịch.");
      empty("timeline-list", "Chọn ngày để xem lịch.");
      $("timeline-conflicts").replaceChildren();
      $("timeline-conflicts").hidden = true;
      $("timeline-coverage").replaceChildren();
      $("timeline-coverage").hidden = true;
      return;
    }
    loading("timeline-focus");
    loading("timeline-list");
    $("timeline-conflicts").replaceChildren();
    $("timeline-conflicts").hidden = true;
    $("timeline-coverage").replaceChildren();
    $("timeline-coverage").hidden = true;
    try {
      const { data } = await api(timelinePath(date));
      if (request !== state.timelineRequest) return;
      const names = {
        event: "Sự kiện",
        workout: "Buổi tập",
        meal: "Bữa dự kiến",
      };
      const kindClass = {
        event: "is-planner",
        workout: "is-fitness",
        meal: "is-nutrition",
      };
      if (data.conflicts.length) {
        $("timeline-conflicts").hidden = false;
        $("timeline-conflicts").replaceChildren(
          node(
            "p",
            `Có ${data.conflicts.length} nhóm lịch trùng giờ.`,
            "notice-warning",
          ),
        );
      }
      const conflicted = new Set(
        data.conflicts.flatMap((group) => group.blockIds),
      );
      const potential = new Set(
        data.conflicts
          .filter((group) => group.certainty === "potential")
          .flatMap((group) => group.blockIds),
      );
      const dayStart = new Date(`${date}T00:00:00`);
      const dayEnd = new Date(dayStart);
      dayEnd.setDate(dayEnd.getDate() + 1);
      const dayStartMs = dayStart.getTime();
      const dayEndMs = dayEnd.getTime();

      renderTimelineFocus(data.blocks, date, names);
      const positioned = layoutDayCalBlocks(
        data.blocks.map((block) => {
          const rawStart = new Date(block.startAt).getTime();
          const rawEnd = new Date(block.endAt).getTime();
          const clampedStart = Math.max(
            dayStartMs,
            Math.min(dayEndMs - 15 * 60000, rawStart),
          );
          const clampedEnd = Math.max(
            clampedStart + 30 * 60000,
            Math.min(dayEndMs, rawEnd),
          );
          return {
            block,
            startMin: (clampedStart - dayStartMs) / 60000,
            endMin: (clampedEnd - dayStartMs) / 60000,
            col: 0,
            cols: 1,
          };
        }),
      );

      const shell = node("div", null, "daycal-shell");
      const bar = node("div", null, "daycal-bar");
      const statusText = data.blocks.length
        ? `${data.blocks.length} mục · Bấm ô giờ trống để thêm nhanh`
        : "Không có lịch trong ngày này. Bấm ô giờ để thêm sự kiện.";
      bar.append(node("span", statusText, "daycal-status"));

      const scrollWrap = node("div", null, "daycal-scroll");
      const grid = node("div", null, "daycal-grid");
      grid.style.height = `${24 * DAYCAL_HOUR_PX}px`;

      for (let h = 0; h < 24; h++) {
        const hourLabel = `${String(h).padStart(2, "0")}:00`;
        const row = node("div", null, "daycal-hour-row");
        row.style.top = `${h * DAYCAL_HOUR_PX}px`;
        row.style.height = `${DAYCAL_HOUR_PX}px`;
        row.append(node("span", hourLabel, "daycal-hour-label mono-num"));
        const slot = node("button", null, "daycal-hour-slot");
        slot.type = "button";
        slot.setAttribute("aria-label", `Thêm sự kiện lúc ${hourLabel}`);
        slot.title = `Bấm để thêm sự kiện lúc ${hourLabel}`;
        slot.addEventListener("click", () => openNewEventSheet(h));
        row.append(slot);
        grid.append(row);
      }

      const eventsLayer = node("div", null, "daycal-events-layer");
      for (const entry of positioned) {
        const { block, startMin, endMin, col, cols } = entry;
        const topPx = (startMin / 60) * DAYCAL_HOUR_PX;
        const rawHeightPx = ((endMin - startMin) / 60) * DAYCAL_HOUR_PX - 2;
        const isNarrow = cols > 1;
        const heightPx = Math.max(isNarrow ? 72 : 46, rawHeightPx);
        const isConflict = conflicted.has(block.blockId);
        const isCompact = heightPx < 68;
        const card = node(
          "article",
          null,
          `daycal-event ${kindClass[block.kind] || "is-planner"}${isConflict ? " is-conflict" : ""}${isCompact ? " is-compact" : ""}${isNarrow ? " is-narrow" : ""}`,
        );
        card.dataset.timelineBlock = block.blockId;
        card.style.top = `${topPx}px`;
        card.style.height = `${heightPx}px`;
        card.style.left = `calc(${(col / cols) * 100}% + 2px)`;
        card.style.width = `calc(${100 / cols}% - 4px)`;

        const head = node("div", null, "daycal-event-head");
        const meta = node("div", null, "daycal-event-meta");
        meta.append(
          node("span", names[block.kind], "daycal-kind"),
          node(
            "span",
            `${formatClockHm(new Date(block.startAt))}–${formatClockHm(new Date(block.endAt))}${block.endEstimated ? " (~)" : ""}`,
            "daycal-time mono-num",
          ),
        );
        if (isConflict) {
          meta.append(
            node(
              "span",
              potential.has(block.blockId) ? "Có thể trùng" : "Trùng giờ",
              "daycal-conflict-tag",
            ),
          );
        }
        const actionLabel =
          block.kind === "event"
            ? "Sửa sự kiện"
            : block.kind === "workout"
              ? "Mở buổi tập"
              : "Ghi bữa đã ăn";
        const actionBtn = button(
          actionLabel,
          (click) => {
            click.stopPropagation();
            openTimelineBlock(block, click.currentTarget);
          },
          "daycal-action",
        );
        const titleEl = node("h3", block.title, "daycal-event-title");
        titleEl.title = block.title;
        if (isNarrow) {
          card.append(titleEl, meta, actionBtn);
        } else {
          head.append(meta, actionBtn);
          card.append(head, titleEl);
        }

        card.addEventListener("click", (e) => {
          if (e.target.closest("button")) return;
          openTimelineBlock(block, actionBtn);
        });
        eventsLayer.append(card);
      }
      grid.append(eventsLayer);

      const isToday = date === localDate();
      let nowLineEl = null;
      let nowBadgeEl = null;
      let jumpBtn = null;
      let initialScroll = 0;

      const positionNowLine = () => {
        if (!nowLineEl || !nowBadgeEl) return 0;
        const now = new Date();
        if (date !== localDate(now)) {
          nowLineEl.hidden = true;
          if (jumpBtn) jumpBtn.hidden = true;
          stopTimelineClock();
          return 0;
        }
        const mins =
          now.getHours() * 60 + now.getMinutes() + now.getSeconds() / 60;
        const top = (mins / 60) * DAYCAL_HOUR_PX;
        const hm = formatClockHm(now);
        nowLineEl.style.top = `${top}px`;
        nowBadgeEl.textContent = hm;
        if (jumpBtn) jumpBtn.textContent = `● ${hm} · Hiện tại`;
        return top;
      };

      if (isToday) {
        nowLineEl = node("div", null, "daycal-now-line");
        nowLineEl.id = "timeline-now-line";
        nowBadgeEl = node("span", "", "daycal-now-badge mono-num");
        const rule = node("div", null, "daycal-now-rule");
        nowLineEl.append(nowBadgeEl, rule);
        grid.append(nowLineEl);

        jumpBtn = node("button", "", "daycal-now-jump mono-num");
        jumpBtn.type = "button";
        jumpBtn.addEventListener("click", () => {
          const top = positionNowLine();
          scrollWrap.scrollTo({
            top: Math.max(0, top - 140),
            behavior: "smooth",
          });
        });
        bar.append(jumpBtn);
        initialScroll = Math.max(0, positionNowLine() - 140);
        timelineClockInterval = setInterval(positionNowLine, 30000);
      } else {
        const firstMin = positioned.length ? positioned[0].startMin : 7 * 60;
        initialScroll = Math.max(0, (firstMin / 60 - 1) * DAYCAL_HOUR_PX);
      }

      scrollWrap.append(grid);
      shell.append(bar, scrollWrap);
      $("timeline-list").replaceChildren(shell);
      scrollWrap.scrollTop = initialScroll;
      message("timeline-message");
      return data.blocks;
    } catch (error) {
      if (request !== state.timelineRequest || error.cancelled) return;
      empty("timeline-focus", "Chưa tải được lịch.");
      empty("timeline-list", "Chưa tải được lịch.");
      message("timeline-message", error.message, true);
    }
  }
  function openTimelineBlock(block, trigger) {
    return run("global-message", trigger, async () => {
      if (block.kind === "event") await editEvent(block.resourceId);
      else if (block.kind === "workout") {
        await openPage("fitness");
        await loadSession(block.resourceId, true);
      } else {
        const { data } = await api(block.resourceUri.replace(/^\/api\/v1/, ""));
        await openPlannedMealForm(data);
      }
    });
  }
  function renderTimelineFocus(blocks, date, names) {
    const now = new Date();
    const isToday = date === localDate(now);
    const ongoing = isToday ? blocks.filter(
      (block) => new Date(block.startAt) <= now && now < new Date(block.endAt),
    ) : [];
    const upcoming = isToday ? blocks.filter((block) => new Date(block.startAt) > now) : blocks;
    const featured = [...ongoing, ...upcoming].slice(0, 3);
    if (!featured.length) {
      empty("timeline-focus", blocks.length ? "Hôm nay không còn mục sắp tới." : "Không có lịch trong ngày này.");
      return;
    }
    $("timeline-focus").replaceChildren(...featured.map((block) => {
      const card = node("article", null, "timeline-focus-item");
      const action = button(block.title, (event) => openTimelineBlock(block, event.currentTarget), "timeline-focus-action");
      action.append(node("span",
        `${ongoing.includes(block) ? "Đang diễn ra" : isToday ? "Tiếp theo" : names[block.kind]} · ${formatClockHm(new Date(block.startAt))}`,
        "small muted",
      ));
      card.append(action);
      return card;
    }));
  }
  $("timeline-date").addEventListener("change", refreshSelectedDay);
  $("timeline-date").addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    const input = event.currentTarget;
    if (!input.showPicker) return;
    try {
      input.showPicker();
      event.preventDefault();
    } catch {
      // Keep the native control available when the browser rejects showPicker().
    }
  });
  $("task-filter").addEventListener("change", () => {
    state.taskPage = 1;
    run("planner-message", null, loadTasks);
  });
  $("event-filter").addEventListener("change", () => {
    state.eventPage = 1;
    run("planner-message", null, loadEvents);
  });

  // Fitness: server computes volume; each set write uses the currently viewed session ETag.
  async function startQuickSession(title = "Buổi tập của tôi") {
    const { data } = await api("/workout-sessions", {
      method: "POST",
      body: {
        title,
        startedAt: new Date().toISOString(),
        note: null,
      },
    });
    state.sessionPage = 1;
    await loadSession(data.id, true);
    await Promise.all([loadSessions(), loadActiveWorkout()]);
    message("fitness-message", `Đã bắt đầu “${data.title}”.`);
  }
  async function loadSessions() {
    loading("session-list");
    const { data } = await api(
      `/workout-sessions?page=${state.sessionPage}&size=${pageSize}`,
    );
    if (!data.items.length)
      empty(
        "session-list",
        "Chưa có buổi tập nào. Bấm “+ Bắt đầu buổi tập” ở trên để bắt đầu.",
      );
    else
      $("session-list").replaceChildren(
        ...data.items.map((session) => {
          const card = node(
            "article",
            null,
            `item session-history-card${session.id === state.session?.id ? " selected" : ""}`,
          );
          card.dataset.sessionId = session.id;
          card.tabIndex = 0;
          card.setAttribute("role", "button");
          card.setAttribute(
            "aria-label",
            `Mở buổi tập ${session.title}`,
          );
          const openThis = () =>
            run("fitness-message", card, () => loadSession(session.id, true));
          card.addEventListener("click", openThis);
          card.addEventListener("keydown", (event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              openThis();
            }
          });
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
              `${session.sets?.length ?? 0} hiệp · ${num(session.totalVolumeKg)} kg`,
              "mono-num small muted",
            ),
          );
          return card;
        }),
      );
    paginate("session-pagination", data, state.sessionPage, (page) => {
      state.sessionPage = page;
      run("fitness-message", null, loadSessions);
    });
  }
  let lastSetRequest = 0;
  async function refreshOneHandPrev() {
    const request = ++lastSetRequest;
    updateRepeatSet();
    const prevCell = $("onehand-prev-set");
    const exId = $("set-exercise").value;
    prevCell.textContent = "—";
    if (!exId || !state.token) return;
    try {
      const { data } = await api(`/exercises/${exId}/last-set`);
      if (request === lastSetRequest && $("set-exercise").value === exId && data.item)
        prevCell.textContent = `${num(data.item.weightKg)}kg × ${num(data.item.reps)}`;
    } catch {
      // The previous set is a convenience. Recording stays available.
    }
  }
  async function loadSession(id, openDrawer = true, { replaceSetDraft = false } = {}) {
    const switched = state.session?.id !== id;
    if (switched && !replaceSetDraft && !discardForm("set-form")) return;
    const result = await api(`/workout-sessions/${id}`);
    if (switched) {
      cancelSetEdit();
      const select = $("set-exercise");
      const selected = select.value;
      $("set-form").reset();
      select.value = selected;
      $("set-exercise-search").value = "";
      stopRestTimer();
      const exerciseId = result.data.sets.at(-1)?.exerciseId || result.data.plannedContent?.exercises[0]?.exerciseId;
      if (exerciseId) {
        if (![...select.options].some((option) => option.value === exerciseId)) {
          const { data: exercise } = await api(`/exercises/${exerciseId}`);
          state.exercises = mergeCatalog(state.exercises, [exercise]);
          select.append(new Option(exercise.name, exerciseId));
        }
        select.value = exerciseId;
      }
    }
    state.session = result.data;
    state.sessionEtag = result.etag;
    renderSession();
    if (openDrawer) {
      openSheet("workout-sheet");
      refreshOneHandPrev();
    }
    document
      .querySelectorAll("[data-session-id]")
      .forEach((el) =>
        el.classList.toggle("selected", el.dataset.sessionId === id),
      );
  }
  function renderSession() {
    const session = state.session;
    if (!session) return;
    const running = isRun(session.plannedContent);
    const target = $("session-detail");
    const history = $("session-history");
    history.replaceChildren();
    const status = session.status;
    $("workout-sheet").classList.toggle("is-recording", status === "in_progress");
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
    if (running) {
      const elapsed = session.endedAt && session.startedAt
        ? Math.round((Date.parse(session.endedAt) - Date.parse(session.startedAt)) / 60000) : null;
      target.append(node("p", elapsed == null
        ? "Chạy bộ · " + session.estimatedDurationMinutes + " phút dự kiến"
        : "Đã chạy " + elapsed + " phút"));
    } else target.append(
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
        const cells = [
          ["#", String(index + 1), "col-idx"],
          [
            "Bài tập",
            set.exerciseName || exercise?.name || "Bài tập",
            "col-ex",
          ],
          ["Tạ (kg)", num(set.weightKg), "num"],
          ["Reps", num(set.reps), "num"],
          ["RPE", set.rpe != null ? num(set.rpe) : "-", "num"],
        ];
        for (const [labelText, textVal, cls] of cells) {
          const td = node("td", textVal, cls);
          td.dataset.label = labelText;
          row.append(td);
        }
        const actions = node("td");
        actions.dataset.label = "Thao tác";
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
            $("set-submit").textContent = "✓";
            $("set-submit").setAttribute("aria-label", "Lưu thay đổi hiệp");
            refreshOneHandPrev();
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
      history.append(wrap);
    } else if (!running)
      history.append(
        node(
          "p",
          "Chưa ghi hiệp nào. Chỉ thêm kết quả sau khi thực hiện.",
          "small muted",
        ),
      );
    if (!running && (session.plannedContent || session.sets?.length)) {
      history.append(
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
    if (session.plannedContent && !running) {
      const details = node("details", null, "plan-details below");
      details.append(
        node("summary", "Các bài tập dự kiến"),
        humanContent("workout", session.plannedContent),
      );
      history.append(details);
    }
    $("set-form").hidden = (running || status !== "in_progress") && !state.setEdit;
    $("complete-session").hidden = status !== "in_progress";
    $("complete-session").disabled = false;
    $("rest-timer-bar").hidden = running || status !== "in_progress";
    const nextNum = $("onehand-next-num");
    if (nextNum)
      nextNum.textContent = String((session.sets?.length ?? 0) + 1);
    if (status !== "in_progress") stopRestTimer();
    updateRepeatSet();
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
                await Promise.all([loadSessions(), loadActiveWorkout()]);
              }),
            styleClass,
          ),
        );
      }
      target.append(controls);
    }
  }
  formAction("session-form", "fitness-message", async (form) => {
    if (!discardForm("set-form"))
      throw Object.assign(new Error("Đã giữ bản nháp."), { cancelled: true });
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
    closeSheet("session-create-sheet");
    state.sessionPage = 1;
    await loadSession(data.id, true, { replaceSetDraft: true });
    await Promise.all([loadSessions(), loadActiveWorkout()]);
    message(
      "fitness-message",
      "Đã bắt đầu buổi tập. Ghi từng hiệp và bấm ✓.",
    );
  });
  function cancelSetEdit() {
    state.setEdit = null;
    clearDirty($("set-form"));
    $("set-submit").textContent = "✓";
    $("set-submit").setAttribute("aria-label", "Lưu hiệp");
    $("cancel-set-edit").hidden = true;
    updateRepeatSet();
    $("set-form").hidden = state.session?.status !== "in_progress";
  }
  $("cancel-set-edit").addEventListener("click", () => {
    cancelSetEdit();
    $("set-form").reset();
    refreshOneHandPrev();
  });
  formAction("set-form", "fitness-message", async (form) => {
    if (!state.session) throw new Error("Hãy chọn buổi tập trước.");
    if (!value(form, "exerciseId"))
      throw new Error(
        "Chưa chọn được bài tập. Thử từ khóa khác rồi chọn bài trước khi lưu.",
      );
    const edit = state.setEdit;
    const sessionId = state.session.id;
    await api(
      `/workout-sessions/${sessionId}/sets${edit ? `/${edit.id}` : ""}`,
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
    await loadSession(sessionId);
    await loadSessions();
    if (!edit && state.session?.status === "in_progress") startRestTimer(60);
    refreshOneHandPrev();
    message("fitness-message", "Đã lưu hiệp tập.");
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
      await Promise.all([loadSessions(), loadActiveWorkout()]);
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
  function renderPickerSuggestions(
    containerId,
    selectId,
    items,
    formatter,
    onPick,
  ) {
    const box = $(containerId);
    if (!box) return;
    if (!items.length) {
      box.replaceChildren();
      box.hidden = true;
      return;
    }
    box.replaceChildren(
      ...items.slice(0, 5).map((item) =>
        button(
          formatter(item),
          () => {
            $(selectId).value = item.id;
            box.replaceChildren();
            box.hidden = true;
            if (onPick) onPick(item);
          },
          "secondary",
        ),
      ),
    );
    box.hidden = false;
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
    renderPickerSuggestions(
      "set-exercise-suggestions",
      "set-exercise",
      q ? data.items : [],
      (item) => `${item.name} · ${item.equipment || "Không dụng cụ"}`,
      () => field($("set-form"), "reps").focus(),
    );
    if (state.session) renderSession();
  }
  async function loadExercises() {
    loading("exercise-list");
    const q = $("exercise-query").value.trim();
    const { data } = await api(
      `/exercises${query({ page: state.exercisePage, size: pageSize, q })}`,
    );
    if (!data.items.length) {
      empty("exercise-list", "Không có bài tập phù hợp. Thử từ khóa khác.");
      if (q)
        $("exercise-list").append(
          button("Xóa lọc", () => {
            $("exercise-query").value = "";
            state.exercisePage = 1;
            run("fitness-message", null, loadExercises);
          }),
        );
    } else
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
          card.append(
            details,
            button("Chọn bài này", () => {
              state.exercises = mergeCatalog(state.exercises, [exercise]);
              if (
                ![...$("set-exercise").options].some(
                  (o) => o.value === exercise.id,
                )
              )
                $("set-exercise").append(
                  new Option(exercise.name, exercise.id),
                );
              $("set-exercise").value = exercise.id;
              activateSubTab("fitness-sessions");
              refreshOneHandPrev();
              if (!$("set-form").hidden) {
                openSheet("workout-sheet");
                field($("set-form"), "weightKg").focus();
              } else {
                message(
                  "fitness-message",
                  `Đã chọn ${exercise.name}. Bấm “+ Bắt đầu buổi tập” để ghi hiệp.`,
                );
              }
            }),
          );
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
  async function loadActiveWorkout() {
    const { data } = await api(timelinePath(localDate()));
    state.activeWorkout = ongoingWorkout(data.blocks, new Date()) || null;
    const start = $("start-workout-cta");
    start.textContent = state.activeWorkout ? "Tiếp tục buổi tập" : "+ Bắt đầu buổi tập";
    $("active-workout-title").textContent = state.activeWorkout?.title || "";
  }
  async function loadFitness() {
    await loadTogether([
      loadSessions,
      loadActiveWorkout,
      loadRoutines,
      loadExercises,
      loadExerciseOptions,
      ...(state.session ? [() => loadSession(state.session.id, false)] : []),
    ]);
  }
  $("start-workout-cta").addEventListener("click", (event) =>
    run("fitness-message", event.currentTarget, async () => {
      await loadActiveWorkout();
      if (state.activeWorkout) await loadSession(state.activeWorkout.resourceId);
      else await startQuickSession();
    }),
  );
  function openSessionCreateSheet() {
    const form = $("session-form");
    if (!dirtyForms.has(form.id) && !busy.has(form))
      field(form, "startedAt").value = localInput();
    openSheet("session-create-sheet");
    field(form, "title").focus();
  }
  $("open-custom-session-sheet").addEventListener("click", openSessionCreateSheet);
  $("set-exercise").addEventListener("change", refreshOneHandPrev);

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
      state.nutritionTarget = null;
      $("profile-note").textContent =
        "Điền hồ sơ nếu bạn muốn xem mục tiêu dinh dưỡng tham khảo.";
      $("nutrition-target").replaceChildren();
      renderDaySummary();
    }
  }
  async function loadTarget() {
    const { data: target } = await api("/nutrition-profile/targets");
    state.nutritionTarget = target;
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
    renderDaySummary();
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
    await loadTogether([loadTarget, loadDaySummary]);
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
    renderPickerSuggestions(
      "meal-food-suggestions",
      "meal-food",
      q ? data.items : [],
      (food) =>
        `${displayFoodName(food.name)} · ${num(food.caloriesKcal)} kcal`,
      () => $("meal-servings").focus(),
    );
  }
  async function loadFoods() {
    loading("food-list");
    const q = $("food-query").value.trim();
    const { data } = await api(
      `/foods${query({ page: state.foodPage, size: pageSize, q })}`,
    );
    if (!data.items.length) {
      empty("food-list", "Không tìm thấy thực phẩm phù hợp.");
      if (q)
        $("food-list").append(
          button("Xóa lọc", () => {
            $("food-query").value = "";
            state.foodPage = 1;
            run("nutrition-message", null, loadFoods);
          }),
        );
    } else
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
          card.append(
            button("Chọn món này", () => {
              state.foods = mergeCatalog(state.foods, [food]);
              if (![...$("meal-food").options].some((o) => o.value === food.id))
                $("meal-food").append(new Option(foodLabel(food), food.id));
              $("meal-food").value = food.id;
              $("add-meal-item").disabled = false;
              activateSubTab("nutrition-today");
              $("meal-form").scrollIntoView({ block: "center" });
              $("meal-servings").focus();
            }),
          );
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
  function updateMealDraftSummary() {
    const box = $("meal-draft-summary");
    if (!state.mealItems.length) {
      box.hidden = true;
      box.textContent = "";
      return;
    }
    let kcal = 0,
      protein = 0,
      carbs = 0,
      fat = 0,
      known = 0;
    for (const item of state.mealItems) {
      const food = state.foods.find((f) => f.id === item.foodId);
      const servings = Number(item.servings);
      if (!food || !Number.isFinite(servings) || servings <= 0) continue;
      known++;
      kcal += Number(food.caloriesKcal || 0) * servings;
      protein += Number(food.proteinG || 0) * servings;
      carbs += Number(food.carbsG || 0) * servings;
      fat += Number(food.fatG || 0) * servings;
    }
    if (!known) {
      box.hidden = true;
      return;
    }
    box.textContent = `Tổng tạm tính: ${num(Math.round(kcal))} kcal · Đạm ${num(Math.round(protein * 10) / 10)} g · Carb ${num(Math.round(carbs * 10) / 10)} g · Béo ${num(Math.round(fat * 10) / 10)} g`;
    box.hidden = false;
  }
  function renderMealDraft() {
    $("meal-draft").replaceChildren(
      ...state.mealItems.map((item, index) => {
        const food = state.foods.find((f) => f.id === item.foodId);
        const unitHint = food
          ? `phần (${food.servingSize} ${food.servingUnit})`
          : "phần";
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
          updateMealDraftSummary();
        });
        row.append(
          node("span", item.foodName),
          amount,
          node("span", unitHint),
          remove,
        );
        return row;
      }),
    );
    updateMealDraftSummary();
  }
  function renderMealLink() {
    const meal = state.plannedMeal;
    const banner = $("meal-plan-link");
    banner.hidden = !meal;
    banner.querySelector(".planned-meal-chips")?.remove();
    $("meal-plan-summary").textContent = meal
      ? `Bữa dự kiến: ${meal.title} · ${when(meal.scheduledAt)}`
      : "";
    const plannedItems = meal?.plannedContent?.items || meal?.items || [];
    if (meal && plannedItems.length) {
      const chips = node("div", null, "planned-meal-chips");
      for (const item of plannedItems) {
        const food = state.foods.find((f) => f.id === item.foodId);
        const label = displayFoodName(
          item.foodName || food?.name || "Món trong kế hoạch",
        );
        chips.append(node("span", `${label} × ${num(item.servings)}`, "pill"));
      }
      $("meal-plan-summary").after(chips);
    }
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
      activateSubTab("nutrition-today");
      openMealSheet(meal.mealType || "lunch", "detail");
      $("meal-food").focus();
    }
  }

  $("cancel-meal-edit").addEventListener("click", () => {
    resetMealForm();
    closeSheet("meal-sheet");
  });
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
    activateSubTab("nutrition-today");
    renderMealDraft();
    openMealSheet(meal.mealType, "detail");
    field(form, "mealType").focus();
  }
  formAction("meal-form", "nutrition-message", async (form) => {
    if (!state.mealItems.length) {
      const quickFood = state.foods.find(
        (item) => item.id === $("meal-food").value,
      );
      const servings = Number($("meal-servings").value);
      if (
        quickFood &&
        Number.isFinite(servings) &&
        servings >= 0.1 &&
        servings <= 50
      ) {
        state.mealItems.push({
          foodId: quickFood.id,
          foodName: displayFoodName(quickFood.name),
          servings,
        });
        renderMealDraft();
      } else {
        throw new Error("Chọn thực phẩm và bấm Thêm món trước khi lưu bữa ăn.");
      }
    }
    if (
      state.mealItems.some(
        (i) =>
          !Number.isFinite(i.servings) || i.servings < 0.1 || i.servings > 50,
      )
    )
      throw new Error("Số phần mỗi món phải từ 0,1 đến 50.");
    const edit = state.mealEdit;
    const { data: saved } = await api(edit ? `/meal-logs/${edit.id}` : "/meal-logs", {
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
    state.openMealSlots[saved.mealType] = true;
    resetMealForm();
    closeSheet("meal-sheet");
    setNutritionDay(nutritionDate(saved.loggedAt));
    rememberFoods(saved.items.map((item) => item.foodId));
    await loadTogether([loadMeals, loadDaySummary]);
    message(
      "nutrition-message",
      "Đã lưu bữa ăn và cập nhật dinh dưỡng trong ngày.",
    );
  });
  function setMealSheetTab(tab) {
    const tabs = {
      quick: ["meal-tab-quick", "meal-quick-panel"],
      templates: ["meal-tab-templates", "meal-template-panel"],
      detail: ["meal-tab-detail", "meal-detail-panel"],
    };
    for (const [key, [btnId, panelId]] of Object.entries(tabs)) {
      $(btnId)?.setAttribute("aria-pressed", String(key === tab));
      $(panelId).hidden = key !== tab;
    }
  }
  function openMealSheet(mealType, tab = "quick") {
    state.quickMealType = mealType || "breakfast";
    $("meal-sheet-title").textContent =
      tab === "detail" && state.mealEdit
        ? `Sửa ${labels[state.quickMealType] || "bữa ăn"}`
        : `Thêm vào ${labels[state.quickMealType] || "bữa ăn"}`;
    if (tab === "detail") field($("meal-form"), "mealType").value = state.quickMealType;
    setMealSheetTab(tab);
    openSheet("meal-sheet");
    if (tab === "quick") {
      renderQuickFoodList();
      $("quick-food-search").focus();
    } else if (tab === "templates") {
      renderQuickTemplateList();
    }
  }
  async function quickAddFood(food) {
    const servings = Number($("quick-food-servings").value) || 1;
    if (!Number.isFinite(servings) || servings < 0.1 || servings > 50)
      throw new Error("Khẩu phần phải từ 0,1 đến 50.");
    const mealType = state.quickMealType || "breakfast";
    const summaryDay = $("summary-date").value;
    if (!summaryDay) throw new Error("Chọn ngày để ghi bữa ăn.");
    const { data } = await api(`/meal-logs${query({ date: summaryDay, mealType, page: 1, size: 1 })}`);
    const existing = data.items[0];
    if (existing) {
      const fresh = await api(`/meal-logs/${existing.id}`);
      const items = [
        ...fresh.data.items.map((i) => ({
          itemId: i.id,
          foodId: i.foodId,
          servings: i.servings,
        })),
        { foodId: food.id, servings },
      ];
      await api(`/meal-logs/${existing.id}`, {
        method: "PUT",
        etag: fresh.etag,
        body: {
          mealType: fresh.data.mealType,
          loggedAt: fresh.data.loggedAt,
          note: fresh.data.note || null,
          items,
        },
      });
    } else {
      const loggedAt = nutritionTime(summaryDay, mealType);
      await api("/meal-logs", {
        method: "POST",
        body: {
          mealType,
          loggedAt,
          note: null,
          items: [{ foodId: food.id, servings }],
        },
      });
    }
    rememberFoods([food.id]);
    state.openMealSlots[mealType] = true;
    state.mealPage = 1;
    await loadTogether([loadMeals, loadDaySummary]);
    renderQuickFoodList();
    message(
      "nutrition-message",
      `Đã thêm ${displayFoodName(food.name)} vào ${labels[mealType]}.`,
    );
  }
  async function quickAddTemplate(tpl) {
    const summaryDay = $("summary-date").value;
    if (!summaryDay) throw new Error("Chọn ngày để ghi bữa ăn.");
    const mealType = state.quickMealType || tpl.mealType;
    const { data: full } = await api(`/meal-templates/${tpl.id}`);
    const loggedAt = nutritionTime(summaryDay, mealType);
    await api("/meal-logs", {
      method: "POST",
      body: {
        mealType,
        loggedAt,
        note: full.title,
        items: full.items.map((i) => ({
          foodId: i.foodId,
          servings: Number(i.servings),
        })),
      },
    });
    rememberFoods(full.items.map((item) => item.foodId));
    state.openMealSlots[mealType] = true;
    state.mealPage = 1;
    closeSheet("meal-sheet");
    await loadTogether([loadMeals, loadDaySummary]);
    message(
      "nutrition-message",
      `Đã ghi mẫu “${full.title}” vào ${labels[mealType]}.`,
    );
  }
  function renderQuickFoodList(items = state.foods) {
    const list = $("quick-food-list");
    if (!list) return;
    const recentOrder = new Map(
      state.recentFoodIds.map((id, idx) => [id, idx]),
    );
    const sorted = [...items].sort((a, b) => {
      const ra = recentOrder.has(a.id) ? recentOrder.get(a.id) : 999;
      const rb = recentOrder.has(b.id) ? recentOrder.get(b.id) : 999;
      return ra - rb;
    });
    if (!sorted.length) {
      list.replaceChildren(
        node("p", "Không tìm thấy món phù hợp.", "empty"),
      );
      return;
    }
    list.replaceChildren(
      ...sorted.slice(0, 30).map((food) => {
        const row = node("div", null, "quick-food-row");
        const info = node("div", null, "quick-food-info");
        info.append(
          node("strong", displayFoodName(food.name)),
          node(
            "span",
            `${num(food.caloriesKcal)} kcal · ${food.servingSize}${food.servingUnit} · P ${num(food.proteinG)}g · C ${num(food.carbsG)}g · F ${num(food.fatG)}g`,
          ),
        );
        const addBtn = button(
          "+",
          () => run("nutrition-message", $("meal-quick-panel"), () => quickAddFood(food)),
          "quick-add-btn",
        );
        addBtn.setAttribute("aria-label", `Thêm ${displayFoodName(food.name)}`);
        row.append(info, addBtn);
        return row;
      }),
    );
  }
  function renderQuickTemplateList() {
    const list = $("quick-template-list");
    if (!list) return;
    if (!state.templatesCache.length) {
      list.replaceChildren(
        node("p", "Chưa có bữa mẫu nào. Tạo mẫu ở tab Bữa mẫu.", "empty"),
      );
      return;
    }
    list.replaceChildren(
      ...state.templatesCache.map((tpl) => {
        const row = node("div", null, "quick-food-row");
        const info = node("div", null, "quick-food-info");
        info.append(
          node("strong", tpl.title),
          node(
            "span",
            `${labels[tpl.mealType]} · ${num(tpl.totalCaloriesKcal)} kcal`,
          ),
        );
        const addBtn = button(
          "+",
          () => run("nutrition-message", $("meal-template-panel"), () => quickAddTemplate(tpl)),
          "quick-add-btn",
        );
        addBtn.setAttribute("aria-label", `Thêm mẫu ${tpl.title}`);
        row.append(info, addBtn);
        return row;
      }),
    );
  }
  function rememberFoods(ids) {
    state.recentFoodIds = [...new Set([...ids, ...state.recentFoodIds])].slice(0, 12);
  }
  async function loadRecentFoods() {
    const { data } = await api("/meal-logs?page=1&size=10");
    rememberFoods(data.items.flatMap((meal) => meal.items.map((item) => item.foodId)));
  }
  async function loadMeals() {
    const request = ++state.mealsRequest;
    const date = $("summary-date").value;
    const page = state.mealPage;
    if (!date) {
      empty("meal-list", "Chọn ngày để xem nhật ký.");
      return;
    }
    const { data } = await api(`/meal-logs${query({ date, page, size: pageSize })}`);
    if (request !== state.mealsRequest || $("summary-date").value !== date) return;
    if (page > 1 && !data.items.length) {
      state.mealPage = Math.max(1, Math.ceil(data.total / pageSize));
      return loadMeals();
    }
    const slotTypes = ["breakfast", "lunch", "dinner", "snack"];
    $("meal-list").replaceChildren(
      ...slotTypes.map((type) => {
        const meals = data.items.filter((m) => m.mealType === type);
        const slotKcal = meals.reduce(
          (sum, m) => sum + Number(m.totalCaloriesKcal || 0),
          0,
        );
        const isOpen =
          Boolean(state.openMealSlots[type]) && meals.length > 0;
        const slot = node("section", null, "meal-slot-card");
        slot.dataset.mealSlot = type;
        const header = node("div", null, "meal-slot-header");
        const toggle = node("button", null, "meal-slot-toggle");
        toggle.type = "button";
        toggle.setAttribute("aria-expanded", String(isOpen));
        const meta = node("div", null, "meal-slot-meta");
        meta.append(
          node("strong", labels[type]),
          node(
            "span",
            meals.length
              ? `${num(Math.round(slotKcal))} kcal · ${meals.length} lượt`
              : data.total > pageSize ? "Chưa ghi trên trang này" : "Chưa ghi",
          ),
        );
        toggle.append(meta);
        const addBtn = button(
          "+",
          () => openMealSheet(type, "quick"),
          "meal-slot-add",
        );
        addBtn.setAttribute("aria-label", `Thêm món vào ${labels[type]}`);
        const body = node("div", null, "meal-slot-body");
        body.hidden = !isOpen;
        toggle.addEventListener("click", () => {
          if (!meals.length) {
            openMealSheet(type, "quick");
            return;
          }
          state.openMealSlots[type] = body.hidden;
          body.hidden = !body.hidden;
          toggle.setAttribute("aria-expanded", String(!body.hidden));
        });
        for (const meal of meals) {
          const card = node("article", null, "item");
          card.dataset.mealId = meal.id;
          const head = node("div", null, "item-head");
          head.append(
            node(
              "strong",
              meal.items
                .map(
                  (item) =>
                    `${displayFoodName(item.foodName)} ×${num(item.servings)}`,
                )
                .join(", "),
            ),
            node(
              "span",
              `${num(meal.totalCaloriesKcal)} kcal`,
              "pill domain-nutrition mono-num",
            ),
          );
          card.append(
            head,
            node(
              "p",
              `Đạm ${num(meal.totalProteinG)}g · Tinh bột ${num(meal.totalCarbsG)}g · Béo ${num(meal.totalFatG)}g`,
              "small muted mono-num",
            ),
          );
          if (meal.note) card.append(node("p", meal.note, "small muted"));
          const actions = node("div", null, "actions");
          actions.append(
            button("Sửa", (click) =>
              run("nutrition-message", click.currentTarget, () =>
                editMeal(meal.id),
              ),
            ),
            button("Lưu thành bữa mẫu", (click) =>
              run("nutrition-message", click.currentTarget, () =>
                templateDraft({
                  title: labels[meal.mealType],
                  mealType: meal.mealType,
                  items: meal.items,
                }),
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
          body.append(card);
        }
        header.append(toggle, addBtn);
        slot.append(header, body);
        return slot;
      }),
    );
    if (data.total > pageSize) {
      paginate("meal-pagination", data, page, (next) => {
        state.mealPage = next;
        run("nutrition-message", null, loadMeals);
      });
    } else $("meal-pagination").replaceChildren();
  }
  async function loadNutrition() {
    await loadTogether([
      loadProfile,
      loadFoods,
      loadFoodOptions,
      loadMeals,
      loadRecentFoods,
      loadTemplates,
      loadDaySummary,
    ]);
  }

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
            run("weekplan-message", click.currentTarget, async () => {
              await readPlan(plan.id);
              activateSubTab("weekplan-create");
              if (matchMedia("(max-width: 760px)").matches) {
                window.scrollTo({ top: 0, behavior: "instant" });
                requestAnimationFrame(() => fitPlanTimeline(true));
                return;
              }
              $("plan-detail").scrollIntoView({
                block: "start",
                behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
                  ? "instant"
                  : "smooth",
              });
            }),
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
    const selectedSource = $("ai-source").value || "automatic";
    fillOptions("ai-source", [
      { id: "automatic", name: "Tự động · Có dự phòng" },
      ...(data.enabled ? [{ id: "chatgpt", name: "ChatGPT local" }] : []),
    ]);
    $("ai-source-wrap").hidden = !data.enabled;
    if (
      [...$("ai-source").options].some(
        (option) => option.value === selectedSource,
      )
    )
      $("ai-source").value = selectedSource;
    const selected = activeAIProvider();
    $("ai-plan-form").dataset.provider = selected || "";
    aiSelectedSource = selected;
    $("ai-oauth-bar").hidden = !data.enabled;
    $("ai-model-wrap").hidden = selected === "automatic";
    if (selected === "automatic") {
      $("ai-oauth-bar").hidden = true;
      $("ai-consent-target").textContent = "Google Gemini và Groq dự phòng";
      fillOptions("ai-model", [{ id: "automatic", name: "Tự động" }]);
      $("ai-status").textContent = "Tự động · Có dự phòng";
      $("ai-generate").disabled = busy.has($("ai-plan-form"));
      return;
    }
    $("ai-live-dot")?.classList.toggle("is-live", selected !== null);
    $("ai-connect").className =
      data.enabled && !hasChatGPT && !hasApiKey ? "primary" : "secondary";
    if (selected === "api-key") {
      $("ai-intro-target").textContent = provider.label;
      $("ai-model-label").textContent = "Model AI";
      $("ai-consent-target").textContent =
        `${provider.label} (API key máy chủ)`;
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
    const statusText = !data.enabled
      ? "Chưa bật trợ lý AI trên máy chủ này. Chuyển sang tab Tạo từ mẫu ở trên để lập lịch tuần."
      : active?.connected
        ? "Đã đăng nhập nhưng chưa cấp quyền sử dụng AI. Chọn Đăng nhập lại để cấp quyền, hoặc chuyển sang Tạo từ mẫu."
        : "Chưa kết nối ChatGPT. Chọn Continue with ChatGPT hoặc chuyển sang Tạo từ mẫu.";
    $("ai-status").textContent = statusText;
    $("ai-generate").disabled = true;
    fillOptions("ai-model", [], "Chưa có model AI khả dụng");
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
  // Only reviewed intervals enter the plan. The image stays in this dialog.
  let imageRequest = 0;
  const scheduleSheet = $("schedule-sheet");
  const busyRows = $("busy-rows");
  const scanButton = $("scan-schedule");
  const scanLabel = scanButton.textContent;
  let scanRetryAt = 0;
  let scanTimer;
  function updateScanButton() {
    clearTimeout(scanTimer);
    const seconds = Math.ceil((scanRetryAt - Date.now()) / 1000);
    scanButton.disabled = seconds > 0;
    scanButton.textContent = seconds > 0 ? "Thử gửi lại sau " + seconds + " giây" : scanLabel;
    if (seconds > 0) scanTimer = setTimeout(updateScanButton, 1000);
  }
  const weekField = field($("plan-form"), "weekStart");
  function setBusySlots(slots) {
    state.busySlots = slots;
    $("schedule-count").textContent = slots.length ? slots.length + " khung bận" : "Ảnh lịch";
  }
  function clearScheduleImage() {
    imageRequest++;
    $("schedule-file").value = "";
    $("schedule-preview").removeAttribute("src");
    $("schedule-preview").hidden = $("schedule-send").hidden = true;
    clearTimeout(scanTimer);
    $("pick-schedule").disabled = false;
    $("apply-busy").disabled = false;
    $("schedule-progress").textContent = "";
  }
  function appendBusyRow(slot) {
    if (busyRows.children.length >= 80) {
      $("schedule-progress").textContent = "Tối đa 80 khoảng bận mỗi tuần.";
      return;
    }
    const row = node("div", null, "busy-row");
    const day = node("select");
    day.setAttribute("aria-label", "Thứ");
    ["T2","T3","T4","T5","T6","T7","CN"].forEach((name,i) =>
      day.append(new Option(name, String(i+1))));
    day.value = String(slot.weekday);
    row.append(day);
    for (const key of ["start", "end"]) {
      const input = node("input");
      input.type = "time";
      input.required = true;
      input.setAttribute("aria-label", key === "start" ? "Bắt đầu bận" : "Hết bận");
      input.value = slot[key] === "24:00" ? "00:00" : slot[key];
      row.append(input);
    }
    const remove = button("×", () => row.remove(), "remove-busy");
    remove.setAttribute("aria-label", "Xóa khoảng bận");
    row.append(remove);
    busyRows.append(row);
  }
  function reviewedSlots() {
    const result = [];
    for (const row of busyRows.children) {
      const [day, start, end] = row.children;
      const finish = end.value === "00:00" ? "24:00" : end.value;
      if (!start.reportValidity() || !end.reportValidity()) return;
      if (finish <= start.value) {
        $("schedule-progress").textContent = "Giờ kết thúc phải sau giờ bắt đầu. Ca qua đêm cần tách ở 00:00.";
        end.focus();
        return;
      }
      result.push({ weekday: Number(day.value), start: start.value, end: finish });
    }
    return result;
  }
  weekField.addEventListener("change", () => {
    if (weekField.value) weekField.value = window.UPWeekTimeline.mondayOf(weekField.value);
  });
  $("open-schedule").addEventListener("click", () => {
    if (!weekField.reportValidity()) return;
    clearScheduleImage();
    busyRows.replaceChildren();
    $("pick-schedule").textContent = state.busySlots?.length ? "+ Đọc thêm ảnh khác" : "+ Chọn ảnh lịch";
    (state.busySlots || []).forEach(appendBusyRow);
    const dates = window.UPWeekTimeline.weekDays(weekField.value);
    $("schedule-week").textContent = "Giờ bận · " + shortDay(dates[0]) + " – " + shortDay(dates[6]);
    openSheet("schedule-sheet");
  });
  scheduleSheet.addEventListener("close", () => {
    clearScheduleImage();
    busyRows.replaceChildren();
  });
  $("pick-schedule").addEventListener("click", () => $("schedule-file").click());
  $("remove-schedule").addEventListener("click", clearScheduleImage);
  $("add-busy").addEventListener("click", () => {
    appendBusyRow({weekday: 1, start:"07:00", end:"09:50"});
    busyRows.lastElementChild?.querySelector("select").focus();
  });
  $("apply-busy").addEventListener("click", () => {
    const slots = reviewedSlots();
    if (!slots) return;
    setBusySlots(slots);
    markDirty($("ai-plan-form"));
    scheduleSheet.close();
  });
  async function timetableJpeg(file) {
    if (file.size > 20 * 1024 * 1024) throw new Error("Chọn ảnh nhỏ hơn 20 MB.");
    const source = URL.createObjectURL(file);
    try {
      const img = new Image();
      img.src = source;
      await img.decode();
      const canvas = document.createElement("canvas");
      const ctx = canvas.getContext("2d");
      for (const edge of [2200, 1700, 1280, 960]) {
        const scale = Math.min(1, edge / Math.max(img.naturalWidth, img.naturalHeight));
        canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
        canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
        ctx.fillStyle = "#fff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        const jpeg = canvas.toDataURL("image/jpeg", 0.86);
        if (jpeg.startsWith("data:image/jpeg;base64,") && jpeg.length < 1000000) return jpeg;
      }
      throw new Error("Ảnh quá lớn. Hãy cắt bớt phần ngoài lịch.");
    } finally {
      URL.revokeObjectURL(source);
    }
  }
  $("schedule-file").addEventListener("change", async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    clearScheduleImage();
    const request = imageRequest;
    $("apply-busy").disabled = true;
    $("schedule-progress").textContent = "Đang chuẩn bị ảnh…";
    try {
      const jpeg = await timetableJpeg(file);
      if (request !== imageRequest) return;
      $("schedule-preview").src = jpeg;
      updateScanButton();
      $("schedule-preview").hidden = $("schedule-send").hidden = false;
      $("schedule-progress").textContent = "";
    } catch (error) {
      if (request !== imageRequest) return;
      $("apply-busy").disabled = false;
      $("schedule-progress").textContent = error instanceof DOMException
        ? "Không mở được ảnh. Thử ảnh chụp màn hình PNG hoặc JPEG." : error.message;
    }
  });
  scanButton.addEventListener("click", async () => {
    const request = ++imageRequest;
    const status = $("schedule-progress");
    const jpeg = $("schedule-preview").src.split(",")[1];
    scanButton.disabled = $("pick-schedule").disabled = $("apply-busy").disabled = true;
    status.textContent = "Gemini đang đọc các khung giờ…";
    try {
      const {data} = await api("/ai/schedule-image", {
        method:"POST", body: {jpeg, shareImage:true},
      });
      if (request !== imageRequest || !scheduleSheet.open) return;
      const previous = reviewedSlots();
      if (!previous) return;
      const key = (slot) => [slot.weekday,slot.start,slot.end].join("-");
      const slots = [...new Map([...previous, ...data.slots].map((s) => [key(s),s])).values()];
      if (slots.length > 80) throw new Error("Quá 80 khoảng bận. Hãy gộp bớt các khoảng liền nhau.");
      busyRows.replaceChildren();
      slots.sort((a,b) => key(a).localeCompare(key(b))).forEach(appendBusyRow);
      clearScheduleImage();
      status.textContent = (data.partial ? "Có ô chưa đọc rõ. " : "") +
        "Đọc được " + data.slots.length + " khoảng bận. Kiểm tra và sửa nếu cần.";
      $("pick-schedule").textContent = "+ Đọc thêm ảnh khác";
    } catch (error) {
      if (request !== imageRequest || error.cancelled) return;
      status.textContent = error.message;
      if (error.retryAfter > 0) scanRetryAt = Date.now() + error.retryAfter * 1000;
      updateScanButton();
      $("pick-schedule").disabled = false;
      $("apply-busy").disabled = false;
    }
  });

  formAction("ai-plan-form", "weekplan-message", async (form) => {
    const settings = $("plan-form");
    if (!settings.reportValidity()) return;
    const weekStart = value(settings, "weekStart");
    if (new Date(`${weekStart}T12:00:00`).getDay() !== 1)
      throw new Error("Chọn Thứ Hai đầu tuần.");
    const requestText = value(form, "requestText");
    const goals = {
      focus: requestText.slice(0, 300),
      busySlots: state.busySlots || [],
      workoutDaysPerWeek: Number(value(settings, "workoutDaysPerWeek")),
      maxStudyHoursPerDay: Number(value(settings, "maxStudyHoursPerDay")),
    };
    if (value(settings, "dailyCalorieTargetKcal"))
      goals.dailyCalorieTargetKcal = Number(
        value(settings, "dailyCalorieTargetKcal"),
      );
    const provider = activeAIProvider() || "automatic";
    setWeekPlanStep("loading");
    try {
      const { data } = await api("/ai/week-plans", {
        method: "POST",
        body: {
          plan: {
            weekStart,
            mode: "weekly",
            goals,
            routineId: value(settings, "routineId") || null,
            mealTemplateIds: [...$("weekly-templates").selectedOptions].map(
              (option) => option.value,
            ),
          },
          requestText,
          model: value(form, "model") || "automatic",
          shareContext: field(form, "shareContext").checked,
          provider,
        },
      });
      state.planOrigin = { id: data.plan.id, provider: data.provider };
      await readPlan(data.plan.id);
      clearDirty(form);
      message("weekplan-message");
    } catch (error) {
      setWeekPlanStep("input");
      throw error;
    }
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
    message("weekplan-message", "Đã lưu bản nháp.");
  });
  formAction("read-plan-form", "weekplan-message", async (form) => {
    await readPlan(value(form, "id"));
    activateSubTab("weekplan-create");
    if (matchMedia("(max-width: 760px)").matches) {
      window.scrollTo({ top: 0, behavior: "instant" });
      requestAnimationFrame(() => fitPlanTimeline(true));
    } else $("plan-detail").scrollIntoView({ block: "start" });
  });
  async function readPlan(id) {
    const editor = document.querySelector(".draft-editor");
    if (editor && dirtyForms.has(editor.id) && !discardForm(editor.id)) return;
    const request = ++state.planReadRequest;
    const { data: plan, etag } = await api(
      `/week-plans/${encodeURIComponent(id)}`,
    );
    const days = window.UPWeekTimeline.weekDays(plan.weekStart);
    const end = new Date(days[6] + "T12:00:00Z");
    end.setUTCDate(end.getUTCDate() + 1);
    let timeline = null;
    try {
      const result = await api(
        "/timeline" +
          query({
            fromDate: plan.weekStart,
            toDate: end.toISOString().slice(0, 10),
            timezone: state.userTimezone,
          }),
      );
      timeline = result.data;
    } catch (error) {
      if (error.cancelled) throw error;
    }
    if (request !== state.planReadRequest) return;
    if (state.plan?.id !== plan.id) {
      state.planDayFilter = (plan.items.find((item) => !item.accepted) || plan.items[0])?.dayDate || plan.weekStart;
      state.planByShift = matchMedia("(max-width: 760px)").matches;
      state.planSelectedItem = null;
    }
    state.planSelection = window.UPWeekTimeline.selectionForPlan(
      state.plan,
      plan,
      state.planSelection,
    );
    if (state.plan?.id !== plan.id || state.planEtag !== etag)
      state.pendingPlanAccept = null;
    state.plan = plan;
    state.planEtag = etag;
    state.planTimeline = timeline;
    if (state.planOrigin?.id !== plan.id) state.planOrigin = null;
    $("plan-id").value = plan.id;
    await loadTogether([loadExerciseOptions, loadFoodOptions]);
    if (request !== state.planReadRequest) return;
    renderPlan(plan);
    setWeekPlanStep("review");
    await loadPlans();
  }

  function shortTime(value) {
    if (!value) return "";
    return new Date(value).toLocaleTimeString("vi-VN", {
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
  }

  function setWeekPlanStep(step) {
    for (const name of ["input", "loading", "review", "success"])
      $("weekplan-" + name).hidden = name !== step;
    document.querySelectorAll("[data-wp-step]").forEach((el) => {
      if (el.dataset.wpStep === (step === "loading" ? "input" : step))
        el.setAttribute("aria-current", "step");
      else el.removeAttribute("aria-current");
    });
    if (step === "review") {
      if (matchMedia("(max-width: 760px)").matches)
        window.scrollTo({ top: 0, behavior: "instant" });
      requestAnimationFrame(() => fitPlanTimeline(true));
    }
  }
  function fitPlanTimeline(focusSelection = false) {
    const board = document.querySelector("#plan-detail .shift-board");
    if (board?.getClientRects().length) {
      const mobile = matchMedia("(max-width: 760px)").matches;
      const nav = mobile ? document.querySelector(".side-nav").offsetHeight : 0;
      const footer = mobile ? document.querySelector(".wp-review-footer:has(#wp-confirm)")?.offsetHeight || 0 : 0;
      board.style.maxHeight = Math.max(180, innerHeight - board.getBoundingClientRect().top - nav - footer - 8) + "px";
      if (focusSelection) {
        const day = state.planDayFilter;
        const item = state.plan.items.find((item) => item.dayDate === day && !item.accepted);
        focusShift(board, day, item?.id);
      }
      return;
    }
    const viewport = document.querySelector(".wp-time-viewport");
    if (!matchMedia("(max-width: 760px)").matches) {
      viewport?.style.removeProperty("height");
      return;
    }
    if (!viewport || viewport.hidden || !viewport.getClientRects().length)
      return;
    const footer = document.querySelector(".wp-review-footer:has(#wp-confirm)");
    const navHeight = document
      .querySelector(".side-nav")
      .getBoundingClientRect().height;
    const available =
      innerHeight -
      navHeight -
      (footer?.getBoundingClientRect().height || 0) -
      viewport.getBoundingClientRect().top -
      12;
    viewport.style.height = `${Math.max(140, Math.min(360, available))}px`;
    if (focusSelection) {
      const selected = viewport.querySelector('[aria-pressed="true"]');
      if (selected)
        viewport.scrollTop = Math.max(
          0,
          selected.offsetTop - viewport.clientHeight / 3 + 12,
        );
    }
  }
  window.addEventListener("resize", () =>
    requestAnimationFrame(() => fitPlanTimeline()),
  );
  matchMedia("(max-width: 760px)").addEventListener("change", (event) => {
    const list = document.querySelector(".wp-day-activities");
    if (list) list.open = !event.matches;
    if (!event.matches)
      document.querySelector(".wp-detail-sheet[open]")?.close();
  });
  function leavePlanReview() {
    const editor = document.querySelector(".draft-editor");
    if (editor && !discardForm(editor.id)) return;
    if (editor) {
      clearDirty(editor);
      guardedForms.delete(editor.id);
      editor.remove();
    }
    setWeekPlanStep("input");
  }
  $("wp-back").addEventListener("click", leavePlanReview);
  $("wp-new").addEventListener("click", () => {
    setBusySlots([]);
    setWeekPlanStep("input");
  });
  $("wp-open-week").addEventListener("click", async () => {
    $("timeline-date").value = state.lastAcceptedDay || state.plan.weekStart;
    activateSubTab("planner-shifts");
    window.scrollTo({ top: 0, behavior: "instant" });
    await openPage("planner");
  });
  $("wp-review-again").addEventListener("click", () =>
    setWeekPlanStep("review"),
  );

  function renderPlan(plan) {
    if (!plan.items.length) return renderLegacyPlan(plan);
    const target = $("plan-detail"),
      math = window.UPWeekTimeline;
    for (const form of target.querySelectorAll(".draft-editor")) {
      clearDirty(form);
      guardedForms.delete(form.id);
    }
    target.replaceChildren();
    const zone = state.userTimezone || "Asia/Ho_Chi_Minh";
    const days = math.weekDays(plan.weekStart);
    if (!days.includes(state.planDayFilter)) state.planDayFilter = days[0];
    const day = state.planDayFilter;
    const canAccept = ["draft", "partially_accepted"].includes(plan.status);
    const remaining = plan.items.filter((item) => !item.accepted);
    const heading = node("div", null, "wp-plan-meta");
    const shortDate = (date) =>
      new Intl.DateTimeFormat("vi-VN", {
        day: "2-digit",
        month: "2-digit",
        timeZone: "UTC",
      }).format(new Date(date + "T12:00:00Z"));
    heading.append(
      node("span", `${shortDate(days[0])} – ${shortDate(days[6])}`),
      node("span", labels[plan.status] || plan.status, "small muted"),
    );
    target.append(heading);
    const origin =
      state.planOrigin?.id === plan.id ? state.planOrigin.provider : null;
    const source = { "api-key": aiProvider?.label || "AI", groq: "Groq", chatgpt: "ChatGPT" }[origin]
      || (plan.source === "mock" ? "Từ mẫu" : plan.source === "official-connector" ? "AI" : "Nhập ngoài");
    heading.lastChild.textContent = source + " · " + heading.lastChild.textContent;
    const notice = $("wp-provider-notice");
    notice.hidden = origin !== "template";
    notice.textContent = notice.hidden ? "" : plan.rationale;
    if (!state.planTimeline)
      target.append(
        node(
          "p",
          "Chưa tải được lịch hiện có. Hãy tải lại trước khi xác nhận.",
          "message error",
        ),
      );
    const switchView = (byShift, date = day) => {
      const editor = target.querySelector(".draft-editor");
      if (editor && !discardForm(editor.id)) return;
      state.planDayFilter = date;
      state.planByShift = byShift;
      renderPlan(plan);
    };
    const modes = node("div", null, "wp-view-modes");
    for (const [name, byShift] of [["Theo ca", true], ["Theo giờ", false]]) {
      const mode = button(name, () => switchView(byShift), "wp-mode-button");
      mode.setAttribute("aria-pressed", String(state.planByShift === byShift));
      modes.append(mode);
    }
    target.append(modes);
    const tabs = node("div", null, "wp-days");
    tabs.hidden = state.planByShift;
    tabs.setAttribute("role", "tablist");
    tabs.setAttribute("aria-label", "Ngày trong tuần");
    for (const [index, date] of days.entries()) {
      const tab = button(
        "",
        () => {
          const editor = target.querySelector(".draft-editor");
          if (editor && !discardForm(editor.id)) return;
          state.planDayFilter = date;
          renderPlan(plan);
          $("wp-day-" + date).focus({ preventScroll: true });
        },
        "wp-day",
      );
      tab.id = "wp-day-" + date;
      tab.dataset.planDayBtn = date;
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-selected", String(date === day));
      tab.setAttribute("aria-controls", "wp-day-panel");
      const count = plan.items.filter(
        (item) => item.dayDate === date && !item.accepted,
      ).length;
      tab.dataset.proposalCount = String(count);
      tab.setAttribute("aria-label", `${shortDate(date)}, ${count} đề xuất`);
      tab.append(
        node("span", ["T2", "T3", "T4", "T5", "T6", "T7", "CN"][index]),
        node("strong", String(Number(date.slice(-2)))),
        node("small", count ? `${count} đề xuất` : "Không có đề xuất"),
      );
      tab.addEventListener("keydown", (event) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key))
          return;
        event.preventDefault();
        const i =
          event.key === "Home"
            ? 0
            : event.key === "End"
              ? 6
              : (index + (event.key === "ArrowRight" ? 1 : 6)) % 7;
        $("wp-day-" + days[i]).click();
      });
      tabs.append(tab);
    }
    target.append(tabs);
    const grid = node("div", null, "wp-daily-grid");
    const panel = node("section", null, "wp-day-panel");
    panel.id = "wp-day-panel";
    panel.setAttribute("role", "tabpanel");
    panel.setAttribute("aria-labelledby", "wp-day-" + day);
    const dayHeading = node("div", null, "wp-day-heading");
    dayHeading.append(
      node(
        "h3",
        new Intl.DateTimeFormat("vi-VN", {
          weekday: "long",
          day: "2-digit",
          month: "2-digit",
          timeZone: "UTC",
        }).format(new Date(day + "T12:00:00Z")),
      ),
      node("div", null, "wp-legend"),
    );
    dayHeading.lastChild.append(
      node("span", "Đã có", "is-existing"),
      node("span", "Đề xuất"),
    );
    panel.append(dayHeading);
    const represented = new Set(
      plan.items.flatMap((item) =>
        (item.createdResources || []).map((ref) => ref.resourceId),
      ),
    );
    const existing = (state.planTimeline?.blocks || [])
      .filter((block) => !represented.has(block.resourceId))
      .map((block) => ({
        ...block,
        id: "existing:" + block.blockId,
        existing: true,
      }));
    const weekEvents = [
      ...plan.items.map((item) => ({ ...item, id: "item:" + item.id, item })),
      ...existing,
      ...(plan.goals.busySlots || []).map((slot, index) => ({
        id: "busy:" + index, title: "Giờ bận", kind: "busy", existing: true,
        startAt: accountTime(days[slot.weekday - 1], slot.start),
        endAt: accountTime(days[slot.weekday - 1], slot.end),
      })),
    ];
    const events = math.projectDay(weekEvents, day, zone);
    const startHour = Math.min(
      8,
      ...events.map((event) => Math.floor(event.from / 60)),
    );
    const endHour = Math.min(
      24,
      Math.max(21, ...events.map((event) => Math.ceil(event.to / 60))),
    );
    const px = 48,
      canvas = node("div", null, "wp-time-canvas");
    canvas.style.height = `${(endHour - startHour) * px}px`;
    for (let hour = startHour; hour <= endHour; hour++) {
      const line = node("div", null, "wp-hour");
      line.style.top = `${(hour - startHour) * px}px`;
      line.append(node("span", `${String(hour).padStart(2, "0")}:00`));
      canvas.append(line);
    }
    const detail = node("aside", null, "wp-day-detail plan-item");
    const formatTime = (iso) =>
      new Intl.DateTimeFormat("vi-VN", {
        timeZone: zone,
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23",
      }).format(new Date(iso));
    const footer = node("div", null, "wp-review-footer");
    const selectedCount = node("span", null, "small muted");
    const accept = button("", () => confirmPlan(false), "primary");
    accept.id = "wp-confirm";
    function updateSelection() {
      const count = remaining.filter((item) =>
        state.planSelection.has(item.id),
      ).length;
      selectedCount.replaceChildren(
        node("span", `Đã chọn ${count} hoạt động`),
        node("span", ` · ${zone}`, "wp-selection-zone"),
      );
      accept.textContent = `Thêm ${count} hoạt động vào lịch`;
      accept.disabled = count === 0;
      for (const card of target.querySelectorAll("[data-proposal]")) {
        const selected = state.planSelection.has(card.dataset.proposal);
        card.classList.toggle("is-skipped", !selected);
        card.setAttribute("aria-description", selected ? "Đã chọn" : "Chưa chọn");
      }
    }
    const showDetail = (event) => {
      const old = detail.querySelector(".draft-editor");
      if (old && !discardForm(old.id)) return false;
      if (old) {
        clearDirty(old);
        guardedForms.delete(old.id);
      }
      state.planSelectedItem = event.id;
      for (const block of canvas.querySelectorAll(".wp-time-event")) {
        block.setAttribute(
          "aria-pressed",
          String(block.dataset.timelineEventId === event.id),
        );
      }
      detail.replaceChildren(
        node(
          "span",
          event.kind === "busy" ? "Chỉ dùng để tránh trùng giờ trong bản nháp này" :
          event.existing || event.item?.accepted
            ? "Đã có trong lịch"
            : "Đề xuất mới",
          "small muted",
        ),
        node("h3", event.title),
        node("p", `${shortDay(math.parts(event.startAt, zone).date)} · ${formatTime(event.startAt)} – ${formatTime(event.endAt)}`),
      );
      if (event.item) {
        const item = event.item;
        if (item.summary) detail.append(node("p", item.summary));
        detail.append(humanContent(item.kind, item.payload));
        if (canAccept && !item.accepted) {
          const label = node("label", null, "check"),
            check = node("input");
          check.type = "checkbox";
          check.name = "plan-item";
          check.value = item.id;
          check.checked = state.planSelection.has(item.id);
          check.addEventListener("change", () => {
            if (check.checked) state.planSelection.add(item.id);
            else state.planSelection.delete(item.id);
            updateSelection();
          });
          label.append(check, node("span", "Thêm hoạt động này vào lịch"));
          detail.append(
            label,
            button(
              "Chỉnh mục đề xuất",
              (click) =>
                run("weekplan-message", click.currentTarget, () =>
                  openItemEditor(plan, item, detail),
                ),
              "secondary",
            ),
          );
        }
        if (item.accepted) {
          const refs = node("div", null, "resource-links");
          for (const ref of item.createdResources || []) {
            const label = ref.resourceUri.includes("/events/")
              ? "Lịch công việc"
              : ref.resourceUri.includes("/tasks/")
                ? "Công việc"
                : labels[ref.kind];
            refs.append(
              button(
                `Xem ${label}`,
                () =>
                  run("weekplan-message", null, () =>
                    showPlanResource(ref, detail),
                  ),
                "secondary",
              ),
            );
          }
          detail.append(refs);
        }
      }
      detail.append(
        button(
          "← Timeline trong ngày",
          () =>
            sheet.open
              ? closeDetail()
              : panel.scrollIntoView({ block: "start" }),
          "secondary wp-back-to-day",
        ),
      );
      return true;
    };
    const inspectEvent = (event) => {
      if (showDetail(event) === false) return;
      if (state.planByShift || window.matchMedia("(max-width: 760px)").matches) {
        sheet.append(detail);
        if (!sheet.open) sheet.showModal();
      } else if (window.matchMedia("(max-width: 820px)").matches) {
        detail.scrollIntoView({ block: "start" });
      }
    };
    for (const event of events) {
      const block = button(
        "",
        () => inspectEvent(event),
        `wp-time-event${event.existing || event.item?.accepted ? " is-existing" : ""}`,
      );
      if (event.item) block.dataset.planItemId = event.item.id;
      block.dataset.timelineEventId = event.id;
      if (event.to - event.from < 45) block.classList.add("is-short");
      block.dataset.planDayGroup = day;
      block.style.top = `${(event.from / 60 - startHour) * px + 1}px`;
      block.style.height = `${Math.max(5, ((event.to - event.from) / 60) * px - 2)}px`;
      block.style.left = `calc(${(event.column / event.columns) * 100}% + 6px)`;
      block.style.width = `calc(${100 / event.columns}% - 9px)`;
      block.setAttribute(
        "aria-label",
        `${event.title}, ${formatTime(event.startAt)} – ${formatTime(event.endAt)}, ${event.existing || event.item?.accepted ? "đã có" : "đề xuất"}`,
      );
      block.append(
        node("strong", event.title),
        node(
          "span",
          `${formatTime(event.startAt)} – ${formatTime(event.endAt)}`,
        ),
      );
      canvas.append(block);
    }
    const viewport = node("div", null, "wp-time-viewport");
    viewport.append(canvas);
    panel.append(viewport);
    const sheet = node("dialog", null, "wp-detail-sheet");
    sheet.setAttribute("aria-label", "Chi tiết hoạt động");
    function closeDetail() {
      const editor = detail.querySelector(".draft-editor");
      if (editor && !discardForm(editor.id)) return;
      if (editor) {
        clearDirty(editor);
        guardedForms.delete(editor.id);
        editor.remove();
      }
      sheet.close();
    }
    const sheetHead = node("div", null, "wp-sheet-heading");
    sheetHead.append(
      node("strong", "Chi tiết hoạt động"),
      button("Đóng", closeDetail, "secondary"),
    );
    sheet.append(sheetHead);
    sheet.addEventListener("cancel", (event) => {
      event.preventDefault();
      closeDetail();
    });
    sheet.addEventListener("close", () => grid.append(detail));
    if (!events.length) {
      viewport.hidden = true;
      panel.append(node("p", "Chưa có hoạt động trong ngày này.", "empty"));
    } else {
      // A readable list also exposes short or overlapping blocks without tiny hit targets.
      const list = node("details", null, "wp-day-activities");
      list.open = !window.matchMedia("(max-width: 760px)").matches;
      list.append(node("summary", "Xem dạng danh sách"));
      const entries = node("div", null, "wp-activity-list");
      for (const event of events)
        entries.append(
          button(
            `${formatTime(event.startAt)} · ${event.title}`,
            () => inspectEvent(event),
            "secondary",
          ),
        );
      list.append(entries);
      panel.append(list);
      showDetail(
        events.find((event) => event.id === state.planSelectedItem) ||
          events.find((event) => event.item && !event.item.accepted) ||
          events[0],
      );
    }
    if (state.planByShift) {
      grid.hidden = true;
      modes.append(node("span", "✦ Đề xuất", "shift-key"));
      target.append(shiftBoard({
        days, events: weekEvents, zone,
        onDay: (date) => switchView(false, date),
        onOpen: (event, trigger, date) => {
          state.planDayFilter = date;
          inspectEvent(event);
        },
      }));
    }
    grid.append(panel, detail);
    target.append(grid, sheet);
    updateSelection();
    footer.append(selectedCount);
    if (canAccept) footer.append(accept);
    const actions = node("details", null, "wp-more-actions");
    actions.append(node("summary", "Thao tác khác"));
    if (plan.rationale) actions.append(node("p", plan.rationale, "small muted"));
    actions.append(
      button(
        "Tải lại kế hoạch",
        () => run("weekplan-message", null, () => readPlan(plan.id)),
        "secondary",
      ),
    );
    if (canAccept) {
      const reject = button(
        "Từ chối phần còn lại",
        () => run("weekplan-message", null, () => rejectPlan(plan.id)),
        "danger",
      );
      reject.id = "reject-plan";
      actions.append(reject);
    }
    target.append(actions, footer);
    requestAnimationFrame(() => fitPlanTimeline(true));
  }

  function renderLegacyPlan(plan) {
    const target = $("plan-detail");
    for (const form of target.querySelectorAll(".draft-editor")) {
      clearDirty(form);
      guardedForms.delete(form.id);
    }
    target.replaceChildren();
    const canAccept = ["draft", "partially_accepted"].includes(plan.status);
    const sortedItems = [...plan.items].sort((a, b) =>
      a.startAt.localeCompare(b.startAt),
    );
    const uniqueDays = [...new Set(sortedItems.map((item) => item.dayDate))];
    if (!uniqueDays.includes(state.planDayFilter)) state.planDayFilter = "all";
    const showGrid = state.planView === "grid" && uniqueDays.length >= 2;

    const toolbar = node("div", null, "plan-toolbar");
    const left = node("div", null, "plan-toolbar-left");
    left.append(
      node("h3", `Tuần ${plan.weekStart}`),
      node(
        "span",
        `${plan.items.length} mục · ${labels[plan.status] || plan.status}`,
        "plan-meta-mono",
      ),
    );
    const right = node("div", null, "plan-toolbar-right");
    if (uniqueDays.length >= 2) {
      const switcher = node("div", null, "segmented plan-view-switch");
      switcher.setAttribute("aria-label", "Chế độ hiển thị lịch tuần");
      const gridBtn = button(
        "Lưới giờ",
        () => {
          state.planView = "grid";
          renderPlan(plan);
        },
        "",
      );
      gridBtn.setAttribute("aria-pressed", String(showGrid));
      const listBtn = button(
        "Danh sách",
        () => {
          state.planView = "list";
          renderPlan(plan);
        },
        "",
      );
      listBtn.setAttribute("aria-pressed", String(!showGrid));
      switcher.append(gridBtn, listBtn);
      right.append(switcher);
    }
    right.append(
      button("Làm mới kế hoạch", (event) =>
        run("weekplan-message", event.currentTarget, () => readPlan(plan.id)),
      ),
    );
    if (canAccept) {
      right.append(
        button("Thêm các mục đã chọn", () => confirmPlan(false), "secondary"),
        button("Thêm tất cả vào lịch", () => confirmPlan(true), "primary"),
      );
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
        "danger",
      );
      reject.id = "reject-plan";
      right.append(reject);
    }
    toolbar.append(left, right);
    target.append(toolbar);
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

    const buildItemExtras = (item, block, compact) => {
      if (item.summary) block.append(node("p", item.summary));
      const details = node("details", null, "plan-details");
      details.append(
        node("summary", "Nội dung đề xuất"),
        humanContent(item.kind, item.payload),
      );
      block.append(details);
      if (canAccept && !item.accepted) {
        block.append(
          button(
            "Chỉnh mục đề xuất",
            (click) =>
              run("weekplan-message", click.currentTarget, () =>
                openItemEditor(plan, item, block),
              ),
            compact ? "secondary tt-edit-btn" : "secondary",
          ),
        );
      }
      if (item.accepted) {
        if (!compact)
          block.append(node("p", "Đã thêm vào lịch", "pill is-done"));
        const refs = node("div", null, "resource-links");
        for (const ref of item.createdResources || []) {
          const refLabel = ref.resourceUri.includes("/events/")
            ? "Lịch công việc"
            : ref.resourceUri.includes("/tasks/")
              ? "Công việc"
              : labels[ref.kind];
          refs.append(
            button(`Xem ${refLabel}`, (event) =>
              run("weekplan-message", event.currentTarget, () =>
                showPlanResource(ref, block),
              ),
            ),
          );
        }
        block.append(refs);
      }
    };

    if (uniqueDays.length > 1) {
      const filterBar = node("div", null, "day-filter-bar");
      filterBar.setAttribute("role", "group");
      filterBar.setAttribute("aria-label", "Lọc theo ngày trong tuần");
      const allBtn = button("Tất cả", () => {
        state.planDayFilter = "all";
        renderPlan(plan);
      });
      allBtn.dataset.planDayBtn = "all";
      allBtn.setAttribute(
        "aria-pressed",
        String(state.planDayFilter === "all"),
      );
      filterBar.append(allBtn);
      for (const day of uniqueDays) {
        const shortLabel = new Intl.DateTimeFormat("vi-VN", {
          weekday: "short",
          day: "2-digit",
          month: "2-digit",
          timeZone: "UTC",
        }).format(new Date(day + "T12:00:00Z"));
        const dayBtn = button(shortLabel, () => {
          state.planDayFilter = day;
          renderPlan(plan);
        });
        dayBtn.dataset.planDayBtn = day;
        dayBtn.setAttribute(
          "aria-pressed",
          String(state.planDayFilter === day),
        );
        filterBar.append(dayBtn);
      }
      target.append(filterBar);
    }

    const visibleDays =
      state.planDayFilter === "all"
        ? uniqueDays
        : uniqueDays.filter((d) => d === state.planDayFilter);
    const visibleItems = sortedItems.filter((item) =>
      visibleDays.includes(item.dayDate),
    );

    if (showGrid && visibleItems.length) {
      const pxPerHour = 64;
      const hours = visibleItems.flatMap((item) => {
        const s = new Date(item.startAt);
        const e = new Date(item.endAt);
        return [
          s.getHours() + s.getMinutes() / 60,
          e.getHours() + e.getMinutes() / 60,
        ];
      });
      const minHour = Math.max(5, Math.min(7, Math.floor(Math.min(...hours))));
      const maxHour = Math.min(23, Math.max(21, Math.ceil(Math.max(...hours))));
      const baseHeight = (maxHour - minHour + 1) * pxPerHour;

      const scroll = node("div", null, "timetable-scroll");
      const grid = node("div", null, "timetable-grid");
      grid.style.setProperty("--tt-days", String(visibleDays.length));
      grid.append(node("div", null, "tt-corner"));

      for (const day of visibleDays) {
        const dt = new Date(day + "T12:00:00Z");
        const wk = new Intl.DateTimeFormat("vi-VN", {
          weekday: "short",
          timeZone: "UTC",
        }).format(dt);
        const dm = new Intl.DateTimeFormat("vi-VN", {
          day: "2-digit",
          month: "2-digit",
          timeZone: "UTC",
        }).format(dt);
        const headCell = node("div", null, "tt-day-head");
        headCell.append(document.createTextNode(wk), node("span", dm));
        grid.append(headCell);
      }

      const body = node("div", null, "tt-body");
      const axis = node("div", null, "tt-axis");
      const lanes = [];
      let tallestLane = baseHeight;

      for (const day of visibleDays) {
        const lane = node("div", null, "tt-lane");
        const dayItems = visibleItems.filter((i) => i.dayDate === day);
        let prevBottom = 0;
        for (const item of dayItems) {
          const s = new Date(item.startAt);
          const e = new Date(item.endAt);
          const startHr = s.getHours() + s.getMinutes() / 60;
          const endHr = Math.max(
            startHr + 0.75,
            e.getHours() + e.getMinutes() / 60,
          );
          const idealTop = Math.max(4, (startHr - minHour) * pxPerHour + 4);
          const topPx = Math.max(idealTop, prevBottom + 8);
          const estHeight = Math.max(
            96,
            Math.round((endHr - startHr) * pxPerHour) - 6,
          );
          prevBottom = topPx + estHeight;
          tallestLane = Math.max(tallestLane, prevBottom + 16);

          const block = node(
            "article",
            null,
            `plan-item tt-block${item.accepted ? " is-accepted" : ""}`,
          );
          block.dataset.planItemId = item.id;
          block.dataset.planDayGroup = item.dayDate;
          block.style.top = `${topPx}px`;
          block.style.minHeight = `${estHeight}px`;

          const topRow = node("div", null, "tt-block-top");
          topRow.append(node("strong", item.title, "tt-block-title"));
          if (canAccept && !item.accepted) {
            const label = node("label", null, "plan-selection");
            const check = node("input");
            check.type = "checkbox";
            check.name = "plan-item";
            check.value = item.id;
            label.append(check, node("span", `Chọn ${item.title}`));
            topRow.append(label);
          }
          const metaRow = node("div", null, "tt-block-meta");
          metaRow.append(
            node(
              "span",
              `${shortTime(item.startAt)}–${shortTime(item.endAt)}`,
              "tt-time",
            ),
            node("span", labels[item.kind] || item.kind, "tt-kind"),
          );
          block.append(topRow, metaRow);
          buildItemExtras(item, block, true);
          lane.append(block);
        }
        lanes.push(lane);
      }

      axis.style.height = `${tallestLane}px`;
      for (let h = minHour; h <= maxHour; h++) {
        const lbl = node(
          "span",
          `${String(h).padStart(2, "0")}:00`,
          "tt-hour-label",
        );
        lbl.style.top = `${(h - minHour) * pxPerHour}px`;
        axis.append(lbl);
      }
      body.append(axis);
      for (const lane of lanes) {
        lane.style.height = `${tallestLane}px`;
        body.append(lane);
      }

      const now = new Date();
      const nowHr = now.getHours() + now.getMinutes() / 60;
      if (nowHr >= minHour && nowHr <= maxHour) {
        const nowLine = node("div", null, "tt-now-line");
        nowLine.style.top = `${(nowHr - minHour) * pxPerHour}px`;
        body.append(nowLine);
      }

      grid.append(body);
      scroll.append(grid);
      target.append(scroll);
    } else {
      let previousDay;
      for (const item of visibleItems) {
        if (previousDay !== item.dayDate) {
          const heading = node(
            "h3",
            new Intl.DateTimeFormat("vi-VN", {
              weekday: "long",
              day: "2-digit",
              month: "2-digit",
              timeZone: "UTC",
            }).format(new Date(item.dayDate + "T12:00:00Z")),
            "below",
          );
          heading.dataset.planDayGroup = item.dayDate;
          target.append(heading);
          previousDay = item.dayDate;
        }
        const block = node("article", null, "plan-item");
        block.dataset.planItemId = item.id;
        block.dataset.planDayGroup = item.dayDate;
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
          node("p", `${when(item.startAt)} → ${when(item.endAt)}`, "mono-num"),
          node("strong", item.title),
        );
        buildItemExtras(item, block, false);
        target.append(block);
      }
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

  // Phones opening the LAN HTTP URL may have getRandomValues but no randomUUID.
  function requestKey() {
    return Array.from(crypto.getRandomValues(new Uint8Array(16)),
      (byte) => byte.toString(16).padStart(2, "0")).join("");
  }
  function confirmPlan(acceptAll) {
    run("weekplan-message", $("plan-detail"), async () => {
      const plan = state.plan;
      const ids = plan.items
        .filter((item) => !item.accepted && state.planSelection.has(item.id))
        .map((item) => item.id);
      if (!acceptAll && !ids.length)
        throw new Error("Hãy chọn ít nhất một mục.");
      const body = acceptAll
        ? { acceptAll: true }
        : { acceptAll: false, itemIds: ids };
      const newlyAccepted = new Set(
        acceptAll
          ? plan.items.filter((item) => !item.accepted).map((item) => item.id)
          : ids,
      );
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
          key: requestKey(),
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
      state.lastAcceptedDay = plan.items.find((item) => newlyAccepted.has(item.id))?.dayDate;
      $("wp-success-count").textContent =
        `Đã thêm ${result.data.acceptedCount} hoạt động vào lịch.`;
      $("wp-success-items").replaceChildren(
        ...state.plan.items
          .filter((item) => item.accepted && newlyAccepted.has(item.id))
          .map((item) => node("p", `${item.title} · ${when(item.startAt)}`)),
      );
      setWeekPlanStep("success");
      message("weekplan-message");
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
    fillOptions("weekly-routine", [], "Luân phiên theo nhóm cơ");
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
    const wrap = node("div", null, "picker-field");
    const label = node("label", "Bài tập");
    label.append(select);
    wrap.append(pickerSearch(select, "exercise"), label);
    row.append(wrap);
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
    const wrap = node("div", null, "picker-field");
    const label = node("label", "Thực phẩm");
    label.append(select);
    wrap.append(pickerSearch(select, "food"), label);
    row.append(
      wrap,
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
    activateSubTab("fitness-routines");
    $("routine-editor").open = true;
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
    activateSubTab("nutrition-templates");
    $("template-editor").open = true;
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
    state.routinesCache = data.items || [];
    const quickWrap = $("fitness-routines-quick");
    if (quickWrap) {
      if (state.routinesCache.length) {
        quickWrap.hidden = false;
        quickWrap.replaceChildren(
          ...state.routinesCache.slice(0, 6).map((r) => {
            const tile = node("button", null, "routine-quick-card");
            tile.type = "button";
            tile.append(
              node("strong", r.title),
              node(
                "span",
                `${r.estimatedDurationMinutes} phút · ${r.exercises.length} bài · Bấm để tập`,
              ),
            );
            tile.addEventListener("click", (ev) =>
              run("fitness-message", ev.currentTarget, () =>
                startQuickSession(r.title),
              ),
            );
            return tile;
          }),
        );
      } else {
        quickWrap.hidden = true;
        quickWrap.replaceChildren();
      }
    }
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
    state.templatesCache = data.items || [];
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
              activateSubTab("nutrition-today");
              openMealSheet(latest.mealType, "detail");
              message(
                "nutrition-message",
                "Đã điền từ mẫu. Kiểm lại khẩu phần rồi lưu.",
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
  function renderDaySummary() {
    const data = state.lastSummary;
    if (!data) return;
    const target = state.nutritionTarget;
    const kcalGoal = data.targetCaloriesKcal;
    const actualKcal = Number(data.totalCaloriesKcal || 0);
    const kcalRatio = kcalGoal ? actualKcal / kcalGoal : 0;
    const svgNS = "http://www.w3.org/2000/svg";

    const deck = node("div", null, `nutrition-overview-grid${kcalGoal ? " has-goal" : ""}`);
    const ringWrap = node("div", null, "kcal-donut-wrap");
    const svg = document.createElementNS(svgNS, "svg");
    svg.setAttribute("class", "kcal-donut-svg");
    svg.setAttribute("viewBox", "0 0 132 132");
    svg.setAttribute("aria-hidden", "true");
    const radius = 54;
    const circ = 2 * Math.PI * radius;
    const track = document.createElementNS(svgNS, "circle");
    track.setAttribute("class", "kcal-donut-track");
    track.setAttribute("cx", "66");
    track.setAttribute("cy", "66");
    track.setAttribute("r", String(radius));
    const fill = document.createElementNS(svgNS, "circle");
    fill.setAttribute(
      "class",
      `kcal-donut-fill${kcalRatio > 1 ? " is-over" : ""}`,
    );
    fill.setAttribute("cx", "66");
    fill.setAttribute("cy", "66");
    fill.setAttribute("r", String(radius));
    fill.setAttribute("stroke-dasharray", circ.toFixed(2));
    fill.setAttribute(
      "stroke-dashoffset",
      (circ * (1 - Math.min(1, Math.max(0, kcalRatio)))).toFixed(2),
    );
    svg.append(track);
    if (kcalGoal && actualKcal > 0) svg.append(fill);
    const center = node("div", null, "kcal-ring-center");
    center.append(
      node("strong", `${num(actualKcal)}`, "kcal-ring-value"),
      node(
        "span",
        kcalGoal ? `/ ${num(kcalGoal)} kcal` : "kcal",
        "kcal-ring-sub",
      ),
    );
    ringWrap.append(svg, center);

    const rightCol = node("div", null, "macro-progress-list");
    const head = node("div", null, "macro-summary-head");
    head.append(
      node(
        "strong",
        kcalGoal
          ? `${num(actualKcal)} kcal / ${num(kcalGoal)} kcal`
          : `${num(actualKcal)} kcal`,
        "mono-num",
      ),
      node("span", kcalGoal ? calorieBalance(actualKcal, kcalGoal) : "Chưa có mục tiêu", "small muted"),
      node("span", `${data.mealCount} bữa đã ghi`, "small muted"),
    );
    rightCol.append(head);

    const rows = [
      ["Đạm", data.totalProteinG, target?.proteinG || 0, "g", "is-protein"],
      ["Tinh bột", data.totalCarbsG, target?.carbsG || 0, "g", "is-carbs"],
      ["Chất béo", data.totalFatG, target?.fatG || 0, "g", "is-fat"],
    ];
    for (const [labelText, actual, goal, unit, colorClass] of rows) {
      const col = node("div", null, "macro-bar");
      const rowHead = node("div", null, "macro-bar-head");
      rowHead.append(
        node("span", labelText),
        node(
          "span",
          kcalGoal && goal > 0
            ? `${num(actual)} / ${num(goal)} ${unit}`
            : `${num(actual)} ${unit}`,
          "mono-num",
        ),
      );
      col.append(rowHead);
      if (kcalGoal && goal > 0) {
        const trackBar = node("div", null, "macro-thick-track");
        const fillBar = node("div", null, `macro-thick-fill ${colorClass}`);
        fillBar.style.width = `${Math.min(100, Math.max(0, actual / goal * 100))}%`;
        trackBar.append(fillBar);
        col.append(trackBar);
      }
      rightCol.append(col);
    }

    deck.append(ringWrap, rightCol);
    const items = [deck];
    if (!kcalGoal) {
      const prompt = node("div", null, "actions below-sm nutrition-goal-action");
      prompt.append(
        button("Đặt mục tiêu ngày", () => {
          activateSubTab("nutrition-profile");
          $("profile-panel").open = true;
          $("profile-panel").scrollIntoView({ block: "center" });
          field($("profile-form"), "age").focus();
        }),
      );
      items.push(prompt);
    }
    $("daily-summary").replaceChildren(...items);
  }
  async function loadDaySummary() {
    const request = ++state.daySummaryRequest;
    const date = $("summary-date").value;
    if (!date) return;
    const { data } = await api(`/nutrition-summary?date=${date}`);
    if (request !== state.daySummaryRequest || $("summary-date").value !== date) return;
    state.lastSummary = data;
    renderDaySummary();
  }
  function setNutritionDay(date) {
    state.mealsRequest++;
    state.daySummaryRequest++;
    state.mealPage = 1;
    state.lastSummary = null;
    $("summary-date").value = date;
    $("meal-pagination").replaceChildren();
    document.querySelectorAll("#quick-meal-actions button").forEach((button) => {
      button.disabled = !date;
    });
    if (date) {
      loading("daily-summary");
      loading("meal-list");
    } else {
      empty("daily-summary", "Chọn ngày để xem dinh dưỡng.");
      empty("meal-list", "Chọn ngày để xem nhật ký.");
    }
  }
  $("summary-date").addEventListener("change", () => {
    setNutritionDay($("summary-date").value);
    run("nutrition-message", null, () => loadTogether([loadDaySummary, loadMeals]));
  });
  document.querySelectorAll("[data-quick-meal]").forEach((button) =>
    button.addEventListener("click", () => openMealSheet(button.dataset.quickMeal)),
  );
  async function loadWeeklyChoices() {
    const r = await api("/workout-routines?page=1&size=100"),
      m = await api("/meal-templates?page=1&size=100");
    fillOptions("weekly-routine", r.data.items, "Luân phiên theo nhóm cơ");
    $("weekly-routine").disabled = false;
    fillOptions("weekly-templates", m.data.items);
  }
  function stopRestTimer() {
    clearInterval(restTimerInterval);
    restTimerInterval = null;
    restTimerRemaining = 0;
    restTimerTotal = 0;
    const display = $("rest-timer-display");
    if (display) {
      display.textContent = "";
      display.classList.remove("is-done");
    }
    const svg = $("rest-ring-svg");
    if (svg) svg.hidden = true;
    const ring = $("rest-ring-fill");
    if (ring) {
      ring.classList.remove("is-done");
      ring.setAttribute("stroke-dashoffset", "0");
    }
    const stopBtn = $("rest-timer-stop");
    if (stopBtn) stopBtn.hidden = true;
  }
  function startRestTimer(seconds) {
    stopRestTimer();
    restTimerTotal = seconds;
    restTimerRemaining = seconds;
    const display = $("rest-timer-display");
    const stopBtn = $("rest-timer-stop");
    const svg = $("rest-ring-svg");
    const ring = $("rest-ring-fill");
    const circ = 2 * Math.PI * 13;
    stopBtn.hidden = false;
    if (svg) svg.hidden = false;
    const renderTick = () => {
      if (restTimerRemaining <= 0) {
        clearInterval(restTimerInterval);
        restTimerInterval = null;
        display.textContent = "Hết nghỉ!";
        display.classList.add("is-done");
        if (ring) {
          ring.classList.add("is-done");
          ring.setAttribute("stroke-dashoffset", "0");
        }
        return;
      }
      const mins = Math.floor(restTimerRemaining / 60);
      const secs = String(restTimerRemaining % 60).padStart(2, "0");
      display.textContent = `${mins}:${secs}`;
      if (ring && restTimerTotal > 0) {
        const offset = circ * (1 - restTimerRemaining / restTimerTotal);
        ring.setAttribute("stroke-dashoffset", offset.toFixed(2));
      }
    };
    renderTick();
    restTimerInterval = setInterval(() => {
      restTimerRemaining--;
      renderTick();
    }, 1000);
  }
  document
    .querySelectorAll("[data-rest-seconds]")
    .forEach((btn) =>
      btn.addEventListener("click", () =>
        startRestTimer(Number(btn.dataset.restSeconds)),
      ),
    );
  $("rest-timer-stop").addEventListener("click", stopRestTimer);
  const setStatFields = ["reps", "weightKg", "rpe"];
  function setInputsMatch(form, set) {
    return setStatFields.every((name) => {
      const input = value(form, name);
      return set[name] == null ? input === "" : input !== "" && Number(input) === set[name];
    });
  }
  const previousSetButton = button("Dùng thông số lần gần nhất", (click) =>
    run("fitness-message", click.currentTarget, async () => {
      const form = $("set-form");
      const id = value(form, "exerciseId");
      if (!id) return;
      const sessionId = state.session?.id;
      const item = repeatableSet() || (await api(`/exercises/${id}/last-set`)).data.item;
      if (state.session?.id !== sessionId || value(form, "exerciseId") !== id) return;
      if (!item) throw new Error("Chưa có hiệp đã ghi cho bài này.");
      for (const name of setStatFields)
        field(form, name).value = item[name] ?? "";
      markDirty(form);
      updateRepeatSet();
      if (previousSetButton.hidden) field(form, "weightKg").focus();
      message(
        "fitness-message",
        "Đã điền thông số cũ. Sửa theo hiệp vừa thực hiện rồi lưu.",
      );
    }),
  );
  function repeatableSet() {
    if (state.setEdit || state.session?.status !== "in_progress") return null;
    const last = state.session.sets.at(-1);
    return last?.exerciseId === $("set-exercise").value ? last : null;
  }
  function updateRepeatSet() {
    const last = repeatableSet();
    duplicateLastSetButton.hidden = !last;
    previousSetButton.hidden = Boolean(last && setInputsMatch($("set-form"), last));
    if (last)
      duplicateLastSetButton.textContent = `Lặp hiệp · ${num(last.weightKg)} kg × ${num(last.reps)}`;
  }
  const duplicateLastSetButton = button("Lặp hiệp", () => {
    const last = repeatableSet();
    const form = $("set-form");
    if (!last || busy.has(form)) return;
    if (!setInputsMatch(form, last) && !discardForm("set-form")) return;
    for (const name of setStatFields)
      field(form, name).value = last[name] ?? "";
    form.requestSubmit($("set-submit"));
  });
  duplicateLastSetButton.hidden = true;
  $("set-assist-bar").append(duplicateLastSetButton, previousSetButton);
  $("set-form").addEventListener("input", (event) => {
    if (setStatFields.includes(event.target.name)) updateRepeatSet();
  });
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
    } else if (item.kind === "workout" && isRun(payload)) {
      form.append(node("p", "Thời lượng chạy tính theo giờ bắt đầu và kết thúc.", "small muted"));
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
            exercises: isRun(payload) ? payload.exercises : [...form.querySelectorAll("[data-exercise-editor]")].map(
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
  document.querySelectorAll("[data-rescue-window]").forEach((btn) =>
    btn.addEventListener("click", () => {
      const base = new Date();
      const start = new Date(base);
      const end = new Date(base);
      if (btn.dataset.rescueWindow === "tonight") {
        start.setHours(19, 0, 0, 0);
        end.setHours(21, 0, 0, 0);
      } else {
        start.setDate(start.getDate() + 1);
        end.setDate(end.getDate() + 1);
        start.setHours(7, 0, 0, 0);
        end.setHours(9, 0, 0, 0);
      }
      availabilityRow(localInput(start), localInput(end));
      markDirty($("rescue-form"));
    }),
  );
  document.querySelectorAll("[data-rescue-preset]").forEach((btn) =>
    btn.addEventListener("click", () => {
      const form = $("rescue-form");
      const preset = btn.dataset.rescuePreset;
      const flags = {
        "short-workout": ["allowMoveWorkout", "allowShortWorkout"],
        "move-next-day": ["allowMoveWorkout", "allowMoveMeal", "allowNextDay"],
        "quick-meal": ["allowMoveMeal", "allowReplaceMeal"],
      }[preset];
      if (!flags) return;
      for (const name of flags) field(form, name).checked = true;
      markDirty(form);
    }),
  );
  $("wp-mode-ai").addEventListener("click", () => setWeekPlanMode("ai"));
  $("wp-mode-template").addEventListener("click", () =>
    setWeekPlanMode("template"),
  );
  document.querySelectorAll("[data-prompt-chip]").forEach((btn) =>
    btn.addEventListener("click", () => {
      const box = field($("ai-plan-form"), "requestText");
      const snippet = btn.dataset.promptChip;
      if (!box || !snippet) return;
      const current = box.value.trim();
      if (!current.toLowerCase().includes(snippet.toLowerCase())) {
        box.value = current
          ? `${current}, ${snippet}`
          : `Sắp cho tôi ${snippet}`;
      }
      box.focus();
    }),
  );
  document.querySelectorAll("[data-subtab]").forEach((btn) =>
    btn.addEventListener("click", () => {
      const target = btn.dataset.subtab;
      activateSubTab(target);
      if (target === "planner-shifts") refreshShiftWeek();
      if (target === "planner-today") refreshSelectedDay();
      if (target === "nutrition-profile") $("profile-panel").open = true;
      if (target === "planner-rescue") $("rescue-panel").open = true;
    }),
  );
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
                  key: requestKey(),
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
    $(id).addEventListener("click", () => {
      setAvatarMenu(false);
      showDataInfo();
    });
  $("close-data-info").addEventListener("click", () => $("data-info").close());
  $("avatar-trigger").addEventListener("click", (event) => {
    event.stopPropagation();
    setAvatarMenu($("avatar-dropdown").hidden);
  });
  $("menu-guide").addEventListener("click", () => {
    setAvatarMenu(false);
    $("open-guide").click();
  });
  document.addEventListener("click", (event) => {
    if (
      !$("avatar-dropdown").hidden &&
      !event.target.closest("#account")
    ) {
      setAvatarMenu(false);
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !$("avatar-dropdown").hidden) {
      setAvatarMenu(false);
      $("avatar-trigger").focus();
    }
  });
  document.querySelectorAll("[data-close-sheet]").forEach((btn) =>
    btn.addEventListener("click", () => closeSheet(btn.dataset.closeSheet)),
  );
  document.querySelectorAll("dialog.bottom-sheet").forEach((dlg) =>
    dlg.addEventListener("click", (event) => {
      if (event.target === dlg) dlg.close();
    }),
  );
  $("today-nutrition-card").addEventListener("click", () => {
    const date = $("timeline-date").value;
    if (!date) return;
    setNutritionDay(date);
    activateSubTab("nutrition-today");
    openPage("nutrition");
  });
  $("today-workout-start").addEventListener("click", (event) =>
    run("global-message", event.currentTarget, async () => {
      const workout = state.todayWorkout;
      activateSubTab("fitness-sessions");
      await openPage("fitness");
      if (workout) await loadSession(workout.id, true);
      else openSessionCreateSheet();
    }),
  );
  $("meal-tab-quick").addEventListener("click", () => {
    setMealSheetTab("quick");
    renderQuickFoodList();
  });
  $("meal-tab-templates").addEventListener("click", () => {
    setMealSheetTab("templates");
    renderQuickTemplateList();
  });
  $("meal-tab-detail").addEventListener("click", () => {
    if (!state.mealEdit && !state.plannedMeal && !dirtyForms.has("meal-form")) {
      const form = $("meal-form");
      const day = $("summary-date").value;
      if (!day) return;
      field(form, "mealType").value = state.quickMealType;
      field(form, "loggedAt").value = localInput(nutritionTime(day, state.quickMealType));
      state.mealFormDefaults = {
        loggedAt: value(form, "loggedAt"), mealType: value(form, "mealType"),
      };
    }
    setMealSheetTab("detail");
  });
  let quickFoodTimer;
  let quickFoodReq = 0;
  $("quick-food-search").addEventListener("input", () => {
    clearTimeout(quickFoodTimer);
    const req = ++quickFoodReq;
    const q = $("quick-food-search").value.trim();
    quickFoodTimer = setTimeout(async () => {
      if (!state.token) return;
      try {
        const { data } = await api(`/foods${query({ page: 1, size: 40, q })}`);
        if (req !== quickFoodReq) return;
        state.foods = mergeCatalog(state.foods, data.items);
        renderQuickFoodList(data.items);
      } catch {
        /* ignore cancelled/transient search errors */
      }
    }, 200);
  });
  configureAuth("login");
  setDefaults();
  restoreSession();
})();
