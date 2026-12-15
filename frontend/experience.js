(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const guide = $("welcome-guide");
  const seenKey = "up.guide.v1.seen";
  const steps = [
    {
      title: "Một ngày gọn gàng hơn.",
      description:
        "Đặt công việc, buổi tập và bữa ăn vào cùng một nhịp. Bắt đầu nhỏ, thêm dần những gì bạn cần.",
      tips: [
        "Đăng ký hoặc đăng nhập để lưu dữ liệu của bạn.",
        "Hướng dẫn này chỉ mất khoảng một phút.",
      ],
      scene: "overview",
      label: "NGÀY CỦA BẠN",
      icon: "i-planner",
      cards: [
        ["09:00", "Một việc quan trọng", "Hoàn thành từng bước"],
        ["17:00", "Thời gian cho bản thân", "Một buổi tập vừa sức"],
        ["19:00", "Bữa ăn của bạn", "Ghi lại những gì đã ăn"],
      ],
    },
    {
      title: "Bắt đầu từ việc cần làm.",
      description:
        "Ở Hôm nay, thêm một công việc rồi dành khoảng thời gian để thực hiện. Lịch giúp bạn nhìn ra những giờ đang trùng nhau.",
      tips: [
        "Chỉ cần tên công việc để lưu lần đầu.",
        "Thời hạn và mức ưu tiên có thể bổ sung sau.",
      ],
      scene: "planner",
      label: "DÀNH CHỖ CHO ĐIỀU QUAN TRỌNG",
      icon: "i-planner",
      cards: [
        ["01", "Viết báo cáo", "Một việc, một bước tiếp theo"],
        ["09:00", "Dành 45 phút", "Đưa việc vào lịch của bạn"],
        ["✓", "Đã hoàn thành", "Một khoảng nhẹ đầu hơn"],
      ],
    },
    {
      title: "Tập xong một hiệp, ghi một hiệp.",
      description:
        "Bắt đầu buổi tập, chọn bài rồi ghi số lần và mức tạ bạn vừa thực hiện. Buổi tập mẫu giúp lần sau chuẩn bị nhanh hơn.",
      tips: [
        "Bài không dùng tạ có thể ghi 0 kg.",
        "Thông số cũ chỉ được điền vào form; bạn kiểm lại rồi lưu.",
      ],
      scene: "fitness",
      label: "THEO NHỊP CỦA BẠN",
      icon: "i-fitness",
      cards: [
        ["01", "Chọn bài tập", "Tìm theo tên bài"],
        ["10 ×", "Số lần và mức tạ", "Ghi kết quả vừa thực hiện"],
        ["✓", "Lưu hiệp", "Dùng lại thông số ở lần sau"],
      ],
    },
    {
      title: "Ghi bữa ăn theo cách quen thuộc.",
      description:
        "Tìm món, chọn số phần đã ăn và lưu bữa. Lưu một bữa quen thành mẫu để điền nhanh cho những ngày sau.",
      tips: [
        "Xem lượng của một phần trước khi chọn số phần.",
        "Bạn có thể thêm thực phẩm của mình theo nhãn sản phẩm.",
      ],
      scene: "nutrition",
      label: "TỪNG BỮA, THẬT DỄ NHỚ",
      icon: "i-nutrition",
      cards: [
        ["01", "Chọn món ăn", "Tìm món hoặc dùng bữa mẫu"],
        ["1,5", "Điều chỉnh số phần", "Theo lượng bạn thực sự đã ăn"],
        ["✓", "Lưu bữa ăn", "Tổng trong ngày được cập nhật"],
      ],
    },
    {
      title: "Kế hoạch thay đổi, bạn vẫn chủ động.",
      description:
        "Phác thảo bảy ngày, sửa các mục phù hợp rồi thêm vào lịch. Khi bận đột xuất, mở Điều chỉnh lịch để xem các lựa chọn.",
      tips: [
        "Mọi thay đổi lịch đều chờ bạn xác nhận.",
        "Có thể kết nối ChatGPT để tạo bản nháp bằng yêu cầu của bạn, hoặc dùng kế hoạch có sẵn.",
      ],
      scene: "weekplan",
      label: "MỘT TUẦN CÓ KHOẢNG THỞ",
      icon: "i-weekplan",
      cards: [
        ["07", "Nhìn cả tuần", "Sắp xếp theo nhịp sinh hoạt"],
        ["↔", "Điều chỉnh khi cần", "Xem giờ và nội dung trước–sau"],
        ["✓", "Bạn quyết định", "Chọn phương án phù hợp với mình"],
      ],
    },
  ];
  let index = 0;
  let returnFocus;
  let remembered = false;
  function element(tag, text, className) {
    const el = document.createElement(tag);
    if (text != null) el.textContent = text;
    if (className) el.className = className;
    return el;
  }
  function icon(name) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.classList.add("icon");
    const use = document.createElementNS(svg.namespaceURI, "use");
    use.setAttribute("href", "#" + name);
    svg.append(use);
    return svg;
  }
  function render() {
    const step = steps[index];
    $("guide-progress").textContent = `Bước ${index + 1} / ${steps.length}`;
    $("guide-title").textContent = step.title;
    $("guide-description").textContent = step.description;
    $("guide-tips").replaceChildren(...step.tips.map((t) => element("li", t)));
    $("guide-back").disabled = index === 0;
    $("guide-next").textContent =
      index === steps.length - 1 ? "Bắt đầu với UP" : "Tiếp tục →";
    $("guide-skip").textContent =
      index === steps.length - 1 ? "Đóng" : "Để sau";
    $("guide-dots").replaceChildren(
      ...steps.map((s, n) => {
        const dot = element("button", null, "guide-dot");
        dot.type = "button";
        dot.setAttribute("aria-label", `Bước ${n + 1}: ${s.title}`);
        if (n === index) dot.setAttribute("aria-current", "step");
        dot.addEventListener("click", () => {
          index = n;
          render();
          $("guide-next").focus();
        });
        return dot;
      }),
    );
    const scene = element("div", null, "guide-scene scene-" + step.scene);
    const emblem = element("div", null, "scene-emblem");
    emblem.append(icon(step.icon));
    scene.append(
      element("span", "UP", "scene-brand"),
      emblem,
      element("p", step.label, "scene-label"),
    );
    const cards = element("div", null, "scene-cards");
    for (const [n, [number, title, detail]] of step.cards.entries()) {
      const card = element("div", null, "scene-card");
      card.style.setProperty("--card-order", n);
      const copy = element("div");
      copy.append(element("strong", title), element("span", detail));
      card.append(element("span", number, "scene-card-number"), copy);
      cards.append(card);
    }
    scene.append(
      cards,
      element("div", null, "scene-orbit orbit-one"),
      element("div", null, "scene-orbit orbit-two"),
    );
    $("guide-visual").replaceChildren(scene);
    // One short transition per deliberate step; no timers advance the tour.
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches)
      $("guide-content").animate(
        [
          { opacity: 0.3, transform: "translateY(8px)" },
          { opacity: 1, transform: "translateY(0)" },
        ],
        { duration: 240, easing: "ease-out" },
      );
  }
  function openGuide() {
    if (guide.open || $("data-info").open) return;
    returnFocus = document.activeElement;
    index = 0;
    render();
    guide.showModal();
    $("guide-next").focus();
    hideToast();
  }
  function closeGuide() {
    remembered = true;
    try {
      localStorage.setItem(seenKey, "1");
    } catch {
      /* The guide remains usable with storage disabled. */
    }
    guide.close();
    const target =
      returnFocus?.getClientRects().length && !returnFocus.disabled
        ? returnFocus
        : $("auth-view").hidden
          ? $("planner-heading")
          : document.querySelector("#auth-form [name=email]");
    if (target) {
      if (!target.matches("input,button,a")) target.tabIndex = -1;
      target.focus({ preventScroll: true });
    }
  }
  $("open-guide").addEventListener("click", openGuide);
  for (const id of ["guide-skip", "guide-close"])
    $(id).addEventListener("click", closeGuide);
  $("guide-back").addEventListener("click", () => {
    if (index > 0) {
      index--;
      render();
    }
  });
  $("guide-next").addEventListener("click", () => {
    if (index === steps.length - 1) closeGuide();
    else {
      index++;
      render();
    }
  });
  guide.addEventListener("cancel", (e) => {
    e.preventDefault();
    closeGuide();
  });
  let toastTimer;
  function hideToast() {
    clearTimeout(toastTimer);
    $("feedback-toast").hidden = true;
    $("feedback-text").textContent = "";
  }
  $("feedback-close").addEventListener("click", hideToast);
  window.addEventListener("up:feedback", ({ detail }) => {
    if (guide.open || $("data-info").open) return;
    clearTimeout(toastTimer);
    $("feedback-text").textContent = detail.text;
    $("feedback-toast").setAttribute("role", detail.error ? "alert" : "status");
    $("feedback-toast").classList.toggle("is-error", detail.error);
    $("feedback-toast").hidden = false;
    toastTimer = setTimeout(hideToast, detail.error ? 7000 : 4500);
  });
  window.addEventListener("up:page-changed", hideToast);
  window.addEventListener("up:account-cleared", () => {
    hideToast();
    if (guide.open) guide.close();
    if ($("data-info").open) $("data-info").close();
    $("data-info-content").replaceChildren();
  });
  try {
    remembered = localStorage.getItem(seenKey) === "1";
  } catch {
    /* Use an in-memory flag for this visit. */
  }
  if (!remembered) openGuide();
})();
