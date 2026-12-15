/* Calendar math uses the account timezone, independent of the browser timezone. */
(function (root) {
  "use strict";
  function parts(value, zone) {
    const p = Object.fromEntries(
      new Intl.DateTimeFormat("en-CA", {
        timeZone: zone,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23",
      })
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
  const api = { parts, weekDays, projectDay, selectionForPlan };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.UPWeekTimeline = api;
})(typeof window !== "undefined" ? window : globalThis);
