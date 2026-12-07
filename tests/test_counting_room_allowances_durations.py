"""Regression tests for Counting Room provider allowances, session durations, and handoff disclosures."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOUSE_JS = ROOT / "site" / "house.js"


@unittest.skipUnless(shutil.which("node"), "node is required for JS unit tests")
class CountingRoomAllowancesDurationsTests(unittest.TestCase):
    def run_js(self, body: str) -> None:
        script = f"""
const fs = require("fs");
const vm = require("vm");
const assert = require("node:assert/strict");

const code = fs.readFileSync({json.dumps(str(HOUSE_JS))}, "utf8");

function makeNode(tag, ns = null) {{
  return {{
    tagName: String(tag).toUpperCase(),
    namespaceURI: ns,
    id: "",
    className: "",
    textContent: "",
    value: "",
    defaultValue: "",
    type: "",
    min: "",
    max: "",
    placeholder: "",
    hidden: false,
    disabled: false,
    open: false,
    tabIndex: 0,
    href: "",
    target: "",
    rel: "",
    dataset: {{}},
    style: {{}},
    attributes: {{}},
    children: [],
    listeners: {{}},
    parentElement: null,
    isConnected: true,
    classList: {{
      _set: new Set(),
      add(...names) {{ names.forEach(n => this._set.add(n)); }},
      remove(...names) {{ names.forEach(n => this._set.delete(n)); }},
      toggle(name, force) {{
        const on = force === undefined ? !this._set.has(name) : Boolean(force);
        if (on) this._set.add(name); else this._set.delete(name);
        return on;
      }},
      contains(name) {{ return this._set.has(name); }}
    }},
    setAttribute(k, v) {{ this.attributes[k] = String(v); }},
    getAttribute(k) {{ return this.attributes[k]; }},
    removeAttribute(k) {{ delete this.attributes[k]; }},
    appendChild(child) {{
      child.parentElement = this;
      markConnected(child, this.isConnected);
      this.children.push(child);
      return child;
    }},
    replaceChildren(...nodes) {{
      for (const old of this.children) {{
        old.parentElement = null;
        markConnected(old, false);
      }}
      this.children = [];
      for (const n of nodes) this.appendChild(n);
    }},
    addEventListener(ev, fn) {{
      (this.listeners[ev] ||= []).push(fn);
    }},
    dispatch(ev) {{
      for (const fn of this.listeners[ev] || []) fn({{ target: this, currentTarget: this, preventDefault() {{}} }});
    }},
    focus() {{ document.activeElement = this; }},
    scrollIntoView() {{}},
    setSelectionRange(start, end, direction) {{
      this.selectionStart = start; this.selectionEnd = end; this.selectionDirection = direction;
    }},
    closest(tag) {{
      let n = this;
      while (n && n.tagName !== String(tag).toUpperCase()) n = n.parentElement;
      return n || null;
    }},
    contains(other) {{
      let n = other;
      while (n) {{ if (n === this) return true; n = n.parentElement; }}
      return false;
    }},
    querySelector(sel) {{ return this.querySelectorAll(sel)[0] || null; }},
    querySelectorAll(sel) {{
      const out = [];
      for (const node of walk(this)) {{
        if (node === this) continue;
        if (matches(node, sel)) out.push(node);
      }}
      return out;
    }}
  }};
}}

function markConnected(node, connected) {{
  node.isConnected = connected;
  for (const child of node.children || []) markConnected(child, connected);
}}

function walk(node, out = []) {{
  out.push(node);
  for (const child of node.children || []) walk(child, out);
  return out;
}}

function matches(node, sel) {{
  if (sel === "details") return node.tagName === "DETAILS";
  if (sel.startsWith(".")) return node.className.split(/\\s+/).includes(sel.slice(1));
  if (sel.startsWith("#")) return node.id === sel.slice(1);
  return node.tagName === sel.toUpperCase();
}}

