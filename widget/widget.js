// AI limits left: percent left in the short and the weekly limit of each AI plan. ai_limits.py on your own computer reads them and sends only
// names, percentages, reset times and the count of banked resets. "python ai_limits.py widget" writes a copy of this file with your address in it.
const SOURCE = "https://ntfy.sh/YOUR-ADDRESS/json?poll=1&since=latest", ASK = "https://ntfy.sh/YOUR-ADDRESS-ask";
const HOUR = 3600000, STALE = HOUR, LOW = 20, PER_PAGE = 3, ROOM = { medium: 4, large: 8, extraLarge: 12, extraWide: 12 };
const FULL = { maxWidth: "infinity", maxHeight: "infinity" }, LEFT = { maxWidth: "infinity", frameAlign: "leading" };
const GROUND = { light: "#E0C8FE", dark: "#2E1C41" }, WELL = { light: "#C39AF5", dark: "#533872" }, INK = { light: "#261736", dark: "#F5EEFF" };
const GRAY = { light: "#261736BF", dark: "#F5EEFFB8" }, ACCENT = { light: "#5D258B", dark: "#D7B6FF" }, ALERT = { light: "#A3123A", dark: "#FF9DAE" };
const ROOT = { containerBackground: { linear: [GROUND, GROUND] }, tint: ACCENT, color: INK, design: "rounded", lineGap: 3, padding: 4, ...FULL };
const t = (s, font, weight, o = {}) => Text(String(s), { font, weight, color: INK, lineLimit: 1, ...o });
const second = (s, font = 15, o = {}) => t(s, font, "regular", { color: GRAY, ...o });

// What a window shows now. Once its reset time has passed, the window is full again.
const windowNow = (w, now) => (!w ? null : w.reset && w.reset <= now ? { ...w, left: 100, reset: null } : w);
const away = d => (d.error === "signin" || d.error === "missing" ? 1 : 0);   // what is not signed in stands last
const read = ctx => [...ctx.state.list].sort((a, b) => away(a) - away(b)).map(d => {
  const all = d.windows.map(w => windowNow(w, ctx.now));
  const short = all.find(w => w.minutes <= 1440) || null, long = all.find(w => w.minutes > 1440) || null;
  return { id: d.id, name: d.name, tool: d.tool, error: d.error || "", banked: d.banked ?? null, main: short || long, other: short ? long : null };
});
// As many services on a page as fit (ROOM), in small 3. The pace has pages of its own after them, but in the 2 largest sizes up to 3 services have it beside or below.
// A button turns the page, in small a tap on the widget. The Lock Screen shows the 3 with the least left.
const pageOf = ctx => { const all = read(ctx), f = ctx.family, size = ROOM[f] || PER_PAGE, n = Math.max(1, Math.ceil(all.length / size)), apart = f === "large" || (f.startsWith("extra") && all.length > PER_PAGE);
  const pages = apart ? 2 * n : n, page = (ctx.state.view?.[f] || 0) % pages, i = page % n;
  return { pages, page, apart, pace: page >= n, count: all.length, list: all.slice(i * size, (i + 1) * size) }; };
const lowest = ctx => { const all = read(ctx); return all.length <= PER_PAGE ? all : [...all].sort((a, b) => (a.main ? a.main.left : 101) - (b.main ? b.main.left : 101)).slice(0, PER_PAGE); };
const span = w => (w.minutes <= 1440 ? Math.round(w.minutes / 60) + "-hour" : w.minutes <= 10080 ? "Week" : "Month");
const clock = (ctx, at) => {
  const o = { timeZone: ctx.timeZone, hour: "numeric", minute: "2-digit", hour12: ctx.units?.hours !== 24 }, day = ms => new Intl.DateTimeFormat("en-CA", { timeZone: ctx.timeZone }).format(new Date(ms));
  return new Intl.DateTimeFormat(ctx.locale, day(at) === day(ctx.now) ? o : { ...o, weekday: "short" }).format(new Date(at));
};
// The 5-hour window resets within hours: its time says it all. A longer one needs its date.
const part = (ctx, at, o) => new Intl.DateTimeFormat(ctx.locale, { timeZone: ctx.timeZone, ...o }).format(new Date(at));
const date = (ctx, at) => part(ctx, at, { month: "short", day: "numeric" });
const moment = (ctx, w) => (!w.reset ? "Not started" : w.minutes <= 1440 ? clock(ctx, w.reset) : date(ctx, w.reset) + ", " + part(ctx, w.reset, { hour: "numeric", minute: "2-digit", hour12: ctx.units?.hours !== 24 }));
// Small and medium are narrow: the date in digits.
const brief = (ctx, w) => (!w.reset || w.minutes <= 1440 ? moment(ctx, w) : part(ctx, w.reset, { month: "numeric", day: "numeric" }) + " " + part(ctx, w.reset, { hour: "numeric", minute: "2-digit", hour12: ctx.units?.hours !== 24 }));
const soon = (ctx, s) => (s.main.reset && s.other && s.other.reset ? brief(ctx, s.main) + ", " + part(ctx, s.other.reset, { month: "numeric", day: "numeric" }) : brief(ctx, s.main.reset || !s.other ? s.main : s.other));
const resets = (ctx, w) => (w.reset ? "Resets " + moment(ctx, w) : "Not started");
const tone = w => (w.left <= LOW ? ALERT : ACCENT);
const isOld = ctx => ctx.now - ctx.state.at > STALE;
const why = s => (s.error === "signin" ? "Signed out" : s.error === "missing" ? "Not set up" : "No reading");

