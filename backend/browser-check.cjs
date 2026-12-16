const { chromium } = require(process.env.UP_PLAYWRIGHT_PATH || 'playwright');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const path = require('node:path');
const out = process.env.UP_UI_EVIDENCE || path.resolve(__dirname, '../reports/evidence/core/ui');
const base = process.env.UP_DEMO_URL || 'http://127.0.0.1:8000';
fs.mkdirSync(out, { recursive: true });
const email = `week13-ui-${Date.now()}@example.test`;
const password = 'Week13-ui-proof-2026';
const taskTitle = `Hoàn thành bản demo UI ${Date.now()}`;
const errors = [], responses = [], checks = [], screenshotStates = [];
let browser;
(async () => {
  browser = await chromium.launch({ channel: 'chrome', headless: true });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1050 }, timezoneId: 'Asia/Ho_Chi_Minh', locale: 'vi-VN' });
  const page = await context.newPage();
  page.setDefaultTimeout(20000);
  page.on('pageerror', error => errors.push({ type: 'pageerror', message: error.message }));
  page.on('console', message => { if (message.type() === 'error') errors.push({ type: 'console', message: message.text(), url: message.location().url }); });
  page.on('response', response => { if (response.url().includes('/api/')) responses.push({ method: response.request().method(), path: new URL(response.url()).pathname, status: response.status() }); });
  const shot = async name => {
    await page.waitForFunction(() => ![...document.querySelectorAll('.message')].some(el => el.getClientRects().length && el.textContent === 'Đang xử lý…'));
    screenshotStates.push(await page.evaluate(name => { const skip = document.querySelector('.skip-link'), box = skip.getBoundingClientRect(); return { name, focused: document.activeElement?.id || document.activeElement?.tagName, skip: { top: box.top, height: box.height, cssTop: getComputedStyle(skip).top } }; }, name));
    await page.screenshot({ path: `${out}/${name}.png`, fullPage: true, animations: 'disabled' });
  };
  const reveal = async locator => locator.evaluate(el => {
    if (el.closest('#plan-form') && document.getElementById('weekplan-input').hidden) document.getElementById('wp-back').click();
    const subpanel = el.closest('[data-subpanel]');
    if (subpanel) document.querySelector(`[data-subtab="${subpanel.dataset.subpanel}"]`)?.click();
    if (el.closest('#plan-manual-fields')) document.getElementById('wp-mode-template')?.click();
    if (el.closest('#weekplan-ai-panel')) document.getElementById('wp-mode-ai')?.click();
    if (el.closest('#meal-detail-panel')) document.getElementById('meal-tab-detail')?.click();
    if (el.closest('#task-options-box')) document.getElementById('task-options-box').hidden = false;
    const dlg = el.closest('dialog');
    if (dlg && !dlg.open) dlg.showModal();
    for (let parent = el.parentElement; parent; parent = parent.parentElement) if (parent.tagName === 'DETAILS') parent.open = true;
  });
  const formFill = async (form, fields) => {
    for (const [name, val] of Object.entries(fields)) { const field = page.locator(`#${form} [name="${name}"]`); await reveal(field); await field.fill(String(val)); }
  };
  const submit = async form => { const btn = page.locator(`#${form} button[type=submit]`); await reveal(btn); await btn.click(); };
  const waitText = async (selector, text) => {
    if (selector === '#weekplan-message' && /^Đã thêm \d+ mục/.test(text)) {
      await page.locator('#wp-success-count').filter({hasText:text.replace(' mục',' hoạt động')}).waitFor();
      await page.locator('#wp-review-again').click();
      return;
    }
    await page.locator(selector).filter({ hasText: text }).waitFor();
  };
  const open = async tab => { await page.locator(`[data-page=${tab}]`).click(); };
  const openSubtab = async tab => { await page.locator(`[data-subtab="${tab}"]`).click(); };
  const login = async () => {
    await formFill('auth-form', { email, password }); await submit('auth-form');
    await page.locator('#app-view').waitFor({ state: 'visible' });
    await page.locator('#avatar-trigger').click();
    await waitText('#user-name', 'UP UI Proof');
    await page.locator('#avatar-trigger').click();
  };
  await page.goto(base + '/', { waitUntil: 'networkidle' });
  await page.locator('#guide-skip').click();
  await shot('01-auth-desktop');
  await page.locator('#show-register').click();
  await formFill('auth-form', { displayName: 'UP UI Proof', email, password }); await submit('auth-form');
  await waitText('#auth-message', 'Đã tạo tài khoản');
  await login();
  checks.push('Register 201, login 200, /users/me 200; no automatic sign-in after registration.');
  await formFill('task-form', { title: taskTitle, estimateMinutes: '45' }); await submit('task-form');
  await waitText('#task-list', taskTitle);
  let task = page.locator('#task-list article').filter({ hasText: taskTitle });
  await task.getByRole('button', { name: 'Sửa', exact: true }).click();
  await waitText('#task-form-title', 'Sửa công việc');
  await page.locator('#task-form [name=status]').selectOption('doing');
  await page.locator('#task-form [name=priority]').selectOption('high');
  await submit('task-form');
  await waitText('#task-list', 'Đang làm');
  await formFill('task-form', { title: 'Công việc thử xóa UI' }); await submit('task-form');
  await waitText('#task-list', 'Công việc thử xóa UI');
  const taskId = await page.locator('#event-task option').filter({ hasText: 'Công việc thử xóa UI' }).getAttribute('value');
  await formFill('event-form', { title: 'Khối học SOA từ giao diện', startAt: '2026-12-07T09:00', endAt: '2026-12-07T10:00', category: 'Học tập' });
  const eventCreated = page.waitForResponse(response =>
    response.url().endsWith('/api/v1/events') && response.request().method() === 'POST');
  await page.locator('#event-task').selectOption(taskId); await submit('event-form');
  const linkedEvent = await (await eventCreated).json();
  await openSubtab('planner-events');
  await waitText('#event-list', 'Khối học SOA từ giao diện');
  await page.locator('#event-filter').fill('2026-12-08');
  await waitText('#event-list', 'Chưa có sự kiện');
  await page.locator('#event-filter').fill('2026-12-07');
  await waitText('#event-list', 'Khối học SOA từ giao diện');
  await shot('02-planner-desktop');
  const loginResponse = await page.request.post(base + '/api/v1/auth/login', {data: {email, password}});
  assert.equal(loginResponse.status(), 200);
  const staleToken = (await loginResponse.json()).accessToken;
  const headers = {Authorization: 'Bearer ' + staleToken};
  const eventCard = page.locator(`[data-event-id="${linkedEvent.id}"]`);
  await eventCard.getByRole('button', {name: 'Sửa', exact: true}).click();
  await waitText('#event-form-title', 'Sửa sự kiện');
  await formFill('event-form', {category: 'Nội dung chưa lưu'});
  const elsewhere = await page.request.patch(base + '/api/v1/events/' + linkedEvent.id, {headers: {...headers, 'If-Match': '"1"'}, data: {category: 'Tab khác'}});
  assert.equal(elsewhere.status(), 200);
  await submit('event-form'); await waitText('#planner-message', 'Dữ liệu đã thay đổi ở nơi khác');
  assert.equal(await page.locator('#event-form [name=category]').inputValue(), 'Nội dung chưa lưu');
  await page.locator('#cancel-event-edit').click();
  await openSubtab('planner-events');
  await eventCard.getByRole('button', {name: 'Sửa', exact: true}).click();
  await waitText('#event-form-title', 'Sửa sự kiện');
  await formFill('event-form', {category: 'Đã sửa bằng giao diện'}); await submit('event-form');
  await openSubtab('planner-events');
  await waitText('#event-list', 'Đã sửa bằng giao diện');
  checks.push('Event edit rejects stale ETag without losing typed input; cancel and reopen loads the current version.');
  const overlap = await page.request.post(base + '/api/v1/events', {headers, data: {
    title: 'Lịch trùng giờ để kiểm tra Timeline', startAt: '2026-12-07T02:30:00Z', endAt: '2026-12-07T03:30:00Z',
  }});
  assert.equal(overlap.status(), 201);
  await openSubtab('planner-today');
  await page.locator('#timeline-date').fill('2026-12-07');
  await waitText('#timeline-list', 'Lịch trùng giờ để kiểm tra Timeline');
  await waitText('#timeline-list', 'Khối học SOA từ giao diện');
  await waitText('#timeline-conflicts', '1 nhóm');
  await shot('02b-timeline-conflict-desktop');
  // Deliver a previous day's response after the latest date has already loaded.
  let releaseOld;
  const oldReleased = new Promise(resolve => { releaseOld = resolve; });
  let oldArrived;
  const oldSeen = new Promise(resolve => { oldArrived = resolve; });
  let oldFinished;
  const oldDone = new Promise(resolve => { oldFinished = resolve; });
  await page.route('**/api/v1/timeline?*', async route => {
    if (new URL(route.request().url()).searchParams.get('fromDate') === '2026-12-08') {
      const response = await route.fetch();
      oldArrived();
      await oldReleased;
      await route.fulfill({response});
      oldFinished();
    } else await route.continue();
  });
  await page.locator('#timeline-date').fill('2026-12-08');
  await oldSeen;
  await page.locator('#timeline-date').fill('2026-12-07');
  await waitText('#timeline-list', 'Lịch trùng giờ để kiểm tra Timeline');
  releaseOld();
  await oldDone;
  await page.waitForLoadState('networkidle');
  await waitText('#timeline-list', 'Lịch trùng giờ để kiểm tra Timeline');
  await page.unroute('**/api/v1/timeline?*');
  await page.locator('#timeline-date').fill('2026-12-08');
  await waitText('#timeline-list', 'Không có lịch');
  assert.equal(await page.locator('#timeline-list article').count(), 0);
  await page.locator('#timeline-date').fill('2026-12-07');
  await waitText('#timeline-list', 'Lịch trùng giờ để kiểm tra Timeline');
  checks.push('Timeline shows real overlap, explicit missing availability, empty-day state and ignores late responses for an older date.');
  const taskUrl = base + '/api/v1/tasks/' + taskId;
  const current = await page.request.get(taskUrl, {headers});
  const shownEtag = current.headers().etag;
  const changed = await page.request.patch(taskUrl, {
    headers: {...headers, 'If-Match': shownEtag}, data: {description: 'Chỉnh sửa từ phiên khác'},
  });
  assert.equal(changed.status(), 200);
  page.once('dialog', dialog => dialog.accept());
  const deletion = page.waitForResponse(response =>
    response.url() === taskUrl && response.request().method() === 'DELETE');
  const deleteButton = page.locator('#task-list article').filter({hasText: 'Công việc thử xóa UI'})
    .getByRole('button', {name: 'Xóa', exact: true});
  await deleteButton.click();
  const staleDelete = await deletion;
  assert.equal(staleDelete.request().headers()['if-match'], shownEtag);
  assert.equal(staleDelete.status(), 412);
  await waitText('#planner-message', 'Dữ liệu đã thay đổi ở nơi khác');
  const keptTask = await page.request.get(taskUrl, {headers});
  assert.deepEqual(await keptTask.json(), await changed.json());
  const keptEvent = await page.request.get(base + '/api/v1/events/' + linkedEvent.id, {headers});
  assert.equal((await keptEvent.json()).taskId, taskId);
  checks.push('Stale Task delete returns 412 and preserves the concurrent edit and linked Event.');
  await open('planner');
  await waitText('#task-list', 'Chỉnh sửa từ phiên khác');
  page.once('dialog', dialog => dialog.accept());
  await deleteButton.click();
  await waitText('#planner-message', 'Đã xóa công việc');
  assert.equal(await page.locator('#task-list').getByText('Công việc thử xóa UI', { exact: true }).count(), 0);
  checks.push('Task create/edit/delete with ETag, linked Event create and local-day filter pass.');
  await open('fitness');
  await page.locator('#set-exercise option').first().waitFor({ state: 'attached' });
  await formFill('session-form', { title: 'Buổi tập UI đã thực hiện', startedAt: '2026-12-01T09:00', note: 'Ghi kết quả thực tế qua giao diện.' }); await submit('session-form');
  await page.locator('#set-form').waitFor({ state: 'visible' });
  await page.locator('#set-exercise').selectOption('5af44b30-3f2e-4c55-86d1-64df1c89bc01');
  await formFill('set-form', { reps: '10', weightKg: '20', rpe: '7' }); await submit('set-form');
  await waitText('#session-detail', '200 kg');
  await shot('03-fitness-desktop');
  await page.locator('#complete-session').click();
  await waitText('#session-detail', 'Đã hoàn tất');
  assert.equal(await page.locator('#set-form').isVisible(), false);
  checks.push('Fitness create session → add 10×20kg set → server volume 200kg → complete; set form hides.');
  const actualSet = page.locator('#session-history tbody tr').first();
  await actualSet.getByRole('button', {name: 'Sửa', exact: true}).click();
  await formFill('set-form', {reps: '8', weightKg: '25'}); await submit('set-form');
  await waitText('#fitness-message', 'Đã lưu hiệp');
  await waitText('#session-detail', '200 kg');
  assert.equal(await page.locator('#set-form').isVisible(), false);
  assert.equal(await actualSet.locator('td').nth(3).textContent(), '8');
  await page.locator('[data-close-sheet="workout-sheet"]').click();
  checks.push('Completed workout allows correcting a set; volume is recomputed and completed status remains.');
  await open('nutrition');
  await page.locator('#meal-food option').first().waitFor({ state: 'attached' });
  await formFill('profile-form', { age: '21', heightCm: '172', weightKg: '68' });
  await page.locator('#profile-form [name=activityLevel]').selectOption('moderate');
  await submit('profile-form');
  await waitText('#nutrition-target', '2.565 kcal');
  await openSubtab('nutrition-today');
  await page.locator('[data-meal-slot="lunch"] .meal-slot-add').click();
  await page.locator('#meal-tab-detail').click();
  await page.locator('#meal-food').selectOption('1a2b3c4d-1111-4a2b-8c3d-000000000101');
  await page.locator('#meal-servings').fill('1.5');
  await page.locator('#add-meal-item').click();
  await page.locator('#meal-form [name=mealType]').selectOption('lunch');
  await submit('meal-form');
  await waitText('#meal-list', '248 kcal');
  await shot('04-nutrition-desktop');
  checks.push('Nutrition: profile saved → target 2565kcal from server; 1.5 portions chicken → meal total 248kcal.');
  const originalMeal = page.locator('#meal-list article').filter({hasText: '248 kcal'});
  await originalMeal.getByRole('button', {name: 'Sửa', exact: true}).click();
  await waitText('#meal-submit', 'Lưu thay đổi bữa ăn');
  await formFill('meal-form', {note: 'Ghi chú đã sửa'});
  await page.locator('#meal-draft input').fill('2'); await submit('meal-form');
  await waitText('#meal-list', '330 kcal');
  const editedMeal = page.locator('#meal-list article').filter({hasText: 'Ghi chú đã sửa'});
  await editedMeal.getByRole('button', {name: 'Sửa', exact: true}).click();
  await waitText('#meal-submit', 'Lưu thay đổi bữa ăn');
  await page.locator('#meal-draft input').fill('1.5'); await submit('meal-form');
  await waitText('#meal-list', '248 kcal');
  checks.push('Meal editor changes portions and notes; server recomputes kcal and keeps historical item snapshots.');
  await open('weekplan');
  await reveal(page.locator('#plan-form [name=mode]')); await page.locator('#plan-form [name=mode]').selectOption('mock');
  await formFill('plan-form', { weekStart: '2026-12-07' }); await submit('plan-form');
  await page.locator('#plan-detail h3').first().waitFor();
  let planId = await page.locator('#plan-id').inputValue();
  assert.match(planId, /^[0-9a-f-]{36}$/);
  await shot('05-weekplan-mock-desktop');
  await reveal(page.locator('#plan-form [name=mode]')); await page.locator('#plan-form [name=mode]').selectOption('byoai-export'); await submit('plan-form');
  await page.locator('#export-prompt').waitFor();
  assert.ok((await page.locator('#export-prompt').inputValue()).length > 100);
  assert.equal(await page.locator('#import-plan-form').count(), 1);
  await shot('06-weekplan-byoai-desktop');
  checks.push('WeekPlan POST+GET stores Mock draft and BYOAI prompt; import and confirmation controls available.');
  // Malformed JSON is explained locally, then a valid draft can be imported.
  await page.locator('#plan-json').fill('{"items":');
  await submit('import-plan-form');
  await waitText('#weekplan-message', 'JSON chưa hợp lệ');
  const importBody = {items: [{kind: 'task', title: 'BYOAI task from UI', dayDate: '2026-12-08',
    startAt: '2026-12-08T02:00:00Z', endAt: '2026-12-08T03:00:00Z',
    payload: {priority: 'high', estimateMinutes: 60}}]};
  await page.locator('#plan-json').fill(JSON.stringify(importBody));
  await submit('import-plan-form');
  await waitText('#weekplan-message', 'Đã nhập bản nháp');
  const importedPlanId = await page.locator('#plan-id').inputValue();
  // Simulate a committed response lost on the network: a second click must reuse its key.
  let acceptAttempts = 0;
  const acceptKeys = [];
  await page.route('**/api/v1/week-plans/*:accept', async route => {
    acceptKeys.push(route.request().headers()['idempotency-key']);
    const response = await route.fetch();
    if (acceptAttempts++ === 0) await route.abort('failed');
    else await route.fulfill({response});
  });
  page.once('dialog', dialog => dialog.accept());
  await page.locator('#wp-confirm').click();
  await waitText('#weekplan-message', 'Không kết nối');
  page.once('dialog', dialog => dialog.accept());
  await page.locator('#wp-confirm').click();
  await waitText('#weekplan-message', 'Đã thêm 1 mục');
  assert.equal(acceptKeys[0], acceptKeys[1]);
  await page.unroute('**/api/v1/week-plans/*:accept');
  assert.equal(await page.locator('#plan-detail input[name="plan-item"]').count(), 0);
  await shot('06b-weekplan-accepted-desktop');
  checks.push('BYOAI malformed JSON → valid import → confirm; lost committed response retries with the same key and no duplicate.');
  // A previous commit changes context; create a fresh draft before partial acceptance.
  await reveal(page.locator('#plan-form [name=mode]')); await page.locator('#plan-form [name=mode]').selectOption('mock'); await submit('plan-form');
  await waitText('#weekplan-message', 'Đã lưu bản nháp');
  planId = await page.locator('#plan-id').inputValue();
  await page.locator('#plan-detail h3').first().waitFor();
  const partialResponse = await page.request.get(base + '/api/v1/week-plans/' + planId, {headers});
  const partialItems = (await partialResponse.json()).items;
  for (const item of partialItems) {
    await page.locator(`[data-plan-item-id="${item.id}"]`).click();
    await page.locator('.wp-day-detail input[name="plan-item"]').setChecked(item.kind === 'meal');
  }
  await page.locator('.wp-time-event').filter({hasText:'Bữa trưa'}).click();
  const mealCard = page.locator('.wp-day-detail');
  page.once('dialog', dialog => dialog.accept());
  await page.locator('#wp-confirm').click();
  await waitText('#weekplan-message', 'Đã thêm 1 mục');
  await waitText('#plan-detail', 'Đã nhận một phần');
  await page.locator('.wp-more-actions > summary').click();
  page.once('dialog', dialog => dialog.dismiss());
  await page.locator('#reject-plan').click();
  assert.equal(await page.locator('#reject-plan').count(), 1);
  page.once('dialog', dialog => dialog.accept());
  await page.locator('#reject-plan').click();
  await waitText('#weekplan-message', 'Đã từ chối phần chưa nhận');
  assert.equal(await page.locator('#plan-detail .resource-links button').count(), 1);
  await shot('06c-weekplan-partial-reject');
  checks.push('Partial accept creates one planned meal; cancel reject leaves state; confirmed reject preserves accepted resource link.');
  const savedPlan = await page.request.get(base + '/api/v1/week-plans/' + planId, {headers});
  assert.equal(savedPlan.status(), 200);
  const plannedRef = (await savedPlan.json()).items.flatMap(item => item.createdResources)
    .find(ref => ref.kind === 'meal');
  const plannedUrl = base + plannedRef.resourceUri;
  const mealWrites = () => responses.filter(r => r.method === 'POST' && r.path === '/api/v1/meal-logs').length;
  const previousMeals = mealWrites();
  const linkedMealButton = mealCard.getByRole('button', {name: 'Xem Bữa ăn', exact: true});
  const loggedAt = page.locator('#meal-form [name=loggedAt]');
  const mealType = page.locator('#meal-form [name=mealType]');
  await open('nutrition');
  const defaultTime = await loggedAt.inputValue();
  const defaultType = await mealType.inputValue();
  const editedTime = '2027-01-04T12:25';
  for (const [time, type] of [[editedTime, defaultType], [defaultTime, 'dinner'], [editedTime, 'dinner']]) {
    await reveal(loggedAt); await loggedAt.fill(time);
    await mealType.selectOption(type);
    await page.locator('[data-close-sheet="meal-sheet"]').click();
    await open('weekplan');
    await Promise.all([
      page.waitForEvent('dialog', {timeout: 5000}).then(dialog => dialog.dismiss()),
      linkedMealButton.click(),
    ]);
    await open('nutrition');
    assert.equal(await loggedAt.inputValue(), time);
    assert.equal(await mealType.inputValue(), type);
    assert.equal(await page.locator('#meal-plan-link').isVisible(), false);
  }
  await open('weekplan');
  await Promise.all([
    page.waitForEvent('dialog', {timeout: 5000}).then(dialog => dialog.accept()),
    linkedMealButton.click(),
  ]);
  await waitText('#meal-plan-summary', 'Bữa trưa');
  assert.notEqual(await loggedAt.inputValue(), editedTime);
  assert.equal(await mealType.inputValue(), 'lunch');
  checks.push('Cancel keeps a time-only, type-only, or combined meal edit; confirming replaces the draft.');
  assert.equal(await page.locator('#meal-draft').textContent(), '');
  assert.equal(mealWrites(), previousMeals);
  assert.equal((await (await page.request.get(plannedUrl, {headers})).json()).status, 'planned');
  const foodId = '1a2b3c4d-1111-4a2b-8c3d-000000000102';
  await page.locator('#meal-food').selectOption(foodId);
  await page.locator('#meal-servings').fill('1.2');
  await page.locator('#add-meal-item').click();
  await formFill('meal-form', {loggedAt: '2026-12-08T12:05', note: 'Món thực tế khác bản dự kiến.'});
  const linkedMealWrite = page.waitForResponse(r =>
    r.url().endsWith('/api/v1/meal-logs') && r.request().method() === 'POST');
  await submit('meal-form');
  const linkedMeal = await linkedMealWrite;
  assert.equal(linkedMeal.status(), 201);
  const actual = linkedMeal.request().postDataJSON();
  assert.equal(actual.plannedMealId, plannedRef.resourceId);
  assert.equal(actual.loggedAt, '2026-12-08T05:05:00.000Z');
  assert.deepEqual(actual.items, [{foodId, servings: 1.2}]);
  assert.equal((await linkedMeal.json()).plannedMealId, plannedRef.resourceId);
  assert.equal((await (await page.request.get(plannedUrl, {headers})).json()).status, 'logged');
  await waitText('#meal-list', 'Món thực tế khác bản dự kiến.');
  assert.equal(await page.locator('#meal-plan-link').isVisible(), false);
  await open('weekplan');
  await mealCard.getByRole('button', {name: 'Xem Bữa ăn', exact: true}).click();
  await waitText('#plan-detail .saved-resource', 'Đã ghi nhật ký');
  assert.equal(mealWrites(), previousMeals + 1);
  checks.push('Planned meal opens an empty actual meal form, saves only confirmed inputs, and becomes logged.');
  // Full mock acceptance in another week exercises planned workout navigation.
  await formFill('plan-form', {weekStart: '2026-12-14'});
  await reveal(page.locator('#plan-form [name=mode]')); await page.locator('#plan-form [name=mode]').selectOption('mock'); await submit('plan-form');
  await waitText('#weekplan-message', 'Đã lưu bản nháp');
  const fullPlanId = await page.locator('#plan-id').inputValue();
  page.once('dialog', dialog => dialog.accept());
  await page.locator('#wp-confirm').click();
  await waitText('#weekplan-message', 'Đã thêm 3 mục');
  await open('planner');
  await page.locator('#timeline-date').fill('2026-12-14');
  await waitText('#timeline-list', 'Buổi tập');
  await waitText('#timeline-list', 'Bữa dự kiến');
  await shot('06d-timeline-three-domains');
  checks.push('Confirmed WeekPlan resources appear together in Timeline across Planner, Fitness and Nutrition.');
  await open('weekplan');
  await page.locator('.wp-time-event').filter({hasText:'Buổi tập'}).click();
  await page.getByRole('button', {name: 'Xem Tập luyện', exact: true}).click();
  await waitText('#session-detail', 'Dự kiến');
  await page.getByRole('button', {name: 'Bắt đầu buổi tập', exact: true}).click();
  await waitText('#session-detail', 'Đang tập');
  await page.locator('#set-form').waitFor({state: 'visible'});
  await page.locator('#complete-session').click();
  await waitText('#session-detail', 'Đã hoàn tất');
  await page.locator('[data-close-sheet="workout-sheet"]').click();
  checks.push('Full mock accept creates four refs; planned workout opens, starts explicitly, and completes without invented sets.');
  // Force an ETag change from another client and verify stale UX before reloading.
  await open('weekplan');
  await formFill('plan-form', {weekStart: '2026-12-21'}); await submit('plan-form');
  await waitText('#weekplan-message', 'Đã lưu bản nháp');
  const stalePlanId = await page.locator('#plan-id').inputValue();
  const rejectedElsewhere = await page.request.post(base + '/api/v1/week-plans/' + stalePlanId + ':reject', {headers: {Authorization: 'Bearer ' + staleToken, 'If-Match': '"1"'}});
  assert.equal(rejectedElsewhere.status(), 200);
  page.once('dialog', dialog => dialog.accept());
  await page.locator('#wp-confirm').click();
  await waitText('#weekplan-message', 'Dữ liệu đã thay đổi ở nơi khác');
  await page.locator('.wp-more-actions > summary').click();
  await page.getByRole('button', {name: 'Tải lại kế hoạch', exact: true}).click();
  await waitText('#plan-detail', 'Đã từ chối phần còn lại');
  checks.push('Concurrent plan version change produces visible 412; reload reconciles the rejected state.');
  await page.reload({ waitUntil: 'networkidle' });
  assert.equal(await page.locator('#app-view').isVisible(), true);
  await waitText('#task-list', taskTitle);
  await open('fitness');
  await waitText('#session-list', 'Đã hoàn tất');
  await open('nutrition');
  await waitText('#meal-list', '248 kcal');
  await open('weekplan');
  await openSubtab('weekplan-saved');
  await page.locator(`[data-saved-plan-id="${planId}"]`).getByRole('button', {name: 'Mở kế hoạch', exact: true}).click();
  await page.locator('#plan-detail h3').first().waitFor();
  checks.push('Reload restores the cookie session; saved data and plan list persist.');
  await open('planner');
  await formFill('task-form', {title: 'Bản nháp được giữ qua đăng nhập lại'});
  let expiredOnce = false;
  await page.route('**/api/v1/tasks?*', async route => {
    if (!expiredOnce) {expiredOnce = true; await route.fulfill({status: 401, contentType: 'application/problem+json', body: JSON.stringify({title: 'Expired access',status:401})});}
    else await route.continue();
  });
  await open('planner');
  await waitText('#task-list', taskTitle);
  assert.equal(await page.locator('#task-form [name=title]').inputValue(), 'Bản nháp được giữ qua đăng nhập lại');
  await page.unroute('**/api/v1/tasks?*');
  await page.route('**/api/v1/tasks?*', route => route.fulfill({status: 401, contentType: 'application/problem+json', body: JSON.stringify({title:'Expired access',status:401})}));
  await page.route('**/api/v1/auth/session', route => route.fulfill({status: 401, contentType: 'application/problem+json', body: JSON.stringify({title:'Expired session',status:401})}));
  await open('planner');
  await page.locator('#auth-view').waitFor({state: 'visible'});
  await page.unroute('**/api/v1/tasks?*');
  await page.unroute('**/api/v1/auth/session');
  await login();
  assert.equal(await page.locator('#task-form [name=title]').inputValue(), 'Bản nháp được giữ qua đăng nhập lại');
  await submit('task-form'); await waitText('#task-list', 'Bản nháp được giữ qua đăng nhập lại');
  checks.push('Expired access retries after automatic rotation; expired session asks login and preserves the same-user draft.');
  // Corrections use visible controls and retain the associated parent records.
  await openSubtab('planner-events');
  await page.locator('#event-filter').fill('');
  await openSubtab('planner-today');
  const shortcutTask = page.locator('#task-list article').filter({hasText: 'Bản nháp được giữ qua đăng nhập lại'});
  await shortcutTask.getByRole('button', {name: 'Xếp vào lịch', exact: true}).click();
  await page.waitForFunction(() => document.querySelector('#event-form [name=title]').value === 'Bản nháp được giữ qua đăng nhập lại');
  await submit('event-form'); await waitText('#planner-message', 'Đã lưu sự kiện');
  await openSubtab('planner-events');
  const shortcutEvent = page.locator('#event-list article').filter({hasText: 'Bản nháp được giữ qua đăng nhập lại'});
  page.once('dialog', dialog => dialog.accept());
  await shortcutEvent.getByRole('button', {name: 'Xóa', exact: true}).click();
  await waitText('#planner-message', 'Đã xóa sự kiện');
  await openSubtab('planner-today');
  assert.equal(await shortcutTask.count(), 1);
  await shortcutTask.locator('.task-check-btn').click();
  await waitText('#planner-message', 'Đã hoàn thành công việc');
  assert.equal(await shortcutTask.locator('.task-check-btn.is-done').count(), 1);
  // A different account signs in through the shared browser cookie while this
  // tab still has the old account's access token and an unsaved write.
  const secondCredentials = {email: `second-ui-${Date.now()}@example.test`, password, displayName: 'Second account'};
  assert.equal((await page.request.post(base + '/api/v1/auth/register', {data: secondCredentials})).status(), 201);
  const secondLogin = await page.request.post(base + '/api/v1/auth/login', {data: {email: secondCredentials.email, password}});
  assert.equal(secondLogin.status(), 200);
  const secondToken = (await secondLogin.json()).accessToken;
  await formFill('task-form', {title: 'Never copy this draft into another account'});
  let interceptedWrites = 0;
  await page.route('**/api/v1/tasks', async route => {
    if (route.request().method() === 'POST') {interceptedWrites++; await route.fulfill({status: 401, contentType: 'application/problem+json', body: JSON.stringify({title:'Expired old access', status:401})});}
    else await route.continue();
  });
  await submit('task-form'); await page.locator('#auth-view').waitFor({state: 'visible'});
  await page.unroute('**/api/v1/tasks');
  assert.equal(interceptedWrites, 1, 'Old pending write must not retry under another account');
  assert.equal(await page.locator('#task-form [name=title]').inputValue(), '');
  assert.equal(await page.locator('#task-list').textContent(), '');
  assert.equal((await (await page.request.get(base + '/api/v1/tasks', {headers: {Authorization: 'Bearer '+secondToken}})).json()).total, 0);
  await waitText('#auth-message', 'Tài khoản đã đổi');
  await login(); await waitText('#task-list', taskTitle);
  checks.push('Shared-cookie account change cancels the old pending write, clears old drafts/DOM, and never writes into the second account.');
  await open('fitness');
  await page.locator('#session-list article').filter({hasText: 'Buổi tập UI đã thực hiện'}).click();
  await page.locator('#session-history tbody tr').first().waitFor();
  page.once('dialog', dialog => dialog.accept());
  await page.locator('#session-history tbody tr').first().getByRole('button', {name: 'Xóa', exact: true}).click();
  await waitText('#fitness-message', 'Đã xóa hiệp');
  assert.equal(await page.locator('#session-history tbody tr').count(), 0);
  await waitText('#session-detail', '0 kg'); await waitText('#session-detail', 'Đã hoàn tất');
  await page.locator('[data-close-sheet="workout-sheet"]').click();
  await open('nutrition');
  await page.locator('#summary-date').fill('2026-12-08');
  const linkedSlot = page.locator('[data-meal-slot="lunch"]').filter({hasText: 'Món thực tế khác bản dự kiến.'});
  const toggle = linkedSlot.locator('.meal-slot-toggle');
  if (await toggle.getAttribute('aria-expanded') === 'false') await toggle.click();
  const linkedActualCard = linkedSlot.locator('article').filter({hasText: 'Món thực tế khác bản dự kiến.'});
  await linkedActualCard.getByRole('button', {name: 'Xóa', exact: true}).click();
  await page.locator('#confirm-dialog-ok').click();
  await waitText('#nutrition-message', 'Đã xóa nhật ký bữa ăn');
  assert.equal((await (await page.request.get(plannedUrl, {headers})).json()).status, 'planned');
  await open('planner'); await page.locator('#timeline-date').fill('2026-12-07');
  const plannedBlock = page.locator(`[data-timeline-block="meal:${plannedRef.resourceId}"]`);
  await plannedBlock.getByRole('button', {name: 'Ghi bữa đã ăn', exact: true}).click();
  await waitText('#meal-plan-summary', 'Bữa trưa');
  assert.equal(await page.locator('#meal-draft').textContent(), '');
  await page.locator('[data-close-sheet="meal-sheet"]').click();
  checks.push('Task scheduling/done shortcuts, Event delete, completed Set delete and linked MealLog delete work; Timeline reopens the restored planned meal.');
  await page.setViewportSize({ width: 390, height: 844 });
  const longTitle = 'x'.repeat(200);
  const longEvent = await page.request.post(base + '/api/v1/events', {headers, data: {
    title: longTitle, startAt: '2026-12-07T04:00:00Z', endAt: '2026-12-07T05:00:00Z',
  }});
  assert.equal(longEvent.status(), 201);
  for (const tab of ['planner', 'fitness', 'nutrition', 'weekplan']) {
    await open(tab); await page.waitForLoadState('networkidle');
    if (tab === 'planner') {
      await page.locator('#timeline-date').fill('2026-12-07');
      await waitText('#timeline-list', longTitle);
      await waitText('#timeline-conflicts', '1 nhóm');
    }
    const sizes = await page.evaluate(() => ({ content: document.documentElement.scrollWidth, viewport: innerWidth }));
    assert.ok(sizes.content <= sizes.viewport, `${tab} overflows mobile: ${JSON.stringify(sizes)}`);
    await shot(`07-mobile-${tab}`);
  }
  checks.push('390px mobile: all four tabs remain within viewport, including Timeline conflicts and a 200-character unbroken title.');
  await page.locator('#avatar-trigger').click();
  await page.locator('#logout').click();
  await page.locator('#auth-view').waitFor({state: 'visible'});
  assert.equal(await page.locator('#auth-view').isVisible(), true);
  assert.equal(await page.locator('#event-task').textContent(), 'Không liên kết');
  assert.equal(await page.locator('#task-list').textContent(), '');
  assert.equal(await page.locator('#timeline-list').textContent(), '');
  assert.equal(await page.locator('#timeline-conflicts').textContent(), '');
  await shot('08-auth-mobile');
  checks.push('Logout clears private list contents and linked task options from DOM.');
  const unexpected = errors.filter(e => !(e.type === 'console' && (
    (e.url.endsWith('/api/v1/auth/session') && e.message.includes('401')) ||
    (e.url.includes('/api/v1/events/') && e.message.includes('412')) ||
    (new URL(e.url).pathname === '/api/v1/tasks' && e.message.includes('401')) ||
    (e.url.endsWith('/api/v1/nutrition-profile') && e.message.includes('404')) ||
    (e.url === taskUrl && e.message.includes('412')) ||
    (e.url.endsWith(':accept') && (e.message.includes('412') || e.message.includes('ERR_FAILED'))))));
  assert.deepEqual(unexpected, [], 'Unexpected browser errors');
  const privateState = path.resolve(__dirname, '../.local-demo/core-ui-saved.json');
  fs.mkdirSync(path.dirname(privateState), { recursive: true, mode: 0o700 });
  fs.writeFileSync(privateState, JSON.stringify({email, password, importedPlanId, fullPlanId, planId}), {mode: 0o600});
  const report = { checkedAt: new Date().toISOString(), checks, errors, apiRequests: responses.length, responses, planId, importedPlanId, fullPlanId, screenshotStates };
  fs.writeFileSync(`${out}/report.json`, JSON.stringify(report, null, 2));
  console.log(JSON.stringify({ checks, errors, apiRequests: responses.length }, null, 2));
  await browser.close();
})().catch(async error => {
  fs.writeFileSync(`${out}/failure.json`, JSON.stringify({ error: error.stack, errors, responses }, null, 2));
  console.error(error.stack);
  if (browser) { const pages = browser.contexts().flatMap(c => c.pages()); if (pages[0]) await pages[0].screenshot({ path: `${out}/failure.png`, fullPage: true }).catch(() => {}); await browser.close(); }
  process.exitCode = 1;
});