const elements = new Map();
function getEl(id) {{
  if (!elements.has(id)) {{
    const n = makeNode("div");
    n.id = id;
    elements.set(id, n);
  }}
  return elements.get(id);
}}

function findById(root, id) {{
  return walk(root).find(n => n.id === id) || null;
}}

function findByIdInAll(id) {{
  if (elements.has(id)) return elements.get(id);
  for (const root of elements.values()) {{
    const hit = findById(root, id);
    if (hit) return hit;
  }}
  return null;
}}

const document = {{
  activeElement: null,
  body: makeNode("body"),
  documentElement: makeNode("html"),
  getElementById: id => findByIdInAll(id) || getEl(id),
  createElement: tag => makeNode(tag),
  createElementNS: (ns, tag) => makeNode(tag, ns),
  querySelector: sel => {{
    for (const root of elements.values()) {{
      const hit = root.querySelector(sel);
      if (hit) return hit;
    }}
    return null;
  }},
  querySelectorAll: sel => {{
    const out = [];
    for (const root of elements.values()) out.push(...root.querySelectorAll(sel));
    return out;
  }}
}};

const trimmed = code.replace(/refresh\\(\\);\\s*setInterval\\(watch,10000\\);\\s*$/, "");
const context = {{
  document,
  assert,
  window: {{ innerHeight: 900, location: {{ hash: "" }}, addEventListener() {{}}, history: {{ pushState() {{}} }} }},
  navigator: {{}},
  URLSearchParams,
  console,
  setTimeout: () => 1,
  clearTimeout: () => {{}},
  setInterval: () => 1,
  clearInterval: () => {{}},
  requestAnimationFrame: fn => fn(),
  fetch: () => Promise.reject(new Error("no network in unit test"))
}};
vm.createContext(context);
vm.runInContext(trimmed, context);

function textsOf(node) {{
  return walk(node).filter(n => n !== node && n.textContent).map(n => n.textContent);
}}

function familyTexts() {{
  const cards = document.querySelectorAll(".counting-family");
  return Object.fromEntries(cards.map(c => [c.attributes["data-family"], textsOf(c)]));
}}

function runRows() {{
  return document.querySelectorAll(".counting-run").map(r => textsOf(r));
}}

{body}
"""
        result = subprocess.run(
            [shutil.which("node"), "-e", script],
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(result.returncode, 0, f"stderr:\n{result.stderr}\nstdout:\n{result.stdout}")

    def test_counting_room_shows_provider_allowances_with_precedence(self) -> None:
        self.run_js(r"""
const baseFrame = {
  seq: 100,
  at: 1000,
  floors: [{ level: 0, name: "Ground floor" }],
  rooms: [{ id: "counting", name: "The Counting Room", status: "open", floor: 0 }],
  residents: [],
  tasks: [],
  scars: [],
  budgets: [
    { agent: "codex", until: 900, reason: "old backoff" },
    { agent: "agy", until: 5000, reason: "rate limit backoff" }
  ],
  model_rests: [
    { agent: "opencode", model: "zen-1", until: 8000, resets_at: 8000, open_routes: 0, routes: 1 }
  ],
  allowances: {
    muse: { observed_at: 900, window: { used_percent: 18, resets_at: 9000 }, weekly: { used_percent: 99.6, resets_at: 500000 } },
    codex: { observed_at: 950, window: { used_percent: 40, resets_at: 7000 }, weekly: { used_percent: 25, resets_at: 400000 } },
    agy: { observed_at: 900, window: { used_percent: 10, resets_at: 9000 }, weekly: { used_percent: 10, resets_at: 500000 } },
    opencode: { observed_at: 900, window: { used_percent: 10, resets_at: 9000 }, weekly: { used_percent: 10, resets_at: 500000 } }
  },
  runs: []
};
vm.runInContext(`
  data = { timezone: "Europe/London", frames: [${JSON.stringify(baseFrame)}] };
  frame = data.frames[0];
  index = 0;
  current = false;
  selected = "counting";
  roomPanel();
`, context);

