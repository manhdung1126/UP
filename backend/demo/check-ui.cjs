// Focused demo check in a fresh, temporary Chrome profile. No saved user session.
const path = require('node:path');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '../..');
const { chromium } = require(path.join(root, '.local-demo/tools/node_modules/playwright'));
const saved = JSON.parse(fs.readFileSync(path.join(root, '.local-demo/last-demo.json')));
const out = path.join(root, '.local-demo/ui');
fs.mkdirSync(out, { recursive: true });
const responses = [], errors = [], checks = [];
let browser;
(async () => {
  browser = await chromium.launch({ channel: 'chrome', headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, locale: 'vi-VN', timezoneId: 'Asia/Ho_Chi_Minh' });
  page.setDefaultTimeout(15000);
  page.on('pageerror', error => errors.push(error.message));
  page.on('response', response => {
    if (response.url().includes('/api/v1/')) responses.push({ method: response.request().method(), path: new URL(response.url()).pathname, status: response.status() });
  });
  await page.goto('http://127.0.0.1:8000/docs');
  await page.locator('.opblock-summary-method').first().waitFor();
  const operations = await page.locator('.opblock-summary-method').evaluateAll(elements => elements.map(element => element.textContent.trim() + ' ' + element.closest('.opblock-summary').querySelector('.opblock-summary-path').textContent.trim()));
  // GET /users/me appears under both auth and users tags; count unique operations.
  assert.equal(new Set(operations).size, 62);
  checks.push('Swagger loads all 62 implemented operations from live backend, using local assets.');
  const loginAndOpen = async () => {
    await page.locator('#auth-form [name=email]').fill(saved.emailA);
    await page.locator('#auth-form [name=password]').fill(saved.demoPassword);
    await page.locator('#auth-submit').click();
    await page.locator('#app-view').waitFor({ state: 'visible' });
  };
  const openSession = async () => {
    await page.locator('[data-page=fitness]').click();
    await page.locator(`[data-session-id="${saved.sessionId}"]`).getByRole('button', { name: 'Xem buổi tập' }).click();
    await page.locator('#session-detail').getByText('500 kg', { exact: true }).waitFor();
    await page.locator('#session-detail').getByText('Đã hoàn tất', { exact: true }).waitFor();
    assert.equal(await page.locator('#set-form').isVisible(), false);
  };
  await page.goto('http://127.0.0.1:8000/');
  if (await page.locator('#welcome-guide').isVisible()) await page.locator('#guide-skip').click();
  await loginAndOpen(); await openSession();
  await page.screenshot({ path: path.join(out, 'fitness-desktop.png'), fullPage: true });
  checks.push('Login A and read the exact API-demo session: completed, 500kg, add-set form hidden.');
  await page.reload();
  await page.locator('#app-view').waitFor({ state: 'visible' });
  await openSession();
  checks.push('Reload restores the browser session; same session and volume persist.');
  await page.setViewportSize({ width: 390, height: 844 });
  const width = await page.evaluate(() => ({ content: document.documentElement.scrollWidth, viewport: innerWidth }));
  assert.ok(width.content <= width.viewport);
  await page.screenshot({ path: path.join(out, 'fitness-mobile.png'), fullPage: true });
  checks.push('390px layout does not overflow horizontally.');
  assert.deepEqual(errors, []);
  assert.ok(responses.every(response => response.status < 400 || (response.path === '/api/v1/auth/session' && response.status === 401)));
  const report = { checkedAt: new Date().toISOString(), browser: await browser.version(), sessionId: saved.sessionId, checks, errors, responses };
  fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
  await browser.close();
})().catch(async error => {
  console.error(error);
  if (browser) await browser.close();
  process.exitCode = 1;
});