// The motif: a flat battery, filled from the left with what remains.
const battery = (w, width, height) => { const body = width - 6, fill = w ? Math.round(body * w.left / 100) : 0;
  return HStack({ spacing: 2, width, height, label: w ? w.left + " percent left" : "Empty" },
    ZStack({ align: "leading", width: body, height, cornerRadius: Math.min(8, height / 3) }, Rectangle({ fill: WELL, width: body, height }), fill ? Rectangle({ fill: tone(w), width: fill, height, accentable: true }) : null),
    RoundedRectangle({ radius: 2, fill: WELL, width: 4, height: Math.round(height / 2) })); };
const bar = (w, width, height) => ZStack({ align: "leading", width, height, clip: "capsule" }, Rectangle({ fill: WELL, width, height }), w.left > 0 ? Rectangle({ fill: tone(w), width: Math.max(height, Math.round(width * w.left / 100)), height }) : null);
const percent = (w, font, mark = 17) => HStack({ spacing: 4 }, t(w.left + "%", font, "bold", { contentTransition: "numericText", accentable: true, fixedSize: true }), w.left <= LOW ? Icon("warning", { label: "Low", font: mark, style: "fill", color: ALERT }) : null);
const age = (ctx, font) => (isOld(ctx) ? Text({ date: ctx.state.at, style: "relative" }, { font, color: GRAY, lineLimit: 1, fixedSize: true }) : null);
const old = (ctx, font = 17) => (isOld(ctx) ? Icon("cloud-slash", { label: "Old reading", font, color: GRAY }) : null);
const refresh = ctx => Button({ action: "refresh" }, Icon(ctx.state.silent ? "cloud-slash" : "arrow-clockwise", { label: ctx.state.silent ? "No answer, refresh again" : "Refresh", font: 17, color: GRAY, width: 32, height: 32, frameAlign: "topTrailing" }));
const next = last => Button({ action: "next" }, Icon(last ? "caret-left" : "caret-right", { label: last ? "First page" : "Next page", font: 17, color: GRAY, width: 32, height: 32, frameAlign: "topTrailing" }));
// Banked resets: a full ticket and a bold count if there are any, an empty ticket and 0 if not. Only for a service that reports them.
const banked = (s, words) => { if (s.banked == null) return null; const some = s.banked > 0, color = some ? ACCENT : GRAY;
  return HStack({ spacing: 2, label: s.banked + (s.banked === 1 ? " banked reset" : " banked resets") }, Icon("ticket", { font: 13, color, style: some ? "fill" : "bold" }),
    t(s.banked + (words ? " banked" : ""), 13, some ? "bold" : "regular", { color, fixedSize: true })); };
const resetIcon = () => Icon("clock-clockwise", { label: "Resets", font: 13, color: GRAY });