const families = familyTexts();
// Muse shows provider-reported allowance instead of "Availability unknown".
assert(families.muse.some(t => t.includes("82% of this window left") && t.includes("under 1% of the week left")),
  "Expected Muse allowance in Counting Room: " + JSON.stringify(families.muse));
assert(!families.muse.some(t => t.includes("Availability unknown")), JSON.stringify(families.muse));

// Codex had a prior ended backoff (900 <= 1000) and has live allowance -> shows allowance.
assert(families.codex.some(t => t.includes("60% of this window left") && t.includes("75% of the week left")),
  "Expected Codex allowance after prior backoff ended: " + JSON.stringify(families.codex));

// Gemini has an active backoff (5000 > 1000) -> backoff takes precedence over allowance.
assert(families.agy.some(t => t.startsWith("Resting until ")),
  "Expected active backoff precedence for Gemini: " + JSON.stringify(families.agy));

// OpenCode has active model_rests -> quotaRestWords takes precedence over allowance.
assert(families.opencode.some(t => t.includes("Usage limit reached")),
  "Expected active model rest precedence for OpenCode: " + JSON.stringify(families.opencode));

// Advance frame time past Muse's window reset (10000 > 9000), keeping weekly active.
vm.runInContext(`frame.at = 10000; roomPanel();`, context);
const later = familyTexts();
assert(later.muse.some(t => !t.includes("of this window left") && t.includes("under 1% of the week left")),
  "Expected expired window dropped for Muse: " + JSON.stringify(later.muse));

// Advance past all resets -> falls back honestly to Availability unknown.
vm.runInContext(`frame.at = 600000; roomPanel();`, context);
const expired = familyTexts();
assert(expired.muse.some(t => t === "Availability unknown · no backoff recorded"),
  "Expected fallback once Muse allowance expires: " + JSON.stringify(expired.muse));
assert(expired.codex.some(t => t === "Availability unknown · prior backoff ended"),
  "Expected prior-backoff fallback once Codex allowance expires: " + JSON.stringify(expired.codex));
""")

    def test_counting_room_shows_honest_session_durations_on_cards_and_rows(self) -> None:
        self.run_js(r"""
// Direct unit checks on formatRunDuration edge cases.
vm.runInContext(`
  assert.equal(formatRunDuration(0), "0s");
  assert.equal(formatRunDuration(42.4), "42s");
  assert.equal(formatRunDuration(59.6), "1m");
  assert.equal(formatRunDuration(90), "1m 30s");
  assert.equal(formatRunDuration(163.8), "2m 44s");
  assert.equal(formatRunDuration(2700), "45m");
  assert.equal(formatRunDuration(3600), "1h");
  assert.equal(formatRunDuration(3661), "1h 1m");
  assert.equal(formatRunDuration(-5), null);
  assert.equal(formatRunDuration(NaN), null);
  assert.equal(formatRunDuration(Infinity), null);
  assert.equal(formatRunDuration(null), null);
  assert.equal(formatRunDuration(undefined), null);
  assert.equal(formatRunDuration("60"), null);
`, context);

