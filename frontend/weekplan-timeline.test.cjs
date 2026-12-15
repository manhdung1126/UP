const test = require("node:test");
const assert = require("node:assert/strict");
const {
  weekDays,
  parts,
  projectDay,
  selectionForPlan,
} = require("./weekplan-timeline.js");

test("week navigation includes seven dates across month and year boundaries", () => {
  assert.deepEqual(weekDays("2026-12-28"), [
    "2026-12-28",
    "2026-12-29",
    "2026-12-30",
    "2026-12-31",
    "2027-01-01",
    "2027-01-02",
    "2027-01-03",
  ]);
});
test("account timezone determines the day and exact vertical position", () => {
  assert.deepEqual(parts("2026-12-20T18:30:00Z", "Asia/Ho_Chi_Minh"), {
    date: "2026-12-21",
    minute: 90,
  });
});
test("overnight events are clipped and midnight does not create phantom next-day blocks", () => {
  const events = [
    {
      id: "night",
      startAt: "2026-12-21T16:00:00Z",
      endAt: "2026-12-21T18:00:00Z",
    },
  ];
  assert.equal(
    projectDay(events, "2026-12-21", "Asia/Ho_Chi_Minh")[0].to,
    1440,
  );
  assert.equal(projectDay(events, "2026-12-22", "Asia/Ho_Chi_Minh")[0].from, 0);
  events[0].endAt = "2026-12-21T17:00:00Z";
  assert.equal(projectDay(events, "2026-12-22", "Asia/Ho_Chi_Minh").length, 0);
});
test("overlapping existing events get separate lanes without shifting times", () => {
  const events = [
    { id: "a", startAt: "2026-12-21T09:00:00Z", endAt: "2026-12-21T10:30:00Z" },
    { id: "b", startAt: "2026-12-21T09:30:00Z", endAt: "2026-12-21T10:00:00Z" },
  ];
  const result = projectDay(events, "2026-12-21", "UTC");
  assert.equal(result[0].from, 540);
  assert.equal(result[1].from, 570);
  assert.equal(result[0].columns, 2);
  assert.notEqual(result[0].column, result[1].column);
});
test("events outside a selected empty day remain absent", () => {
  assert.deepEqual(
    projectDay(
      [{ startAt: "2026-12-21T09:00:00Z", endAt: "2026-12-21T10:00:00Z" }],
      "2026-12-27",
      "UTC",
    ),
    [],
  );
});

test("imported items are selected when an awaiting-input plan gains its first items", () => {
  assert.deepEqual(
    [
      ...selectionForPlan(
        { id: "plan", items: [] },
        { id: "plan", items: [{ id: "new", accepted: false }] },
        new Set(),
      ),
    ],
    ["new"],
  );
});
test("reload keeps deselected items deselected and removes accepted items", () => {
  const previous = {
    id: "plan",
    items: [{ id: "a" }, { id: "b" }, { id: "c" }],
  };
  const next = {
    id: "plan",
    items: [
      { id: "a", accepted: true },
      { id: "b", accepted: false },
      { id: "c", accepted: false },
    ],
  };
  assert.deepEqual(
    [...selectionForPlan(previous, next, new Set(["a", "c"]))],
    ["c"],
  );
});
test("opening another plan selects its remaining activities", () => {
  assert.deepEqual(
    [
      ...selectionForPlan(
        { id: "old", items: [{ id: "a" }] },
        { id: "new", items: [{ id: "b", accepted: false }] },
        new Set(["a"]),
      ),
    ],
    ["b"],
  );
});