// Large: one block for each service.
const block = (ctx, s, width) => VStack({ align: "leading", spacing: 4, width, height: 86, frameAlign: "topLeading" },
  HStack({ spacing: 8, height: 42, width }, VStack({ align: "leading", spacing: 8, ...LEFT },
    HStack({ spacing: 8 }, t(s.name, 15, "semibold", { fixedSize: true }), isOld(ctx) ? age(ctx, 15) : s.tool ? second(s.tool, 15, { fixedSize: true }) : null, banked(s, !isOld(ctx))),
    second(s.main ? span(s.main) + (s.main.reset ? " resets " + moment(ctx, s.main) : " limit") : "Check it on your computer", 13)), s.main ? percent(s.main, 28) : t(why(s), 17, "bold", { fixedSize: true })),
  battery(s.main, width, 12), s.other ? bar(s.other, width, 4) : null,
  s.other ? HStack({ spacing: 8, width }, t(span(s.other) + " " + s.other.left + "% left", 13, "semibold", LEFT), second(resets(ctx, s.other), 13, { fixedSize: true })) : s.main ? second("No other limit", 13) : null);

// Is the week used up faster than it passes?
const pace = (ctx, s) => {
  if (!s.main) return { head: s.name + ": " + why(s).toLowerCase(), line: "Check it on your computer", used: 0, gone: 0, brief: why(s).toLowerCase() };
  const w = [s.main, s.other].find(x => x && x.minutes > 1440); if (!w || !w.reset) return { head: s.name + ": no pace yet", line: "Starts with your next use", used: 0, gone: 0, brief: "no pace yet" };
  const length = w.minutes * 60000, gone = Math.min(1, Math.max(0, 1 - (w.reset - ctx.now) / length)), used = 1 - w.left / 100, name = span(w).toLowerCase();
  const line = Math.round(used * 100) + "% used, " + Math.round(gone * 100) + "% of " + name + " gone";
  if (w.left <= 0) return { head: s.name + " is used up", brief: "used up", line, used, gone, late: true };
  const end = used > 0 ? ctx.now + (w.left / 100) / used * gone * length : Infinity;
  const day = end < Infinity ? part(ctx, end, { weekday: "short" }) : "";
  if (gone > 0.05 && used > gone + 0.03 && end < w.reset) return { head: s.name + " runs out " + day, brief: "out " + day, line, used, gone, late: true };
  return { head: s.name + " lasts the " + name, brief: "lasts", line, used, gone };
};
const paceRow = (ctx, s, width, height, words) => { const p = pace(ctx, s), share = v => Math.round(width * v), fit = { fontWidth: width > 200 ? "standard" : "condensed", minScale: 0.7 };
  return VStack({ align: "leading", spacing: 6, width }, HStack({ spacing: 6, height: 18 }, t(width > 200 ? p.head : s.name + ": " + p.brief, 15, "semibold", fit), p.late ? Icon("warning", { label: "Too fast", font: 17, style: "fill", color: ALERT }) : null),
    ZStack({ align: "leading", width, height, label: "Used against time gone" }, Rectangle({ fill: WELL, width, height, cornerRadius: 4 }), p.used > 0 ? Rectangle({ fill: p.late ? ALERT : ACCENT, width: Math.max(8, share(p.used)), height, cornerRadius: 4 }) : null,
      p.gone > 0 ? Rectangle({ fill: INK, width: 3, height, offset: { x: Math.min(width - 3, share(p.gone)) } }) : null),
    words ? second(p.line, 13, fit) : null); };

// Small: name and percent, the levels, then when they reset: the 5-hour time and the week's date.
const smallRow = (ctx, s, i, W) => VStack({ align: "leading", spacing: 1, height: 40, width: W, frameAlign: "topLeading" },
  HStack({ spacing: 4, width: W, height: 16 }, t(s.name, 13, "semibold", { fontWidth: s.name.length > 8 ? "condensed" : "standard", minScale: 0.7, ...LEFT }), i === 0 && s.main ? old(ctx) : null, s.main ? percent(s.main, 13, 13) : second(why(s), 13, { fontWidth: "condensed", fixedSize: true })),
  battery(s.main, W, 5), s.other ? bar(s.other, W, 2) : null,
  s.main ? HStack({ spacing: 3, width: W, height: 16 }, second(soon(ctx, s), 13, { fontWidth: "condensed", minScale: 0.8, ...LEFT }), banked(s, false)) : null);