const fixtureFrame = {
  seq: 200,
  at: 2000,
  floors: [{ level: 0, name: "Ground floor" }],
  rooms: [{ id: "counting", name: "The Counting Room", status: "open", floor: 0 }],
  residents: [
    { id: "r-codex", name: "Lark" },
    { id: "r-muse", name: "Gorse" },
    { id: "r-agy", name: "Bramble" },
    { id: "r-oc", name: "Flint" }
  ],
  tasks: [],
  scars: [],
  budgets: [],
  runs: [
    { id: "run-c1", resident: "r-codex", agent: "codex", model: "gpt-6", outcome: "success", sequence: 190, elapsed_seconds: 120, assignment: { lane: "review" }, finished_tasks: [] },
    { id: "run-c2", resident: "r-codex", agent: "codex", model: "gpt-6", outcome: "success", sequence: 191, elapsed_seconds: 600, assignment: { lane: "work" }, finished_tasks: [] },
    { id: "run-c3", resident: "r-codex", agent: "codex", model: "gpt-6", outcome: "success", sequence: 192, elapsed_seconds: 2700, assignment: { lane: "work" }, finished_tasks: [], waiting: { mailbox_seconds: 3900, voluntary_seconds: 600, measured_requests: 33, unmeasured_requests: 2 } },
    { id: "run-c4", resident: "r-codex", agent: "codex", model: "gpt-6", outcome: "success", sequence: 193, assignment: { lane: "review" }, finished_tasks: [] },
    { id: "run-m1", resident: "r-muse", agent: "muse", model: "muse-1", outcome: "success", sequence: 194, elapsed_seconds: 60, assignment: { lane: "review" }, finished_tasks: [] },
    { id: "run-m2", resident: "r-muse", agent: "muse", model: "muse-1", outcome: "success", sequence: 195, elapsed_seconds: 180, assignment: { lane: "work" }, finished_tasks: [] },
    { id: "run-a1", resident: "r-agy", agent: "agy", model: "gemini-4", outcome: "success", sequence: 196, elapsed_seconds: 45, assignment: { lane: "review" }, finished_tasks: [] },
    { id: "run-o1", resident: "r-oc", agent: "opencode", model: "oc-1", outcome: "success", sequence: 197, assignment: { lane: "explore" }, finished_tasks: [] }
  ]
};
const before = JSON.stringify(fixtureFrame);
vm.runInContext(`
  data = { timezone: "Europe/London", frames: [${before}] };
  frame = data.frames[0];
  index = 0;
  current = false;
  selected = "counting";
  roomPanel();
`, context);

const families = familyTexts();
// Odd count (3 timed of 4 runs): 120 + 600 + 2700 = 3420s = 57m; median 10m; longest 45m.
assert(families.codex.some(t => t === "57m across 3 timed runs · median 10m · longest 45m"),
  "Unexpected Codex duration summary: " + JSON.stringify(families.codex));
// Even count (2 timed runs): 60 + 180 = 240s = 4m; median 2m; longest 3m.
assert(families.muse.some(t => t === "4m across 2 timed runs · median 2m · longest 3m"),
  "Unexpected Muse duration summary: " + JSON.stringify(families.muse));
// Single timed run: no redundant median/longest.
assert(families.agy.some(t => t === "45s across 1 timed run"),
  "Unexpected Gemini duration summary: " + JSON.stringify(families.agy));
// Zero timed runs: explicit unreported label.
assert(families.opencode.some(t => t === "Session duration unreported"),
  "Unexpected OpenCode duration summary: " + JSON.stringify(families.opencode));

// Honest caveat about whole-session durations including waiting.
const panelTexts = textsOf(document.querySelector(".counting-panel"));
assert(panelTexts.some(t => t.includes("whole recorded runs, including waiting; not active work time")),
  "Missing duration caveat: " + JSON.stringify(panelTexts));

// Individual run rows display formatted duration when finite and omit cleanly when absent.
const rows = runRows();
const longRow = rows.find(r => r.some(t => t.includes("45m")));
assert(longRow && longRow.some(t => t.includes("Lane: work · success · 45m")),
  "Expected 45m on timed work run row: " + JSON.stringify(rows));
assert(longRow && longRow.some(t => t === "Mailbox waiting: 65 min · 33 requests"),
  "Expected measured waiting line on timed work run row: " + JSON.stringify(rows));
const untimedRow = rows.find(r => r.some(t => t.includes("Flint")));
assert(untimedRow && untimedRow.some(t => t === "Lane: explore · success · event 197"),
  "Expected untimed row without bogus duration: " + JSON.stringify(untimedRow));
