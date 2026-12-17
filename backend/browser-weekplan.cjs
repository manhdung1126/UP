const assert = require('node:assert/strict');

// The composer now starts with busy-time review and AI. Import and mock
// drafts are still supported through the API and the saved-plan lookup.
async function openPlan(page, id) {
  await page.locator('[data-page=weekplan]').click();
  await page.locator('[data-subtab=weekplan-saved]').click();
  const lookup = page.locator('details:has(#read-plan-form)');
  if (!await lookup.evaluate(el => el.open)) await lookup.locator('summary').click();
  await page.locator('#plan-id').fill(id);
  await page.locator('#read-plan-form button[type=submit]').click();
  await page.locator('#weekplan-review').waitFor();
}

async function createPlan(page, base, headers, weekStart, options = {}) {
  const response = await page.request.post(base + '/api/v1/week-plans', {
    headers, data: {weekStart, mode: 'mock', goals: {
      focus: 'UI regression', workoutDaysPerWeek: 3, maxStudyHoursPerDay: 4,
    }, ...options},
  });
  assert.equal(response.status(), 201, await response.text());
  const plan = await response.json();
  await openPlan(page, plan.id);
  return plan;
}
module.exports = {createPlan, openPlan};