// Medium: one column for each service. Under each level stands its reset.
const column = (ctx, s, i, w, corner) => VStack({ align: "leading", spacing: 0, width: w, height: 122, frameAlign: "topLeading" },
  HStack({ spacing: 4, height: 18, width: corner ? w - 32 : w }, t(s.name, 15, "semibold", { fontWidth: s.name.length > 8 ? "condensed" : "standard", minScale: 0.7, ...LEFT }), i === 0 ? old(ctx) : null),
  HStack({ height: 34 }, s.main ? percent(s.main, 28) : t(why(s), 15, "bold", { fontWidth: "condensed", minScale: 0.7, width: w, frameAlign: "leading" })),
  battery(s.main, w, 10),
  s.main ? HStack({ spacing: 3, height: 16, width: w, margin: { top: 2 } }, s.main.minutes <= 1440 ? resetIcon() : null, second(brief(ctx, s.main), 13, { fontWidth: "condensed", minScale: 0.65, ...LEFT })) : null,
  s.other ? HStack({ margin: { top: 3 } }, bar(s.other, w, 4)) : null,
  s.main ? HStack({ spacing: 3, width: w, height: 16, margin: { top: s.other ? 2 : 0 } }, second(s.other ? span(s.other) + " " + s.other.left + "%" : span(s.main), 13, { fontWidth: "condensed", minScale: 0.7, ...LEFT }), banked(s, false)) : null,
  s.other ? second(brief(ctx, s.other), 13, { fontWidth: "condensed", minScale: 0.65, width: w, frameAlign: "leading", height: 16 }) : null);

// 4 services on 1 page: a cell for each, 2 by 2 in medium, below each other in large.
const cell = (ctx, s, i, w, corner) => { const wide = w > 200, when = x => (wide ? moment(ctx, x) : w < 130 && x.minutes > 1440 ? part(ctx, x.reset, { month: "numeric", day: "numeric" }) : brief(ctx, x)), fit = { fontWidth: wide ? "standard" : "condensed", minScale: wide ? 0.7 : 0.65 };
  return VStack({ align: "leading", spacing: 0, width: w, height: 58, frameAlign: "topLeading" },
    HStack({ spacing: wide ? 6 : 4, height: 20, width: corner ? w - 32 : w }, t(s.name, 15, "semibold", { fontWidth: s.name.length > 8 ? "condensed" : "standard", minScale: 0.6, layoutPriority: 1 }), s.main ? percent(s.main, 17, 13) : second(why(s), 13, { fontWidth: "condensed", minScale: 0.7 }), i === 0 ? old(ctx, 13) : null, Spacer({ minLength: 0 })),
    battery(s.main, w, 8),
    s.main ? HStack({ spacing: 4, height: 15, width: w }, second(span(s.main) + (s.main.reset ? (wide ? " resets " : ", ") + when(s.main) : " not started"), 13, { ...fit, ...LEFT }), banked(s, false)) : null,
    s.other ? HStack({ height: 15, width: w }, second(span(s.other) + " " + s.other.left + "%, " + (s.other.reset ? (wide ? "resets " : "") + when(s.other) : "not started"), 13, { ...fit, ...LEFT, color: s.other.left <= LOW ? ALERT : GRAY })) : null); };

// A page of equal parts, h high, in 1 to 3 columns, spread over the room H.
const board = (list, cols, W, H, h, draw) => { const gap = cols > 1 ? 14 : 0, w = Math.floor((W - gap * (cols - 1)) / cols), rows = Math.ceil(list.length / cols), space = Math.min(22, Math.floor((H - rows * h) / Math.max(1, rows - 1)));
  return VStack({ align: "leading", spacing: space }, Array.from({ length: rows }, (_, r) => HStack({ align: "top", spacing: gap }, list.slice(r * cols, (r + 1) * cols).map((s, k) => draw(s, r * cols + k, w))))); };
// Large sizes: full blocks while they fit, then cells, then cells side by side.
const accounts = (ctx, list, W, H) => { const f = ctx.family, n = list.length, cols = f === "large" ? (n > 4 ? 2 : 1) : f === "extraLarge" ? (n > 7 ? 2 : 1) : n > 6 ? 3 : 2, big = n <= (f === "large" ? 3 : f === "extraLarge" ? 4 : 6);
  return board(list, cols, W, H, big ? 86 : 58, (s, i, w) => (big ? block(ctx, s, w) : cell(ctx, s, i, w, false))); };
const paces = (ctx, list, W, H) => { const f = ctx.family, n = list.length, cols = f === "large" ? (n > 4 ? 2 : 1) : f === "extraLarge" ? (n > 7 ? 2 : 1) : n > 8 ? 3 : 2, bar = n <= (f === "large" ? 3 : f === "extraLarge" ? 4 : 6) ? 32 : 12;
  return board(list, cols, W, H, bar + 46, (s, i, w) => paceRow(ctx, s, w, bar, true)); };

