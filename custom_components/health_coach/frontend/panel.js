// Health Coach sidebar page. Reads the overview and report sensors, and the
// long-term statistics of your mapped sensors for the graphs.
// All sensor text is inserted with textContent, never as HTML.
const COLOURS = {
  good: "var(--success-color, #43a047)",
  watch: "var(--warning-color, #ffa600)",
  check: "var(--error-color, #db4437)",
  none: "var(--disabled-color, #9e9e9e)",
};
const WORDS = { good: "Good", watch: "Watch", check: "Check", none: "" };
const REPORTS = [
  ["sleep", "Sleep report"],
  ["day", "Day report"],
  ["weekly", "Weekly report"],
];
const STYLE = `
  :host { display:block; background:var(--primary-background-color); min-height:100%;
    color:var(--primary-text-color); }
  header { display:flex; align-items:center; gap:8px; padding:12px 16px; font-size:20px;
    background:var(--app-header-background-color); color:var(--app-header-text-color); }
  main { max-width:900px; margin:0 auto; padding:16px; }
  h2 { font-size:16px; margin:20px 0 8px; }
  .grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(160px,1fr)); gap:8px; }
  .card { background:var(--card-background-color); border-radius:12px; padding:12px;
    border:1px solid var(--divider-color); }
  .tile { border-left:6px solid; cursor:default; }
  .name, .note { font-size:12px; color:var(--secondary-text-color); }
  .value { font-size:22px; margin:2px 0; }
  .word { font-size:12px; font-weight:600; }
  .text { white-space:pre-wrap; line-height:1.5; }
  button { border:0; border-radius:16px; padding:6px 14px; cursor:pointer;
    background:var(--primary-color); color:var(--text-primary-color); }
  button[disabled] { opacity:.5; }
  .graphs { display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:8px; }
  svg { width:100%; height:90px; display:block; margin:6px 0 2px; }
  .row { display:flex; justify-content:space-between; align-items:center; gap:8px; }
`;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

const SVG_NS = "http://www.w3.org/2000/svg";
const WIDTH = 300;
const HEIGHT = 90;
const DAY_MS = 86400000;
const REFRESH_MS = 15 * 60000;

function shape(tag, attributes) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

function format(value) {
  return value >= 100 ? Math.round(value).toLocaleString() : String(Math.round(value * 10) / 10);
}

// One slot per day, so days without data stay as gaps.
function points(trend, rows, now) {
  const today = new Date(now);
  today.setHours(0, 0, 0, 0);
  const found = [];
  for (const row of rows) {
    const value = row[trend.stat];
    if (value === null || value === undefined) continue;
    const day = new Date(row.start);
    day.setHours(0, 0, 0, 0);
    const slot = trend.days - 1 - Math.round((today - day) / DAY_MS);
    if (slot >= 0 && slot < trend.days) found.push([slot, value / trend.divide]);
  }
  return found;
}

function graph(trend, data) {
  const svg = shape("svg", { viewBox: `0 0 ${WIDTH} ${HEIGHT}`, preserveAspectRatio: "none" });
  const values = data.map((d) => d[1]);
  const high = Math.max(...values);
  const low = trend.chart === "bar" ? 0 : Math.min(...values);
  const span = high - low || 1;
  const step = WIDTH / trend.days;
  const x = (slot) => (slot + 0.5) * step;
  const y = (value) => HEIGHT - 6 - ((value - low) / span) * (HEIGHT - 12);
  const colour = "var(--primary-color, #03a9f4)";
  if (trend.chart === "bar") {
    for (const [slot, value] of data) {
      svg.append(shape("rect", { x: slot * step + step * 0.15, width: step * 0.7, y: y(value),
        height: Math.max(HEIGHT - 6 - y(value), 0), fill: colour }));
    }
  } else {
    if (data.length > 1) {
      svg.append(shape("polyline", { points: data.map(([s, v]) => `${x(s)},${y(v)}`).join(" "),
        fill: "none", stroke: colour, "stroke-width": 2 }));
    }
    const [slot, value] = data[data.length - 1];
    svg.append(shape("circle", { cx: x(slot), cy: y(value), r: 3, fill: colour }));
  }
  return svg;
}

class HealthCoachPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._seen = "";
    this._busy = new Set();
    this._history = new Map();
    this._version = 0;
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    this._seen = "";
    this._render();
  }

  _overviews() {
    return Object.values(this._hass.states).filter((s) => s.attributes.health_coach_overview);
  }

  _render() {
    if (!this._hass) return;
    const overviews = this._overviews();
    const watched = [];
    for (const o of overviews) {
      watched.push(o, ...Object.values(o.attributes.reports || {}).map((id) => this._hass.states[id]));
    }
    // Only redraw when something shown here changed.
    const seen = watched.map((s) => (s ? s.entity_id + s.last_updated : "")).join("|") +
      [...this._busy].join() + this._version;
    if (seen === this._seen) return;
    this._seen = seen;

    const style = el("style", "", STYLE);
    const header = el("header");
    if (this._narrow) {
      const menu = el("button", "", "☰");
      menu.addEventListener("click", () =>
        this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true })));
      header.append(menu);
    }
    header.append(el("span", "", "Health Coach"));
    const main = el("main");
    if (!overviews.length) main.append(el("p", "", "No data yet."));
    for (const overview of overviews) this._renderEntry(main, overview);
    main.append(el("p", "note",
      "Colours are general guidance, not medical limits. This is not medical advice."));
    this.shadowRoot.replaceChildren(style, header, main);
  }

  _renderEntry(main, overview) {
    const groups = new Map();
    for (const item of overview.attributes.items || []) {
      if (!groups.has(item.group)) groups.set(item.group, []);
      groups.get(item.group).push(item);
    }
    for (const [group, items] of groups) {
      main.append(el("h2", "", group));
      const grid = el("div", "grid");
      for (const item of items) {
        const tile = el("div", "card tile");
        tile.style.borderLeftColor = COLOURS[item.rating] || COLOURS.none;
        const word = el("div", "word", WORDS[item.rating] || "");
        word.style.color = COLOURS[item.rating] || COLOURS.none;
        tile.append(el("div", "name", item.name), el("div", "value", item.value), word,
          el("div", "note", item.note));
        grid.append(tile);
      }
      main.append(grid);
    }
    this._renderTrends(main, overview.attributes.trends || []);
    for (const [kind, title] of REPORTS) {
      const entityId = (overview.attributes.reports || {})[kind];
      const state = entityId && this._hass.states[entityId];
      if (!state) continue;
      const row = el("div", "row");
      const key = overview.attributes.entry_id + kind;
      const button = el("button", "", this._busy.has(key) ? "Writing…" : "Write now");
      button.disabled = this._busy.has(key);
      button.addEventListener("click", () => this._write(overview.attributes.entry_id, kind, key));
      row.append(el("h2", "", title), button);
      const card = el("div", "card");
      card.append(el("div", "text", state.attributes.text || "No report yet."));
      const when = new Date(state.state);
      if (!Number.isNaN(when.getTime())) {
        card.append(el("div", "note", "Written " + when.toLocaleString()));
      }
      main.append(row, card);
    }
  }

  _renderTrends(main, trends) {
    if (!trends.length) return;
    main.append(el("h2", "", "Trends"));
    const grid = el("div", "graphs");
    for (const trend of trends) {
      const card = el("div", "card");
      const rows = this._rows(trend);
      const data = rows ? points(trend, rows, Date.now()) : [];
      card.append(el("div", "name", `${trend.title}, last ${trend.days} days`));
      if (data.length) {
        const values = data.map((d) => d[1]);
        const unit = trend.unit ? " " + trend.unit : "";
        card.append(el("div", "value", format(values[values.length - 1]) + unit), graph(trend, data),
          el("div", "note",
            `lowest ${format(Math.min(...values))}, highest ${format(Math.max(...values))}${unit}`));
      } else {
        card.append(el("div", "note", rows ? "No history yet." : "Loading…"));
      }
      grid.append(card);
    }
    main.append(grid);
  }

  // Cached statistics rows for one graph; fetches in the background when stale.
  _rows(trend) {
    const key = trend.entity_id + trend.stat + trend.days;
    const cached = this._history.get(key);
    if (cached && Date.now() - cached.at < REFRESH_MS) return cached.rows;
    this._history.set(key, { at: Date.now(), rows: cached ? cached.rows : null });
    this._fetch(trend, key);
    return cached ? cached.rows : null;
  }

  async _fetch(trend, key) {
    let rows = [];
    try {
      const message = {
        type: "recorder/statistics_during_period",
        start_time: new Date(Date.now() - trend.days * DAY_MS).toISOString(),
        statistic_ids: [trend.entity_id],
        period: "day",
        types: [trend.stat],
      };
      if (Object.keys(trend.units).length) message.units = trend.units;
      const result = await this._hass.callWS(message);
      rows = result[trend.entity_id] || [];
    } catch (error) {
      console.warn("Health Coach could not read history", error);
    }
    this._history.set(key, { at: Date.now(), rows });
    this._version += 1;
    this._render();
  }

  async _write(entryId, kind, key) {
    this._busy.add(key);
    this._render();
    try {
      await this._hass.callService("health_coach", "generate_review",
        { config_entry_id: entryId, kind, notify: false });
    } finally {
      this._busy.delete(key);
      this._render();
    }
  }
}

customElements.define("health-coach-panel", HealthCoachPanel);
