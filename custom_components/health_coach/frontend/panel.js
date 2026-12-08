// Health Coach sidebar page. Reads the overview and report sensors; no other data.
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
  .row { display:flex; justify-content:space-between; align-items:center; gap:8px; }
`;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

class HealthCoachPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._seen = "";
    this._busy = new Set();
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
      [...this._busy].join();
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