assert(!untimedRow.some(t => t.startsWith("Mailbox waiting")),
  "Expected no waiting line on unmeasured run row: " + JSON.stringify(untimedRow));

// Frame data untouched.
assert.equal(vm.runInContext("JSON.stringify(data.frames[0])", context), before);
""")

    def test_counting_handoffs_pending_toggle_and_focus_survive_refresh_and_paging(self) -> None:
        self.run_js(r"""
const fixtureFrame = {
  seq: 300,
  at: 3000,
  event: { op: "finish", actor: "r1", title: "Improve Counting Room" },
  floors: [{ level: 0, name: "Ground floor" }],
  rooms: [
    { id: "counting", name: "The Counting Room", status: "open", floor: 0 },
    { id: "workshop", name: "The Workshop", status: "open", floor: 0 }
  ],
  residents: [{ id: "r1", name: "Gorse", room: "counting", pose: "standing", presence: "recorded awake", tasks: [] }],
  tasks: [{ id: "t1", title: "Improve Counting Room", plain: "Counting Room shows durations.", status: "done" }],
  scars: [],
  ambitions: [],
  budgets: [],
  hearth: [],
  archive: [],
  lessons: 0,
  council: { pending: 0, enacted: 0 },
  voting: { choices: [], proposals: [], rules: [] },
  runs: [
    {
      id: "run-1", resident: "r1", agent: "agy", model: "gemini-4",
      outcome: "success", sequence: 299, elapsed_seconds: 1200,
      assignment: { lane: "work" },
      usage: {},
      finished_tasks: [{ task: "t1", sequence: 300 }]
    }
  ]
};
vm.runInContext(`
  data = { timezone: "Europe/London", observed_at: 3000, generated_at: 3000, house_id: "h", journal_head: "j1", source_head: "s1", scars: {}, commits: [], frames: [${JSON.stringify(fixtureFrame)}] };
  frame = data.frames[0];
  index = 0;
  current = true;
  selected = "counting";
  countingHandoffsOpen.clear();
  roomPanel();
`, context);

let details = document.getElementById("counting-handoffs-run-1");
assert(details && details.open === false, "Handoffs should start closed");

// Simulate browser click setting .open = true BEFORE queued toggle fires, then live refresh runs.
details.open = true;
const detached = details;
const toggleBtn = document.getElementById("counting-handoffs-run-1-toggle");
toggleBtn.focus();

vm.runInContext(`roomPanel();`, context);
details = document.getElementById("counting-handoffs-run-1");
assert(details && details.open === true, "Pending open toggle must survive roomPanel() refresh");

// A late toggle event on the detached old element must not clobber the live state.
detached.open = false;
detached.dispatch("toggle");
vm.runInContext(`roomPanel();`, context);
details = document.getElementById("counting-handoffs-run-1");
assert(details && details.open === true, "Detached stale toggle must be ignored");

// Now simulate pending close (open = false without firing toggle) before a search redraw (renderPage).
details.open = false;
const search = document.getElementById("counting-search");
search.value = "Gorse";
search.dispatch("input");
details = document.getElementById("counting-handoffs-run-1");
assert(details && details.open === false, "Pending close toggle must survive search redraw");

// Simulate pending open again and verify refreshView() preserves both open state and keyboard focus.
details.open = true;
document.getElementById("counting-handoffs-run-1-toggle").focus();
vm.runInContext(`
  const updated = JSON.parse(JSON.stringify(data));
  updated.frames[0].seq = 301;
  refreshView(updated);
`, context);
details = document.getElementById("counting-handoffs-run-1");
assert(details && details.open === true, "Pending open toggle must survive refreshView()");
assert.equal(document.activeElement?.id, "counting-handoffs-run-1-toggle",
  "Keyboard focus must stay on the handoff summary across refreshView()");
""")


if __name__ == "__main__":
    unittest.main()