widget = {
  layout: 2,
  initialState: { at: 0, list: [], view: {}, silent: 0, partial: false },   // silent: when the computer did not answer a tap on refresh
  refreshMinutes: 30,
  async load(ctx) {
    const r = await fetch(SOURCE), body = await r.text();
    if (!r.ok) throw new Error("HTTP " + r.status + " for the readings: " + body.slice(0, 200));
    const last = body.trim().split("\n").filter(Boolean).pop();
    if (!last) return;   // nothing sent in the last 12 hours: the old reading stays, with its age
    const d = JSON.parse(JSON.parse(last).message);
    if (d.v !== 1 || !(d.at > 0) || !d.services) throw new Error("unexpected reading");
    const before = ctx.state.list || [], list = Object.entries(d.services).slice(0, 12).map(([id, s]) => ({ id, name: String(s.name || id).slice(0, 12), tool: String(s.tool || "").slice(0, 14),
      error: ["signin", "missing", "failed"].includes(s.error) ? s.error : "", banked: Number.isInteger(s.banked) && s.banked >= 0 ? Math.min(99, s.banked) : null,
      windows: (Array.isArray(s.windows) ? s.windows : []).slice(0, 4).filter(w => Number.isFinite(w.left) && w.minutes > 0)
        .map(w => ({ minutes: w.minutes, left: Math.min(100, Math.max(0, Math.round(w.left))), reset: w.reset > 0 ? w.reset : null })), waiting: s.waiting === true }))
      .map(({ waiting, ...s }) => (waiting && before.find(b => b.id === s.id)) || s);   // a slow tool is not done yet: its last numbers stay
    if (d.at > ctx.state.at) ctx.state.silent = 0;
    ctx.state.partial = Object.values(d.services).some(s => s.waiting === true); ctx.state.at = d.at; ctx.state.list = list;
  },
  timeline(ctx) {   // a new picture when a window resets, and when the reading gets old
    if (!ctx.state.list.length) return [];
    const times = ctx.state.list.flatMap(s => s.windows.map(w => w.reset)).concat(ctx.state.at + STALE + 1000);
    return [...new Set(times)].filter(at => at > ctx.now && at < ctx.now + 24 * HOUR).sort((a, b) => a - b).slice(0, 5).map(at => ({ at: at + 1000, state: {} }));
  },
  actions: {
    async refresh(ctx) {   // asks the computer for a new reading, and waits up to 17 seconds for all of it
      const before = ctx.state.at, r = await fetch(ASK, { method: "POST", headers: { Cache: "no", Firebase: "no", Priority: "min" }, body: "refresh" });
      if (!r.ok) throw new Error("HTTP " + r.status + " for the refresh");
      if (!(await r.json()).id) return widget.load(ctx);   // a trial run: the iPhone tries each button when it takes the widget, and sends nothing. So do not wait
      for (const wait of [3500, 2000, 2000, 2500, 2500, 2500]) { await sleep(wait); await widget.load(ctx); if (ctx.state.at > before && !ctx.state.partial) return; }
      if (ctx.state.at <= before) ctx.state.silent = Math.max(ctx.now, ctx.state.silent + 1);
    },
    next(ctx) { const { page, pages } = pageOf(ctx); ctx.state.view = { ...ctx.state.view, [ctx.family]: (page + 1) % pages }; },
  },
  leftOut: { small: ["refresh", "next"], medium: ["next"], large: ["next"], extraLarge: ["next"] },
  render(ctx) {
    const f = ctx.family, W = ctx.width - 40, col = { ...ROOT, align: "leading", spacing: 0 }, top = { ...col, frameAlign: "topLeading" };
    if (!ctx.state.list.length) { const small = f === "small", words = [t("AI limits", 17, "semibold"), second(small || f === "medium" ? "No reading yet" : "Waiting for your computer", small ? 13 : 15)];
      const again = Button({ action: "refresh" }, t("Check again", 15, "semibold", { color: GROUND, background: INK, clip: "capsule", height: 40, padding: { horizontal: 16 } }));
      if (f === "medium") return HStack({ ...ROOT, spacing: 20 }, battery(null, 96, 48), VStack({ align: "leading", spacing: 6, ...LEFT }, words, HStack({ margin: { top: 6 } }, again)));
      return VStack({ ...col, align: "center", spacing: 12 }, battery(null, small ? 90 : 210, small ? 36 : 96), words, small ? null : again); }
    const { pages, page, apart, pace: pacing, count, list: all } = pageOf(ctx), more = pages > 1, last = more && page === pages - 1;
    if (f === "small") { const rows = all.map((s, i) => smallRow(ctx, s, i, W));
      return VStack({ ...top, spacing: 1 }, more ? Button({ action: "next", label: "Next services" }, VStack({ align: "leading", spacing: 1, width: W, height: 122, frameAlign: "topLeading" }, rows)) : rows); }
    if (f === "medium" && count > PER_PAGE) { const w = Math.floor((W - (more ? 32 : 0) - 14) / 2), row = i => HStack({ align: "top", spacing: 14 }, all.slice(i, i + 2).map((s, k) => cell(ctx, s, i + k, w, !more && i + k === 1)));
      return ZStack({ ...ROOT, align: "topTrailing" }, VStack({ align: "leading", spacing: 6, ...FULL, frameAlign: "topLeading" }, row(0), all.length > 2 ? row(2) : null), more ? VStack({ spacing: 58, width: 32, height: 122 }, next(last), refresh(ctx)) : refresh(ctx)); }
    if (f === "medium") { const n = Math.max(1, all.length), gap = 12, w = Math.floor((W - gap * (n - 1)) / n);
      return ZStack({ ...ROOT, align: "topTrailing" }, HStack({ align: "top", spacing: gap, ...FULL }, all.map((s, i) => column(ctx, s, i, w, i === n - 1))), refresh(ctx)); }
    const head = HStack({ spacing: 8, height: 34, align: "top", width: W }, t(pacing ? "Pace" : "AI limits left", 17, "semibold", LEFT), ctx.state.silent ? second("Computer is off", 13, { fixedSize: true }) : null, more ? next(last) : null, refresh(ctx));
    if (apart) return VStack(top, head, (pacing ? paces : accounts)(ctx, all, W, ctx.height - 74));
    if (f === "extraWide") { const w = Math.floor((W - 32) / 2);
      return HStack({ ...ROOT, align: "top", frameAlign: "top", spacing: 32 }, VStack({ align: "leading", spacing: 0, width: w }, HStack({ height: 34, align: "top", width: w, frameAlign: "top" }, t("AI limits left", 17, "semibold", LEFT)), VStack({ align: "leading", spacing: 13 }, all.map(s => block(ctx, s, w)))),
        VStack({ align: "leading", spacing: 0, width: w }, HStack({ height: 34, align: "top", width: w, frameAlign: "top" }, t("Pace", 17, "semibold", LEFT), refresh(ctx)), VStack({ align: "leading", spacing: 16 }, all.map(s => paceRow(ctx, s, w, 38, true))))); }
    return VStack(top, head, VStack({ align: "leading", spacing: 13 }, all.map(s => block(ctx, s, W))),
      VStack({ align: "leading", spacing: 14, margin: { top: 20 } }, t("Pace", 17, "semibold"), all.map(s => paceRow(ctx, s, W, 12))));
  },
  extraWide: ctx => widget.render(ctx),
  lockScreen: {
    circular: ctx => { const w = ctx.state.list.length ? read(ctx).map(s => s.main).filter(Boolean).sort((a, b) => a.left - b.left)[0] : null;
      return Gauge({ value: w ? w.left : 0, max: 100, valueLabel: w ? w.left + "%" : "AI", label: "Lowest AI limit left", style: "circularCapacity" }); },
    rectangular: ctx => ctx.state.list.length ? VStack({ align: "leading", spacing: 0, maxWidth: "infinity", frameAlign: "leading" }, lowest(ctx).map((s, i) =>
      Text(s.name + " " + (s.main ? s.main.left + "%" + (s.other ? ", wk " + s.other.left + "%" : "") : "\u2013"), { font: 15, weight: i ? "regular" : "semibold", lineLimit: 1, minScale: 0.8 }))) : VStack({ align: "leading", spacing: 0 }, Text("AI limits left", { font: 15, weight: "semibold" }), Text("No reading yet", { font: 15 })),
    inline: ctx => { const low = ctx.state.list.length ? read(ctx).filter(s => s.main).sort((a, b) => a.main.left - b.main.left)[0] : null; return Text(low ? "Lowest AI: " + low.name + " " + low.main.left + "%" : "AI limits: no reading"); },
  },
};
