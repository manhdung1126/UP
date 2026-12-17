// All inference/authentication uses the explicit offline fixture server.
const { chromium } = require(process.env.UP_PLAYWRIGHT_PATH || "playwright");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const base = process.env.UP_DEMO_URL;
const out = process.env.UP_UI_EVIDENCE;
let browser, page;
(async () => {
  fs.mkdirSync(out, { recursive: true });
  fs.rmSync(path.join(out, "ai-failure.png"), { force: true });
  browser = await chromium.launch({ channel: "chrome", headless: true });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    locale: "vi-VN",
    timezoneId: "Asia/Ho_Chi_Minh",
  });
  page = await context.newPage();
  page.setDefaultTimeout(15000);
  const errors = [],
    checks = [];
  page.on("pageerror", (e) => errors.push(e.message));
  // The OAuth browser hop is simulated; backend still verifies signed identity,
  // nonce, issued client ID, PKCE exchange contract and granted scopes.
  await context.route(
    "https://auth.openai.com/api/accounts/authorize**",
    async (route) => {
      const query = new URL(route.request().url()).searchParams;
      assert.equal(query.get("code_challenge_method"), "S256");
      assert.equal(query.get("client_id"), "dynamic_agent_client");
      const callback = new URL(query.get("redirect_uri"));
      callback.search = new URLSearchParams({
        state: query.get("state"),
        code: "FAKE_CODE",
        client_id: "oaiapp_fixture",
      }).toString();
      await route.fulfill({
        status: 302,
        headers: { location: callback.toString() },
        body: "",
      });
    },
  );
  await page.goto(base, { waitUntil: "networkidle" });
  await page.locator("#open-guide").click();
  await page.locator("#guide-skip").click();
  const email = `ai-browser-${Date.now()}@example.test`,
    password = "Ai-browser-test-2026";
  await page.locator("#show-register").click();
  for (const [key, value] of Object.entries({
    displayName: "AI browser",
    email,
    password,
  }))
    await page.locator(`#auth-form [name=${key}]`).fill(value);
  await page.locator("#auth-submit").click();
  await page.locator("#app-view").waitFor({ state: "visible" });
  await page.locator("[data-page=weekplan]").click();
  await page.waitForFunction(
    () => !document.querySelector("#ai-connect").disabled,
  );
  // Repeat in one frame so the second action skips the pending transition.
  await page.locator('#busy-next:visible:enabled').evaluate(button => {
    button.click();
    button.click();
  });
  await page.locator('#busy-confirm').click();
  await page.locator('#weekly-advanced > summary').click();
  await page.locator('#weekly-advanced > details > summary').click();
  await page.locator('#ai-source').selectOption('chatgpt');
  await page.waitForFunction(() => document.querySelector('#ai-generate').disabled);
  assert.equal(await page.locator("#ai-generate").isDisabled(), true);
  checks.push(
    "ChatGPT generation stays disabled until a user connects an account.",
  );
  const popupPromise = context.waitForEvent("page");
  await page.locator("#ai-connect").click();
  const popup = await popupPromise;
  await popup
    .locator("main")
    .filter({ hasText: "Đã kết nối ChatGPT" })
    .waitFor();
  await page.waitForFunction(
    () => document.querySelector("#ai-model").value === "fixture-model",
  );
  await popup.close();
  await page
    .locator("#ai-profile option:checked")
    .filter({ hasText: "ai-fixture@example.test" })
    .waitFor({ state: "attached" });
  checks.push(
    "Continue with ChatGPT opens OAuth, then account and available model appear without exposing tokens.",
  );
  await page
    .locator("#ai-plan-form [name=requestText]")
    .fill("Dành một giờ ôn bài vào sáng thứ Hai.");

  await page.route("**/api/v1/ai/week-plans", (route) =>
    route.fulfill({
      status: 429,
      contentType: "application/problem+json",
      body: JSON.stringify({
        type: "https://up.example/problems/429",
        title: "Giới hạn",
        status: 429,
        detail:
          "ChatGPT đã chạm giới hạn sử dụng. Bạn có thể dùng kế hoạch thủ công.",
      }),
    }),
  );
  await page.locator("#ai-generate").click();
  await page
    .locator("#weekplan-message")
    .filter({ hasText: "chạm giới hạn" })
    .waitFor();
  assert.equal(
    await page.locator("#ai-plan-form [name=requestText]").inputValue(),
    "Dành một giờ ôn bài vào sáng thứ Hai.",
  );
  await page.unroute("**/api/v1/ai/week-plans");
  checks.push(
    "Usage-limit feedback preserves the request for another attempt.",
  );
  const generated = page.waitForResponse(
    (r) =>
      r.request().method() === "POST" &&
      new URL(r.url()).pathname === "/api/v1/ai/week-plans",
  );
  await page.locator("#ai-generate").click();
  const r = await generated;
  assert.equal(r.status(), 201);
  const body = await r.json();
  assert.equal(body.plan.status, "draft");
  await page
    .locator("#plan-detail")
    .filter({ hasText: "Ôn bài theo kế hoạch AI" })
    .waitFor();
  assert.ok(!(await page.content()).includes("FAKE_PRIVATE_ACCESS"));
  assert.ok(!(await page.content()).includes("FAKE_PRIVATE_REFRESH"));
  await page.screenshot({
    path: path.join(out, "ai-draft-desktop.png"),
    animations: "disabled",
  });
  const confirm = page.locator('#wp-confirm');
  const accepted = page.waitForResponse(
    (r) => r.request().method() === "POST" && r.url().endsWith(":accept"),
  );
  await confirm.click();
  assert.equal((await accepted).status(), 200);
  checks.push(
    "A completed AI response becomes a validated draft; only explicit confirmation creates scheduled resources.",
  );
  await page.locator('#planner-message').filter({hasText: 'Đã lưu'}).waitFor();
  await page.locator('[data-page=weekplan]').click();
  await page.locator('#week-append').click();
  await page.locator('#busy-next').click();
  await page.locator('#busy-confirm').click();
  await page.locator('#ai-heading').waitFor();
  for (const [width, height] of [
    [390, 844],
    [320, 640],
  ]) {
    await page.setViewportSize({ width, height });
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      true,
    );
  }
  await page.locator("#ai-heading").scrollIntoViewIfNeeded();
  await page.screenshot({
    path: path.join(out, "ai-mobile.png"),
    animations: "disabled",
  });
  for (const selector of ['#weekly-advanced', '#weekly-advanced > details', '#ai-connections']) {
    const panel = page.locator(selector);
    if (!await panel.evaluate(el => el.open)) await panel.locator(':scope > summary').click();
  }
  await page.locator("#ai-disconnect").click();
  await page.locator("#confirm-dialog-ok").click();
  await page
    .locator("#weekplan-message")
    .filter({ hasText: "Đã ngắt kết nối ChatGPT" })
    .waitFor();
  assert.equal(await page.locator("#ai-generate").isDisabled(), true);
  await page.locator("#avatar-trigger").click();
  await page.locator("#logout").click();
  await page.locator("#auth-view").waitFor({ state: "visible" });
  assert.ok(
    !(await page.locator("body").innerText()).includes(
      "ai-fixture@example.test",
    ),
  );
  const storage = await page.evaluate(() => ({
    local: Object.keys(localStorage),
    session: Object.keys(sessionStorage),
  }));
  assert.deepEqual(storage.session, []);
  const usage = storage.local.find(key => /^up\.demo\.ai\.[0-9a-f-]{36}\.\d{4}-\d{2}$/.test(key));
  assert.ok(usage);
  assert.deepEqual(storage.local.sort(), [usage, 'up.guide.v1.seen']);
  assert.deepEqual(await page.evaluate(key => JSON.parse(localStorage.getItem(key)), usage), [body.plan.id]);
  checks.push(
    "AI fits 320px/390px; disconnect disables generation; UP logout clears private account display and browser storage contains no tokens.",
  );
  assert.deepEqual(errors, []);
  const report = {
    status: "PASS",
    groups: checks.length,
    checks,
    pageErrors: errors,
    provider:
      "Offline signed OAuth + Responses fixture; no real account or paid calls",
    testedAt: new Date().toISOString(),
  };
  fs.writeFileSync(
    path.join(out, "report.json"),
    JSON.stringify(report, null, 2) + "\n",
  );
  console.log(JSON.stringify(report, null, 2));
  await browser.close();
})().catch(async (e) => {
  console.error(e);
  if (page) {
    console.error(
      "UI state:",
      await page.evaluate(() => ({
        message: document.querySelector("#weekplan-message").textContent,
        invalid: [...document.querySelectorAll("#ai-plan-form :invalid")].map(
          (el) => ({ name: el.name, message: el.validationMessage }),
        ),
        status: document.querySelector("#ai-status").textContent,
      })),
    );
    await page
      .screenshot({
        path: path.join(out, "ai-failure.png"),
        animations: "disabled",
      })
      .catch(() => {});
  }
  if (browser) await browser.close();
  process.exitCode = 1;
});
