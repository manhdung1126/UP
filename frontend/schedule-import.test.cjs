const test = require("node:test");
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {parseCsv} = require("./schedule-import.js");
const week = "2026-12-21";

test("downloadable Vietnamese CSV imports weekdays, study/work and full-day rest", () => {
  const slots = parseCsv(readFileSync(__dirname + "/schedule-template.csv","utf8"),week);
  assert.deepEqual(slots.map(s => [s.weekday,s.start,s.end,s.calendarType]),[
    [1,"07:00","09:50","study"],[4,"13:20","16:10","work"],[7,"00:00","24:00","rest"],
  ]);
});
test("Excel BOM and semicolons preserve quoted delimiters, escaped quotes and line breaks", () => {
  const csv = '\uFEFFThứ;Bắt đầu;Kết thúc;Tên lịch\r\nThứ 3;7:00;9:50;"Học; \"\"SOA\"\"\nnhóm"\r\n';
  assert.deepEqual(parseCsv(csv,week),[{weekday:2,start:"07:00",end:"09:50",title:'Học; "SOA" nhóm',calendarType:"busy"}]);
});
test("date-based exports select only the chosen week and support local formatted dates", () => {
  const rows = parseCsv("date,start,end,title\n2026-12-28,7:00,8:00,Other week\n23/12/2026,08:00:00,09:00:00,Exam",week);
  assert.equal(rows.length,1); assert.equal(rows[0].weekday,3); assert.equal(rows[0].title,"Exam");
});
test("ISO weekday header differs from Vietnamese Thứ numbers; CN stays Sunday", () => {
  assert.equal(parseCsv("weekday,start,end\n2,7h00,08:00",week)[0].weekday,2);
  assert.equal(parseCsv("Thứ,start,end\n2,7,8",week)[0].weekday,1);
  assert.equal(parseCsv("Thứ,start,end\nCN,18:00,00:00",week)[0].end,"24:00");
});
test("malformed or impossible input is rejected before any partial import", () => {
  for (const csv of [
    "name,when\nBad,Tomorrow", "weekday,start,end\n8,7:00,8:00",
    "weekday,start,end\n1,25:00,26:00", "weekday,start,end\n1,07:60,08:00",
    "weekday,start,end\n1,19:00,02:00", "weekday,start,end\n1,07:00",
    'weekday,start,end,title\n1,7:00,8:00,"Unclosed',
    "date,start,end\n2026-12-28,7:00,8:00",
    "date,start,end\n2026-12-99,7:00,8:00",
    "date,start,end\n2026-02-30,7:00,8:00",
  ]) assert.throws(() => parseCsv(csv,week));
});
test("oversized imports and excessive weekly intervals are bounded", () => {
  assert.throws(() => parseCsv("x".repeat(128*1024+1),week));
  assert.throws(() => parseCsv("weekday,start,end\n"+"1,7:00,8:00\n".repeat(81),week));
});
