/* Calendar math uses the account timezone, independent of the browser timezone. */
(function (root) {
  "use strict";
  const formatters = new Map();
  function parts(value, zone) {
    if (!formatters.has(zone))
      formatters.set(zone, new Intl.DateTimeFormat("en-CA", {
        timeZone: zone,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23",
      }));
    const p = Object.fromEntries(
      formatters.get(zone)
        .formatToParts(new Date(value))
        .map((x) => [x.type, x.value]),
    );
    return {
      date: `${p.year}-${p.month}-${p.day}`,
      minute: Number(p.hour) * 60 + Number(p.minute),
    };
  }
  function weekDays(start) {
    return Array.from({ length: 7 }, (_, i) => {
      const d = new Date(start + "T12:00:00Z");
      d.setUTCDate(d.getUTCDate() + i);
      return d.toISOString().slice(0, 10);
    });
  }
  function projectDay(events, day, zone) {
    const projected = events
      .flatMap((event) => {
        const start = parts(event.startAt, zone),
          end = parts(event.endAt, zone);
        if (
          start.date > day ||
          end.date < day ||
          (end.date === day && end.minute === 0)
        )
          return [];
        const from = start.date < day ? 0 : start.minute;
        const to = end.date > day ? 1440 : end.minute;
        // During a DST fold the actual interval can advance while wall time repeats.
        if (to <= from)
          return [{ ...event, from, to: from + 1, repeatedHour: true }];
        return [{ ...event, from, to }];
      })
      .sort((a, b) => a.from - b.from || b.to - a.to);
    let group = [],
      ends = [],
      edge = -1;
    const finish = () =>
      group.forEach((event) => {
        event.columns = ends.length;
      });
    for (const event of projected) {
      if (event.from >= edge) {
        finish();
        group = [];
        ends = [];
        edge = -1;
      }
      let column = ends.findIndex((end) => end <= event.from);
      if (column < 0) column = ends.length;
      ends[column] = event.to;
      event.column = column;
      group.push(event);
      edge = Math.max(edge, event.to);
    }
    finish();
    return projected;
  }
  function selectionForPlan(previous, next, selected) {
    const same = previous?.id === next.id;
    const known = new Set(same ? previous.items.map((item) => item.id) : []);
    return new Set(
      next.items
        .filter(
          (item) =>
            !item.accepted &&
            (!same || !known.has(item.id) || selected.has(item.id)),
        )
        .map((item) => item.id),
    );
  }
  function mondayOf(day) {
    const d = new Date(day + "T12:00:00Z");
    d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7));
    return d.toISOString().slice(0, 10);
  }
  function clock(minutes) {
    return [Math.floor(minutes / 60), minutes % 60]
      .map((value) => String(value).padStart(2, "0")).join(":");
  }
  // Half-open intervals. Keep real times, including breaks and overnight events.
  const shifts = [
    ["Sớm", 0, 420, true],
    ["Ca 1", 420, 590],
    ["Giữa ca", 590, 600, true],
    ["Ca 2", 600, 750],
    ["Trưa", 750, 800, true],
    ["Ca 3", 800, 970],
    ["Giữa ca", 970, 980, true],
    ["Ca 4", 980, 1140],
    ["Tối", 1140, 1440],
  ];
  function shiftRows(days, events, zone) {
    const projected = days.map((day) => projectDay(events, day, zone));
    return shifts.flatMap(([label, from, to, optional]) => {
      const cells = projected.map((entries) =>
        entries.filter((event) => event.from < to && event.to > from),
      );
      // A break needs its own row only when something starts in that break.
      if (optional && !cells.some((cell) => cell.some((e) => e.from >= from)))
        return [];
      return [{ label, from, to, cells }];
    });
  }
  function activityType(block) {
    if (block.kind !== "event") return block.kind;
    const clean = (value) => (value || "").normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
    const category = clean(block.category);
    if (/^(study|class|school|hoc|hoc tap|lich hoc|mon hoc|lop hoc)$/.test(category)) return "study";
    if (/^(rest|nghi|nghi ngoi)$/.test(category)) return "rest";
    if (!category && /^(lich hoc|lop hoc|hoc|tiet hoc|buoi hoc)\b/.test(clean(block.title))) return "study";
    return "work";
  }
  function weekHighlights(blocks, now) {
    const upcoming = blocks.filter((b) => Date.parse(b.endAt) > now)
      .sort((a, b) => Date.parse(a.startAt) - Date.parse(b.startAt));
    return {
      work: upcoming.filter((b) => ["work", "workout"].includes(activityType(b))),
      study: upcoming.filter((b) => activityType(b) === "study"),
    };
  }
  const api = { parts, weekDays, projectDay, selectionForPlan, mondayOf, clock,
    shiftRows, activityType, weekHighlights };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.UPWeekTimeline = api;
})(typeof window !== "undefined" ? window : globalThis);
