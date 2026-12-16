/* Local CSV import: only reviewed intervals are shared with the planning AI. */
(function (root) {
  "use strict";
  const normalize = (s) => String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/đ/g, "d").replace(/[^a-z0-9]/g, "");
  function rowsFromCsv(text) {
    if (text.length > 128 * 1024) throw new Error("CSV quá lớn. Chọn tệp dưới 128 KB.");
    text = text.replace(/^\uFEFF/, "");
    const firstLine = text.split(/\r?\n/, 1)[0];
    const delimiter = [",", ";", "\t"].sort((a, b) => firstLine.split(b).length - firstLine.split(a).length)[0];
    const rows = [];
    let row = [], field = "", quoted = false;
    for (let i = 0; i <= text.length; i++) {
      const char = text[i];
      if (char === '"') {
        if (quoted && text[i + 1] === '"') { field += '"'; i++; }
        else if (quoted || !field.trim()) quoted = !quoted;
        else throw new Error("CSV có dấu ngoặc kép chưa đúng.");
      } else if (!quoted && (char === delimiter || char === "\n" || char === undefined)) {
        row.push(field.trim()); field = "";
        if (char !== delimiter) {
          if (row.some(Boolean)) rows.push(row);
          row = [];
        }
      } else if (char !== undefined && (char !== "\r" || quoted)) field += char;
    }
    if (quoted) throw new Error("CSV có ô chưa đóng ngoặc kép.");
    return rows;
  }
  function csvTime(value, end = false) {
    const match = String(value).trim().match(/^(\d{1,2})(?:[:h](\d{2}))?(?::00)?$/);
    if (!match) throw new Error("Giờ trong CSV cần có dạng 07:00.");
    let hour = Number(match[1]), minute = Number(match[2] || 0);
    if (end && hour === 0 && minute === 0) hour = 24;
    if (minute > 59 || hour > (end ? 24 : 23) || (hour === 24 && minute)) throw new Error("Giờ trong CSV không hợp lệ.");
    return String(hour).padStart(2, "0") + ":" + String(minute).padStart(2, "0");
  }
  function parseCsv(text, weekStart) {
    const rows = rowsFromCsv(text);
    if (rows.length < 2) throw new Error("CSV chưa có lịch bận.");
    const headers = rows.shift().map(normalize);
    const column = (...names) => headers.findIndex((h) => names.includes(h));
    const dayCol = column("weekday", "dayofweek", "thu"), dateCol = column("date", "daydate", "ngay");
    const startCol = column("start", "starttime", "batdau", "giobatdau"), endCol = column("end", "endtime", "ketthuc", "gioketthuc", "hetban");
    const titleCol = column("title", "subject", "tenlich", "ten", "monhoc", "congviec"), typeCol = column("calendartype", "type", "category", "loailich", "loai");
    if ((dayCol < 0 && dateCol < 0) || startCol < 0 || endCol < 0) throw new Error("CSV cần các cột Thứ, Bắt đầu, Kết thúc. Bạn có thể tải Mẫu CSV.");
    const days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
    const names = ["thuhai", "thuba", "thutu", "thunam", "thusau", "thubay", "chunhat"];
    const week = Array.from({length:7}, (_, i) => { const d = new Date(weekStart + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + i); return d.toISOString().slice(0, 10); });
    const slots = [];
    for (const [index, row] of rows.entries()) {
      if (row.length !== headers.length) throw new Error(`Dòng ${index + 2} có số cột chưa đúng.`);
      let weekday;
      if (dateCol >= 0 && row[dateCol]) {
        let date = row[dateCol];
        if (/^\d{2}\/\d{2}\/\d{4}$/.test(date)) date = date.split("/").reverse().join("-");
        if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) throw new Error(`Ngày ở dòng ${index + 2} cần có dạng YYYY-MM-DD hoặc DD/MM/YYYY.`);
        const stamp = Date.parse(date + "T12:00:00Z");
        if (!Number.isFinite(stamp) || new Date(stamp).toISOString().slice(0,10) !== date) throw new Error(`Ngày ở dòng ${index + 2} không hợp lệ.`);
        weekday = week.indexOf(date) + 1;
        if (!weekday) continue;
      } else {
        const day = normalize(row[dayCol]);
        if (days.includes(day)) weekday = days.indexOf(day) + 1;
        else if (names.includes(day)) weekday = names.indexOf(day) + 1;
        else if (day === "cn") weekday = 7;
        else if (/^(thu|t)[2-7]$/.test(day)) weekday = Number(day.match(/[2-7]$/)[0]) - 1;
        else if (/^[1-7]$/.test(day) && headers[dayCol] !== "thu") weekday = Number(day);
        else if (/^[2-7]$/.test(day) && headers[dayCol] === "thu") weekday = Number(day) - 1;
        else throw new Error(`Thứ ở dòng ${index + 2} chưa rõ. Dùng Thứ 2–Thứ 7 hoặc CN.`);
      }
      const start = csvTime(row[startCol]), end = csvTime(row[endCol], true);
      if (start >= end) throw new Error(`Dòng ${index + 2}: giờ kết thúc phải sau giờ bắt đầu; tách ca qua đêm tại 00:00.`);
      const type = typeCol < 0 ? "" : normalize(row[typeCol]);
      const types = {study:"study", lichhoc:"study", hoc:"study", work:"work", congviec:"work", lamviec:"work", rest:"rest", nghingoi:"rest", nghi:"rest", busy:"busy", lichban:"busy", "":"busy"};
      if (!Object.hasOwn(types,type)) throw new Error(`Loại lịch ở dòng ${index + 2} chưa đúng: lịch học, công việc hoặc nghỉ ngơi.`);
      const title = titleCol < 0 ? "" : row[titleCol].replace(/\s+/g, " ").trim();
      if (title.length > 120) throw new Error(`Tên lịch ở dòng ${index + 2} dài quá 120 ký tự.`);
      slots.push({weekday, start, end, title: title || null, calendarType:types[type]});
      if (slots.length > 80) throw new Error("CSV có quá 80 khoảng bận trong tuần.");
    }
    if (!slots.length) throw new Error("CSV không có lịch trong tuần đã chọn.");
    return slots;
  }
  const api = {parseCsv};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.UPScheduleImport = api;
})(typeof window !== "undefined" ? window : globalThis);
