const test = require("node:test");
const assert = require("node:assert/strict");
const {
  weekDays,
  parts,
  projectDay,
  selectionForPlan,
  shiftRows,
  mondayOf,
  clock,
  activityType,
  weekHighlights,
} = require("./weekplan-timeline.js");

test("mobile overview separates classes, scheduled tasks, training and rest", () => {
  const event = (category, title, hour, kind = "event") => ({
    category, title, kind,
    startAt: new Date(Date.UTC(2026, 11, 16, hour)).toISOString(),
    endAt: new Date(Date.UTC(2026, 11, 16, hour + 1)).toISOString(),
  });
  const run = event(null, "Chạy", 9, "workout");
  const meeting = event("work", "Họp", 8);
  const course = event("study", "Marketing", 10);
  const all = [run, course, event("rest", "Nghỉ", 9), meeting,
    event(null, "Ăn", 9, "meal"), event("study", "Đã xong", 7)];
  assert.deepEqual(weekHighlights(all, Date.UTC(2026, 11, 16, 8)),
    { work: [meeting, run], study: [course] });
  assert.equal(activityType(event("Học tập", "CSDL", 9)), "study");
  assert.equal(activityType(event("", "Học toán", 9)), "study");
  assert.equal(activityType(event("work", "Học quy trình", 9)), "work");
  assert.deepEqual(weekHighlights(all, Date.UTC(2026, 11, 16, 11)), {work: [], study: []});
});

test("study shifts use local half-open boundaries, keeping lunch and evening", () => {
  const day = "2026-12-21";
  assert.equal(mondayOf("2026-12-27"), day);
  const rows = shiftRows([day], [
    ["07:00", "09:50"], ["10:00", "12:30"], ["12:30", "12:55"],
    ["13:20", "16:10"], ["16:20", "19:00"], ["19:00", "20:00"],
  ].map(([a, b], id) => ({ id, startAt: day + "T" + a + ":00+07:00",
    endAt: day + "T" + b + ":00+07:00" })), "Asia/Ho_Chi_Minh");
  assert.deepEqual(rows.map(r => [r.label, clock(r.from), clock(r.to)]), [
    ["Ca 1","07:00","09:50"], ["Ca 2","10:00","12:30"], ["Trưa","12:30","13:20"],
    ["Ca 3","13:20","16:10"], ["Ca 4","16:20","19:00"], ["Tối","19:00","24:00"],
  ]);
  assert.deepEqual(rows.map(r => r.cells[0].map(e => e.id)), [[0],[1],[2],[3],[4],[5]]);
});
test("cross-shift and overnight entries never leave a false empty cell", () => {
  const rows = shiftRows(["2026-12-21", "2026-12-22"], [
    {id:1, startAt:"2026-12-21T09:15Z", endAt:"2026-12-21T10:15Z"},
    {id:2, startAt:"2026-12-21T23:30Z", endAt:"2026-12-22T07:30Z"},
  ], "UTC");
  assert.deepEqual(rows.map(row => row.cells.map(cell => cell.length)),
    [[0,1],[1,1],[1,0],[0,0],[0,0],[1,0]]);
});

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
