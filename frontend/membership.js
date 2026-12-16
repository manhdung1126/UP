(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const freeCamera = new Set(["squat", "pushup", "curl"]);
  const features = {
    camera: ["Mở rộng góc nhìn tập luyện", "Phân tích thêm các nhóm động tác và theo dõi tư thế ngay trong lúc tập."],
    video: ["Xem lại từng chuyển động", "Chọn video có sẵn để phân tích rep, biên độ và tư thế sau buổi tập."],
    ai: ["Thêm không gian cho kế hoạch của bạn", "Bạn đã dùng hết 2 lượt AI trải nghiệm trong tháng. Premium mở thêm lượt tạo lịch theo nhu cầu."],
    routines: ["Lưu thêm những buổi tập yêu thích", "Gói Free có 4 mẫu buổi tập. Premium giúp bạn xây thư viện tập luyện không giới hạn."],
    folders: ["Sắp xếp theo cách của bạn", "Gói Free có 1 Routine. Premium mở thêm Routine để chia lịch theo mục tiêu hoặc nhóm cơ."],
    meals: ["Thực đơn đa dạng, ghi chép nhẹ nhàng", "Gói Free có 3 bữa mẫu. Premium cho phép lưu thêm thực đơn để dùng lại mỗi ngày."],
    rescue: ["Linh hoạt khi kế hoạch thay đổi", "Mở thêm tùy chọn điều chỉnh buổi tập và bữa ăn với UP Premium."],
  };

  window.UPMembership = {
    create({ api }) {
      let account = null;
      let membership = null;
      let version = 0;
      let refreshPromise = null;
      let accountPage = 1;
      let accountSearch = "";
      let accountRequest = 0;
      let pricePeriod = "month";
      let restoreFocus = null;
      let usage = { routines: null, meals: null };

      document.body.insertAdjacentHTML("beforeend", `
        <dialog id="membership-dialog" class="membership-dialog" aria-labelledby="membership-title">
          <div class="mp-dialog-top"><span class="mp-wordmark">UP <span>MEMBERSHIP</span></span><button type="button" class="mp-close" data-mp-close aria-label="Đóng bảng so sánh gói">×</button></div>
          <div class="mp-hero"><span class="mp-eyebrow">MỘT NHỊP SỐNG. NHIỀU KHẢ NĂNG HƠN.</span><h2 id="membership-title">Dành thêm chỗ<br>cho <span>phiên bản tốt hơn.</span></h2><p>Mọi điều cơ bản luôn ở đây. Nâng cấp khi bạn muốn đi xa hơn.</p></div>
          <div class="mp-period" aria-label="Kỳ gói minh họa"><button type="button" data-mp-period="month" aria-pressed="true">Hàng tháng</button><button type="button" data-mp-period="year" aria-pressed="false">Hàng năm <span>Tiết kiệm 32%</span></button></div>
          <div class="mp-plan-grid">
            <article class="mp-plan mp-plan-free"><div class="mp-plan-heading"><h3>UP Free</h3><span id="mp-free-current" class="mp-current">Gói hiện tại</span></div><p>Những thói quen nhỏ, mỗi ngày.</p><div class="mp-price">0<span>đ</span><small>/ mãi mãi</small></div><ul class="mp-checklist"><li>Lịch, công việc và ghi chép không giới hạn</li><li>4 mẫu buổi tập · 1 Routine · 3 bữa mẫu</li><li>Camera: Squat, Push-up, Bicep Curl</li><li>2 lượt tạo kế hoạch AI trải nghiệm / tháng</li><li>Xem lại toàn bộ dữ liệu đã ghi</li></ul><button type="button" class="mp-free-cta" data-mp-close>Tiếp tục với Free</button></article>
            <article class="mp-plan mp-plan-pro"><div class="mp-pro-ribbon">THÊM CÔNG CỤ, THÊM CHỦ ĐỘNG</div><div class="mp-plan-heading"><h3><span aria-hidden="true">✦</span> UP Premium</h3><span id="mp-pro-current" class="mp-current" hidden>Đang sử dụng</span></div><p>Linh hoạt hơn cho mục tiêu của bạn.</p><div class="mp-price" id="mp-pro-price">49.000<span>đ</span><small>/ tháng</small></div><ul class="mp-checklist"><li>Mẫu buổi tập, Routine và bữa mẫu không giới hạn</li><li>Camera mở đủ các nhóm động tác hiện có</li><li>Phân tích video có sẵn, tối đa 60 giây</li><li>Mở rộng trải nghiệm tạo kế hoạch bằng AI</li><li>Thêm tùy chọn điều chỉnh lịch Rescue</li></ul><button type="button" class="mp-pro-cta" id="mp-upgrade">Mở trải nghiệm Premium <span aria-hidden="true">↗</span></button></article>
          </div>
          <div class="mp-usage"><div><span class="mp-eyebrow">KHÔNG GIAN CỦA BẠN</span><strong id="mp-account-label"></strong></div><div id="mp-usage-items" class="mp-usage-items"></div></div>
          <p id="mp-request-note" class="mp-request-note" role="status" hidden></p>
          <p class="mp-demo-note">Bản trình diễn môn học · Giá minh họa, không thu tiền. Premium được quản trị viên bật hoặc tắt cho từng tài khoản.</p>
        </dialog>
        <dialog id="premium-feature-dialog" class="mp-feature-dialog" aria-labelledby="mp-feature-title"><button type="button" class="mp-close" data-mp-close aria-label="Đóng thông tin tính năng">×</button><span class="mp-feature-icon" aria-hidden="true">✦</span><span class="mp-eyebrow">CÙNG UP PREMIUM</span><h2 id="mp-feature-title"></h2><p id="mp-feature-copy"></p><div class="mp-feature-preview"><span>✦ Camera mở rộng</span><span>↗ Lịch linh hoạt</span><span>∞ Mẫu không giới hạn</span></div><button type="button" class="mp-pro-cta" id="mp-see-plans">Khám phá quyền lợi Premium <span aria-hidden="true">→</span></button><button type="button" class="mp-text-button" data-mp-close>Để sau, tiếp tục với Free</button></dialog>
        <dialog id="membership-admin-dialog" class="membership-dialog mp-admin-dialog" aria-labelledby="mp-admin-title"><div class="mp-dialog-top"><span class="mp-wordmark">UP <span>QUẢN TRỊ</span></span><button type="button" class="mp-close" data-mp-close aria-label="Đóng quản lý tài khoản">×</button></div><div class="mp-admin-heading"><span class="mp-eyebrow">QUYỀN TRUY CẬP DEMO</span><h2 id="mp-admin-title">Đúng tài khoản.<br>Đúng trải nghiệm.</h2><p>Bật Premium để mở tính năng. Tắt để trở về gói Free.</p></div><form id="mp-account-search" class="mp-admin-search"><label class="sr-only" for="mp-search">Tìm tài khoản theo tên hoặc email</label><input id="mp-search" type="search" maxlength="254" placeholder="Tìm tên hoặc email tài khoản…"><button type="submit">Tìm kiếm</button></form><p id="mp-admin-status" role="status" class="mp-admin-status"></p><div id="mp-account-list" class="mp-account-list"></div><div class="mp-admin-pagination"><button type="button" id="mp-previous">← Trước</button><span id="mp-pagination-label"></span><button type="button" id="mp-next">Sau →</button></div><p class="mp-demo-note">Thay đổi được lưu theo tài khoản. Người dùng nhận gói mới khi quay lại tab hoặc tải lại trang.</p></dialog>
      `);

      const planButton = document.createElement("button");
      planButton.id = "membership-badge";
      planButton.type = "button";
      planButton.className = "mp-account-badge";
      planButton.hidden = true;
      planButton.setAttribute("aria-haspopup", "dialog");
      $("account").before(planButton);
      const menuButton = document.createElement("button");
      menuButton.type = "button";
      menuButton.setAttribute("role", "menuitem");
      menuButton.textContent = "Gói của tôi";
      $("logout").before(menuButton);
      const adminButton = document.createElement("button");
      adminButton.id = "membership-admin-open";
      adminButton.type = "button";
      adminButton.setAttribute("role", "menuitem");
      adminButton.textContent = "Quản lý tài khoản";
      adminButton.hidden = true;
      $("logout").before(adminButton);
      const banner = document.createElement("div");
      banner.id = "membership-banner";
      banner.className = "mp-banner";
      banner.hidden = true;
      banner.innerHTML = '<span class="mp-banner-icon" aria-hidden="true">✦</span><div><strong id="mp-banner-heading"></strong><p id="mp-banner-copy"></p></div><button type="button" id="mp-banner-open">Khám phá Premium <span aria-hidden="true">↗</span></button>';
      document.querySelector("#app-view .content").prepend(banner);

      function showDialog(id) {
        const dialog = $(id);
        if (dialog.open) return;
        restoreFocus = document.activeElement;
        $("avatar-dropdown").hidden = true;
        $("avatar-trigger").setAttribute("aria-expanded", "false");
        dialog.showModal();
      }
      function hideDialog(dialog) {
        dialog.close();
      }
      document.querySelectorAll("[data-mp-close]").forEach((button) => button.addEventListener("click", () => hideDialog(button.closest("dialog"))));
      ["membership-dialog", "premium-feature-dialog", "membership-admin-dialog"].forEach((id) => {
        $(id).addEventListener("close", () => {
          if (restoreFocus?.isConnected && !document.querySelector(".membership-dialog[open], .mp-feature-dialog[open]")) restoreFocus.focus();
        });
        $(id).addEventListener("click", (event) => {
          if (event.target !== $(id)) return;
          const bounds = $(id).getBoundingClientRect();
          if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) hideDialog($(id));
        });
      });
      function usedAI() {
        if (!account) return [];
        try {
          const value = JSON.parse(localStorage.getItem(`up.demo.ai.${account.id}.${new Date().toISOString().slice(0, 7)}`));
          return Array.isArray(value) ? value.filter((id) => typeof id === "string") : [];
        }
        catch { return []; }
      }
      function render() {
        const loaded = Boolean(account && membership);
        planButton.hidden = banner.hidden = !loaded;
        adminButton.hidden = !loaded || !membership.isAdmin;
        if (!loaded) return;
        const premium = membership.isPremium;
        planButton.classList.toggle("is-premium", premium);
        planButton.textContent = premium ? "✦ Premium" : "Free · Nâng cấp";
        planButton.setAttribute("aria-label", premium ? "Gói UP Premium của bạn" : "Gói Free, khám phá Premium");
        banner.classList.toggle("is-premium", premium);
        $("mp-banner-heading").textContent = premium ? "Thêm chủ động, mỗi ngày." : "Nhịp sống của bạn, thêm nhiều khả năng.";
        $("mp-banner-copy").textContent = premium ? "UP Premium đang mở toàn bộ trải nghiệm cho bạn." : "Khám phá Camera mở rộng, video và thư viện mẫu không giới hạn.";
        $("mp-banner-open").textContent = premium ? "Quyền lợi của bạn ↗" : "Khám phá Premium ↗";
        $("mp-free-current").hidden = premium;
        document.querySelector(".mp-free-cta").textContent = premium ? "Đóng so sánh" : "Tiếp tục với Free";
        $("mp-pro-current").hidden = !premium;
        $("mp-upgrade").textContent = premium ? "✦ Bạn đang dùng Premium" : "Mở trải nghiệm Premium ↗";
        $("mp-upgrade").disabled = premium;
        $("mp-account-label").textContent = account.displayName;
        $("mp-usage-items").replaceChildren();
        [["Mẫu buổi tập", usage.routines, 4], ["Bữa mẫu", usage.meals, 3], ["AI trải nghiệm", usedAI().length, 2]].forEach(([label, count, limit]) => {
          const item = document.createElement("div");
          const title = document.createElement("span");
          title.textContent = label;
          const amount = document.createElement("strong");
          amount.textContent = premium ? "Không giới hạn*" : `${count ?? "—"} / ${limit}`;
          if (premium && label !== "AI trải nghiệm") amount.textContent = "Không giới hạn";
          if (premium && label === "AI trải nghiệm") amount.textContent = "Mở rộng";
          item.append(title, amount);
          $("mp-usage-items").append(item);
        });
        document.querySelectorAll("[data-membership-label]").forEach((label) => label.hidden = premium);
      }
      async function refresh() {
        if (!account) return;
        if (refreshPromise) return refreshPromise;
        const expected = version;
        refreshPromise = api("/demo/membership", { retry: false }).then(({ data }) => {
          if (expected !== version || data.userId !== account?.id) return;
          const changed = membership && membership.isPremium !== data.isPremium;
          membership = data;
          render();
          if (changed) window.dispatchEvent(new Event("up:membership-changed"));
        }).finally(() => { if (expected === version) refreshPromise = null; });
        return refreshPromise;
      }
      async function loadUsage() {
        const expected = version;
        const [routines, meals] = await Promise.allSettled([api("/workout-routines?size=1"), api("/meal-templates?size=1")]);
        if (expected !== version) return;
        usage = { routines: routines.status === "fulfilled" ? routines.value.data.total : null, meals: meals.status === "fulfilled" ? meals.value.data.total : null };
        render();
      }
      async function openPlans() {
        $("mp-request-note").hidden = true;
        showDialog("membership-dialog");
        try { await refresh(); await loadUsage(); }
        catch { $("mp-request-note").textContent = "Chưa tải được gói tài khoản. Hãy thử lại sau."; $("mp-request-note").hidden = false; }
      }
      [planButton, menuButton, $("mp-banner-open")].forEach((button) => button.addEventListener("click", openPlans));
      $("mp-see-plans").addEventListener("click", () => { hideDialog($("premium-feature-dialog")); openPlans(); });
      $("mp-upgrade").addEventListener("click", () => {
        $("mp-request-note").textContent = `Để trải nghiệm Premium trong bản demo, nhờ quản trị viên bật Premium cho tài khoản ${account?.email || "của bạn"}. Không có giao dịch thanh toán.`;
        $("mp-request-note").hidden = false;
        $("mp-request-note").scrollIntoView({ block: "nearest", behavior: "smooth" });
      });
      document.querySelectorAll("[data-mp-period]").forEach((button) => button.addEventListener("click", () => {
        pricePeriod = button.dataset.mpPeriod;
        document.querySelectorAll("[data-mp-period]").forEach((item) => item.setAttribute("aria-pressed", String(item === button)));
        $("mp-pro-price").innerHTML = pricePeriod === "year" ? '399.000<span>đ</span><small>/ năm</small>' : '49.000<span>đ</span><small>/ tháng</small>';
      }));
      function featureLocked(feature) {
        if (membership?.isPremium) return false;
        const [title, copy] = features[feature] || features.camera;
        $("mp-feature-title").textContent = title;
        $("mp-feature-copy").textContent = copy;
        showDialog("premium-feature-dialog");
        return true;
      }
      async function allowTemplate(kind, editing) {
        await refresh();
        if (editing || membership?.isPremium) return true;
        const { data } = await api(`/${kind}?size=1`);
        const meals = kind === "meal-templates";
        if (data.total < (meals ? 3 : 4)) return true;
        featureLocked(meals ? "meals" : "routines");
        return false;
      }
      async function loadAccounts() {
        const expected = ++accountRequest;
        $("mp-admin-status").textContent = "Đang tải tài khoản…";
        $("mp-account-list").replaceChildren();
        $("mp-previous").disabled = $("mp-next").disabled = true;
        try {
          const { data } = await api(`/demo/accounts?page=${accountPage}&q=${encodeURIComponent(accountSearch)}`);
          if (expected !== accountRequest || !membership?.isAdmin) return;
          $("mp-admin-status").textContent = `${data.total} tài khoản · Bật hoặc tắt Premium bằng công tắc bên phải.`;
          $("mp-pagination-label").textContent = `Trang ${data.page} / ${Math.max(1, Math.ceil(data.total / data.size))}`;
          $("mp-previous").disabled = data.page === 1;
          $("mp-next").disabled = data.page * data.size >= data.total;
          if (!data.items.length) {
            const empty = document.createElement("p"); empty.className = "mp-account-empty"; empty.textContent = "Không tìm thấy tài khoản. Thử tên hoặc email khác."; $("mp-account-list").append(empty);
          }
          data.items.forEach((user) => {
            const row = document.createElement("article"); row.className = "mp-account-row";
            const avatar = document.createElement("span"); avatar.className = "mp-admin-avatar"; avatar.textContent = (user.displayName || "U").slice(0, 1).toUpperCase();
            const identity = document.createElement("div"); identity.className = "mp-account-identity";
            const name = document.createElement("strong"); name.textContent = user.displayName + (user.id === account.id ? " (bạn)" : "");
            const email = document.createElement("span"); email.textContent = user.email;
            identity.append(name, email);
            if (user.isAdmin) { const label = document.createElement("small"); label.textContent = "Quản trị viên"; identity.append(label); }
            const tier = document.createElement("span"); tier.className = "mp-tier-label"; tier.textContent = user.isPremium ? "✦ Premium" : "Free"; tier.classList.toggle("is-premium", user.isPremium);
            const toggle = document.createElement("button"); toggle.type = "button"; toggle.className = "mp-switch"; toggle.setAttribute("role", "switch"); toggle.setAttribute("aria-checked", String(user.isPremium)); toggle.setAttribute("aria-label", `Premium cho ${user.email}`);
            toggle.addEventListener("click", async () => {
              toggle.disabled = true;
              const expectedVersion = version;
              try {
                const { data: changed } = await api(`/demo/accounts/${user.id}/premium`, { method: "PUT", body: { isPremium: !user.isPremium } });
                if (expectedVersion !== version) return;
                user.isPremium = changed.isPremium;
                toggle.setAttribute("aria-checked", String(user.isPremium));
                tier.textContent = user.isPremium ? "✦ Premium" : "Free"; tier.classList.toggle("is-premium", user.isPremium);
                $("mp-admin-status").textContent = `Đã ${user.isPremium ? "bật Premium" : "chuyển về Free"} cho ${user.email}.`;
                if (user.id === account.id) { membership = changed; render(); window.dispatchEvent(new Event("up:membership-changed")); }
              } catch (error) { if (expectedVersion === version) $("mp-admin-status").textContent = error.message; }
              finally { toggle.disabled = false; }
            });
            row.append(avatar, identity, tier, toggle); $("mp-account-list").append(row);
          });
        } catch (error) { if (expected === accountRequest) $("mp-admin-status").textContent = error.message; }
      }
      adminButton.addEventListener("click", () => { showDialog("membership-admin-dialog"); accountPage = 1; accountSearch = ""; $("mp-search").value = ""; loadAccounts(); });
      $("mp-account-search").addEventListener("submit", (event) => { event.preventDefault(); accountPage = 1; accountSearch = $("mp-search").value.trim(); loadAccounts(); });
      $("mp-previous").addEventListener("click", () => { accountPage--; loadAccounts(); });
      $("mp-next").addEventListener("click", () => { accountPage++; loadAccounts(); });
      document.addEventListener("visibilitychange", () => { if (!document.hidden && account) refresh().catch(() => {}); });
      window.addEventListener("focus", () => { if (account) refresh().catch(() => {}); });
      window.addEventListener("storage", () => { if (account) render(); });
      function clear() {
        version++; accountRequest++; refreshPromise = null; account = membership = null; usage = { routines: null, meals: null };
        ["membership-dialog", "premium-feature-dialog", "membership-admin-dialog"].forEach((id) => { if ($(id).open) $(id).close(); });
        $("mp-account-list").replaceChildren(); $("mp-account-label").textContent = ""; $("mp-request-note").textContent = ""; $("mp-admin-status").textContent = "";
        render();
      }
      window.addEventListener("up:account-cleared", clear);
      return {
        async setAccount(user) {
          if (account?.id !== user.id) { clear(); account = user; }
          try { await refresh(); } catch { planButton.hidden = true; }
        },
        allowTemplate,
        allowFolder(count, editing) { return Boolean(editing || membership?.isPremium || count < 1 || !featureLocked("folders")); },
        allowAI() { return Boolean(membership?.isPremium || usedAI().length < 2 || !featureLocked("ai")); },
        recordAI(id) {
          if (!account || membership?.isPremium) return;
          const ids = usedAI();
          if (!ids.includes(id)) {
            try { localStorage.setItem(`up.demo.ai.${account.id}.${new Date().toISOString().slice(0, 7)}`, JSON.stringify([...ids, id])); } catch { /* Demo counters may be unavailable in private mode. */ }
          }
          render();
        },
        cameraAccess(profile) { return Boolean(membership?.isPremium || freeCamera.has(profile) || !featureLocked("camera")); },
        requirePremium(feature) { return !featureLocked(feature); },
        isPremium() { return Boolean(membership?.isPremium); },
      };
    },
  };
})();
