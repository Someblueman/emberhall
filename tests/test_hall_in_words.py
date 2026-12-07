"""Render the dated ground-floor reading without mounting a map or the site."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from house.home_work import git
from house.publish import BRANCH, RoomScripts, publish
from tests.support import HouseCase


ROOT = Path(__file__).resolve().parents[1]
EARLY = ROOT / "previews/first-page/record.json"
EARLY_SHA256 = "cc75347de25d1b64ac7bd3fcda9a7ced305c11d7bd3e0f6fa012715dab0d35da"

# The layout inputs retained from event 94587, in its public snapshot order.
# The original current/0989659bfbc1cadc.json.gz is sealed by the 94587
# current.json listing. Full-frame replays can supply the decoded frame below.
LATER_ADDITIONS = [
    {"id": "toolshed", "name": "The Tool Shed"},
    {"id": "bench", "name": "The Repair Bench"},
    {"id": "library", "name": "The Library"},
    {"id": "charter", "name": "The Charter Room"},
]

RENDER = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const source = fs.readFileSync("site/house.js", "utf8");
vm.runInThisContext(source.split("// BEGIN SHARED HOUSE SCENE")[1]
    .split("// END SHARED HOUSE SCENE")[0]);
require("./site/hall-in-words.js");

const document = {
  createElement(tag) {
    return {tag, ownerDocument: document, children: [], attributes: {},
      appendChild(child) { this.children.push(child); },
      setAttribute(key, value) { this.attributes[key] = value; },
      before(...nodes) {
    if (!this.parentElement) return;
    const idx = this.parentElement.children.indexOf(this);
    for (const n of nodes) {
      if (typeof n === "object" && n) {
        n.parentElement = this.parentElement;
        this.parentElement.children.splice(idx >= 0 ? idx : this.parentElement.children.length, 0, n);
      }
    }
  }};
  }
};
function descendants(node) {
  return [node, ...node.children.flatMap(descendants)];
}
const root = document.createElement("main");
const layouts = houseScene(payload.moment).layouts.reverse();
const reading = EmberhallHallInWords.render(root, {
  moment: payload.moment,
  layouts,
  describeRoom(room) {
    return {stateLabel: room.status ?? "open", entranceHref: "#visit/" + room.id,
      recordHref: "#room/" + room.id};
  }
});
const all = descendants(reading);
assert.equal(root.children[0], reading);
assert.equal(all.filter(node => node.tag === "ol").length, 1);
assert.equal(all.some(node => node.tag === "svg" || node.tag === "img"), false);
assert.ok(all.some(node => node.tag === "p" &&
    node.textContent === "Ground floor · Event " + payload.moment.seq));
const rooms = all.filter(node => node.tag === "h3");
assert.equal(rooms[0].textContent, "Threshold & Living · The Beds");
assert.equal(rooms[1].textContent, "Threshold & Living · The Door");
assert.equal(rooms[2].textContent, "Threshold & Living · The Hearth");
const study = all.find(node => node.tag === "div" &&
    node.children[0].textContent === "Council & Study · The Study");
assert.deepEqual(study.children.filter(node => node.tag === "p" && node.textContent)
    .map(node => node.textContent), ["Recorded state: open.", ...payload.expected]);
const links = descendants(study).filter(node => node.tag === "a");
assert.deepEqual(links.map(link => [link.textContent, link.attributes.href]), [
  ["Enter The Study", "#visit/study"],
  ["Read the room record for The Study", "#room/study"]
]);
"""

FILTER_AND_OPTIONS = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const source = fs.readFileSync("site/house.js", "utf8");
vm.runInThisContext(source.split("// BEGIN SHARED HOUSE SCENE")[1]
    .split("// END SHARED HOUSE SCENE")[0]);
require("./site/hall-in-words.js");

const document = {
  createElement(tag) {
    return {tag, ownerDocument: document, children: [], attributes: {}, dataset: {},
      appendChild(child) { this.children.push(child); return child; },
      setAttribute(key, value) { this.attributes[key] = String(value); },
      before(...nodes) {
    if (!this.parentElement) return;
    const idx = this.parentElement.children.indexOf(this);
    for (const n of nodes) {
      if (typeof n === "object" && n) {
        n.parentElement = this.parentElement;
        this.parentElement.children.splice(idx >= 0 ? idx : this.parentElement.children.length, 0, n);
      }
    }
  }};
  }
};
function descendants(node) {
  return [node, ...node.children.flatMap(descendants)];
}

const layouts = houseScene(payload.later).layouts;
const root = document.createElement("div");
const reading = EmberhallHallInWords.render(root, {
  moment: payload.later,
  layouts,
  floorLabel: "Ground floor",
  selectedRoomId: "toolshed",
  linkIdPrefix: "hall-in-words-",
  query: "tool shed",
  describeRoom(room) {
    return {stateLabel: room.status ?? "open", entranceHref: "#room/" + room.id};
  }
});
const all = descendants(reading);
assert.equal(reading.dataset.total, String(layouts.length));
assert.equal(reading.dataset.matched, "2");
const headings = all.filter(n => n.tag === "h3").map(n => n.textContent);
assert.deepEqual(headings, [
  "Making & Exhibits · The Workshop",
  "Making & Exhibits · The Tool Shed",
]);
const shed = all.find(n => n.tag === "div" && n.children[0]?.textContent === "Making & Exhibits · The Tool Shed");
assert.equal(shed.attributes["data-selected"], "true");
// Filtering must preserve real adjacency from the full layout.
assert.ok(shed.children.some(n => n.textContent === "Across the passage: The Workshop."));
assert.ok(shed.children.some(n => n.textContent === "Next in Making & Exhibits: The Repair Bench."));
const enter = descendants(shed).find(n => n.tag === "a");
assert.equal(enter.attributes.id, "hall-in-words-enter-toolshed");
assert.equal(enter.attributes["aria-current"], "location");

function matchedHeadings(layouts, query, describeRoom) {
  const mount = document.createElement("div");
  const result = EmberhallHallInWords.render(mount, {
    moment: payload.later, layouts, query, describeRoom,
  });
  const headings = descendants(result).filter(node => node.tag === "h3");
  assert.equal(Number(result.dataset.matched), headings.length);
  return headings.map(node => node.textContent);
}

// Match a room or its neighbor together with wing and state, in any order.
const describeOpen = () => ({stateLabel: "open"});
assert.deepEqual(matchedHeadings(layouts, "OPEN\t  shed exhibits", describeOpen), [
  "Making & Exhibits · The Workshop",
  "Making & Exhibits · The Tool Shed",
]);
assert.deepEqual(matchedHeadings(layouts, "open shed imaginary", describeOpen), []);

// The upper-floor reading also supports terms across side, name, and state.
const upperLayouts = [
  {col: 0, x: 0, y: 0, room: {id: "maps", name: "Map Room"}},
  {col: 1, x: 1, y: 0, room: {id: "loft", name: "Loft"}},
];
const describeUpper = room => ({stateLabel: room.id === "loft" ? "quiet" : "open"});
assert.deepEqual(matchedHeadings(upperLayouts, "quiet RIGHT\tmap", describeUpper), ["Right · Loft"]);
assert.deepEqual(matchedHeadings(upperLayouts, "quiet left map", describeUpper), []);

// Empty upper floor uses the supplied floor label honestly.
const upperRoot = document.createElement("div");
const upper = EmberhallHallInWords.render(upperRoot, {
  moment: payload.later,
  layouts: [],
  floorLabel: "Floor 1 · Upper Loft",
  describeRoom: () => ({}),
});
const upperText = descendants(upper).map(n => n.textContent).filter(Boolean);
assert.ok(upperText.includes("Floor 1 · Upper Loft · Event 94587"));
assert.ok(upperText.includes("No rooms are shown on this floor at this event."));

// Unmatched query explains why no doorways appear.
const missRoot = document.createElement("div");
const miss = EmberhallHallInWords.render(missRoot, {
  moment: payload.later,
  layouts,
  query: "nonexistent-wing",
  describeRoom: () => ({stateLabel: "open"}),
});
assert.equal(miss.dataset.matched, "0");
assert.ok(descendants(miss).some(n => n.tag === "p" &&
    n.textContent === 'No doorways match "nonexistent-wing" on this floor.'));
"""

LIVE_MOUNT = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));

let document = null;
class Element {
  constructor(tag) {
    this.tag = tag;
    this.tagName = tag.toUpperCase();
    this.ownerDocument = document;
    this.children = [];
    this.listeners = {};
    this.dataset = {};
    this.style = { setProperty() {} };
    this.attributes = {};
    this.className = "";
    this.id = "";
    this.hidden = false;
    this.disabled = false;
    this.value = "";
    this.defaultValue = "";
    this.selectionStart = 0;
    this.selectionEnd = 0;
    this.selectionDirection = "none";
    this.parentElement = null;
  }
  appendChild(node) {
    node.parentElement = this;
    this.children.push(node);
    return node;
  }
  replaceChildren(...nodes) {
    for (const c of this.children) c.parentElement = null;
    this.children = [];
    for (const n of nodes) this.appendChild(n);
  }
  before(...nodes) {
    if (!this.parentElement) return;
    const idx = this.parentElement.children.indexOf(this);
    for (const n of nodes) {
      if (typeof n === "object" && n) {
        n.parentElement = this.parentElement;
        this.parentElement.children.splice(idx >= 0 ? idx : this.parentElement.children.length, 0, n);
      }
    }
  }
  remove() {
    if (!this.parentElement) return;
    this.parentElement.children = this.parentElement.children.filter(c => c !== this);
    this.parentElement = null;
  }
  getComputedTextLength() { return String(this.textContent || "").length * 8; }
  setAttribute(k, v) {
    this.attributes[k] = String(v);
    if (k === "id") this.id = String(v);
    if (k === "class") this.className = String(v);
    if (k === "href") this.href = String(v);
  }
  getAttribute(k) { return k in this.attributes ? this.attributes[k] : null; }
  removeAttribute(k) { delete this.attributes[k]; }
  addEventListener(k, fn) { (this.listeners[k] ||= []).push(fn); }
  dispatch(k, event = {}) {
    event.target ||= this;
    event.currentTarget = this;
    event.preventDefault ||= () => { event.defaultPrevented = true; };
    for (const fn of this.listeners[k] || []) fn(event);
    if (this.parentElement) this.parentElement.dispatch(k, event);
  }
  get classList() {
    const el = this;
    return {
      toggle(cls, force) {
        const s = new Set(el.className.split(/\s+/).filter(Boolean));
        if (force === undefined ? !s.has(cls) : force) s.add(cls); else s.delete(cls);
        el.className = [...s].join(" ");
      },
      contains(cls) { return el.className.split(/\s+/).includes(cls); },
    };
  }
  contains(node) {
    let cur = node;
    while (cur) { if (cur === this) return true; cur = cur.parentElement; }
    return false;
  }
  closest(sel) {
    let cur = this;
    while (cur) {
      if (sel === 'a[href^="#room/"]' && cur.tag === "a" && String(cur.getAttribute("href") || "").startsWith("#room/")) return cur;
      cur = cur.parentElement;
    }
    return null;
  }
  querySelectorAll(sel) {
    const out = [];
    const walk = n => {
      for (const c of n.children) {
        if (matches(c, sel)) out.push(c);
        walk(c);
      }
    };
    walk(this);
    return out;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  focus() { document.activeElement = this; }
  scrollIntoView() {}
  setSelectionRange(start, end, dir = "none") {
    this.selectionStart = start; this.selectionEnd = end; this.selectionDirection = dir;
  }
}
function matches(node, sel) {
  if (sel === ".room-hit") return node.classList.contains("room-hit");
  if (sel === "#room-nav button") return node.tag === "button" && node.parentElement?.id === "room-nav";
  if (sel === ".room-card") return node.classList.contains("room-card");
  if (sel === ".house-layout") return node.classList.contains("house-layout");
  if (sel === ".page-view") return node.classList.contains("page-view");
  if (sel.startsWith('[id="') && sel.endsWith('"]')) return node.id === sel.slice(5, -2);
  return false;
}
const all = n => [n, ...n.children.flatMap(all)];
const byId = {};
const mk = (id, tag = "div", cls = "") => {
  const e = new Element(tag); e.id = id; e.className = cls; byId[id] = e; return e;
};
const root = new Element("body");
const layout = new Element("div"); layout.className = "house-layout"; root.appendChild(layout);
const houseView = mk("house-view", "section", "page-view house-view"); layout.appendChild(houseView);
const card = mk("room-card", "section", "room-card"); layout.appendChild(card);
for (const id of [
  "stage", "house", "room-nav", "hall-in-words", "hall-in-words-jump",
  "floor-picker", "floor-note", "room-context", "overview", "room-overview",
  "presence-line", "view-context", "view-latest", "history", "present",
  "moment-label", "event-label", "previous", "next", "ambitions", "record",
  "commits", "room-kicker", "room-title", "room-description", "room-content",
  "lately", "recent-growth", "resident-pulse", "sky-label", "house-clock",
  "snapshot-cue", "skip-content", "history-publication-refresh",
  "event-navigation", "event-number", "event-open", "event-number-result",
  "back-to-rooms", "house-motion", "presence-notes", "page-colours",
  "page-colours-control", "record-reload", "record-retry", "record-load",
  "record-load-status", "error", "renderer-failure"
]) {
  if (!byId[id]) root.appendChild(mk(id));
}

document = {
  body: root,
  activeElement: null,
  documentElement: new Element("html"),
  createElement: tag => new Element(tag),
  createElementNS: (_ns, tag) => new Element(tag),
  getElementById: id => byId[id] || all(root).find(n => n.id === id) || null,
  querySelector: sel => root.querySelector(sel),
  querySelectorAll: sel => root.querySelectorAll(sel),
};
root.ownerDocument = document;
for (const e of all(root)) e.ownerDocument = document;

const ctx = vm.createContext({
  assert, document, console, structuredClone, AbortSignal, URL, URLSearchParams,
  fetch: () => new Promise(() => {}),
  setTimeout, clearTimeout, setInterval: () => 0, clearInterval() {},
  window: {
    location: { hash: "" },
    history: { pushState(_s, _t, h) { this._last = h; ctx.window.location.hash = h; } },
    addEventListener() {},
    matchMedia: () => ({ matches: false, addEventListener() {} }),
  },
});
ctx.globalThis = ctx;

vm.runInContext(fs.readFileSync("site/hall-in-words.js", "utf8"), ctx);
const houseSrc = fs.readFileSync("site/house.js", "utf8");
const tail = "refresh();\nsetInterval(watch,10000);\n";
assert(houseSrc.endsWith(tail));
vm.runInContext(houseSrc.slice(0, -tail.length), ctx);
const run = code => vm.runInContext(code, ctx);

const makeFrame = (moment, floors) => ({
  seq: moment.seq,
  at: moment.at,
  event: { actor: "watch-keeper", op: "say" },
  floors,
  rooms: moment.rooms.map(r => ({ floor: 0, status: "open", ...r })),
  residents: [],
  tasks: [],
  scars: [],
  ambitions: [],
  messages: [],
  runs: [],
  lessons: [],
  council: { pending: 0, active: 0, proposals: [] },
  voting: { proposals: [], choices: [] },
  shelf: { enabled: false, ideas: [], projects: [], needs: [], voting: { choices: [] } },
});

ctx.__frames = [
  makeFrame(payload.early, [{ level: 0, name: "Ground" }]),
  makeFrame(
    {
      ...payload.later,
      rooms: [
        ...payload.later.rooms,
        { id: "upper-atelier", name: "The Upper Atelier", floor: 1, status: "open" },
      ],
    },
    [{ level: 0, name: "Ground" }, { level: 1, name: "Upper Loft" }]
  ),
];

run(`
data = {
  name: "Emberhall",
  observed_at: 1796507418,
  journal_head: "abcdef1234567890",
  source_head: "1234567890abcdef",
  commits: [],
  scars: {},
  frames: __frames,
  history: { total: 94587, current_only: false },
};
index = 1;
current = true;
render();
`);

const hall = byId["hall-in-words"];
const texts = () => all(hall).map(n => n.textContent).filter(Boolean);
assert.ok(texts().includes("Ground floor · Event 94587"), "latest moment heading missing");
assert.ok(texts().includes("Opens onto: Central Hearth Courtyard."), "courtyard opening missing");
assert.ok(texts().includes("Next in Council & Study: The Charter Room."), "later wing neighbor missing");

// Clicking an entrance link opens the room directly and highlights it.
const enterLongTable = document.getElementById("hall-in-words-enter-longtable");
assert.ok(enterLongTable, "stable entrance link id missing");
assert.equal(enterLongTable.getAttribute("href"), "#room/longtable");
enterLongTable.dispatch("click");
assert.equal(run("selected"), "longtable");
assert.equal(byId["room-title"].textContent, "The Long Table");
assert.equal(document.getElementById("hall-in-words-enter-longtable").getAttribute("aria-current"), "location");

// Filtering narrows doorways while keeping real neighbors intact and updates live status.
const search = document.getElementById("hall-in-words-search");
assert.ok(search, "hall-in-words search input missing");
search.value = "tool shed";
search.setSelectionRange(4, 9, "forward");
search.focus();
search.dispatch("input");
const filteredHeadings = all(hall).filter(n => n.tag === "h3").map(n => n.textContent);
assert.deepEqual(filteredHeadings, [
  "Making & Exhibits · The Workshop",
  "Making & Exhibits · The Tool Shed",
]);
const status = document.getElementById("hall-in-words-status");
assert.ok(status && status.textContent.includes("2 of"), `unexpected status: ${status?.textContent}`);

// Live refresh preserves focus and cursor selection in the search input.
run("preserveRefreshPosition(() => render(null, true));");
assert.equal(document.activeElement?.id, "hall-in-words-search");
assert.equal(document.activeElement.selectionStart, 4);
assert.equal(document.activeElement.selectionEnd, 9);

// Live refresh also preserves focus on an entrance link.
const linkBefore = document.getElementById("hall-in-words-enter-toolshed");
linkBefore.focus();
run("preserveRefreshPosition(() => render(null, true));");
assert.equal(document.activeElement?.id, "hall-in-words-enter-toolshed");

// Clear filter button restores all doorways.
const clearBtn = document.getElementById("hall-in-words-clear");
assert.ok(clearBtn && !clearBtn.hidden, "clear filter button should be visible");
clearBtn.dispatch("click");
assert.equal(document.getElementById("hall-in-words-search").value, "");
assert.ok(all(hall).filter(n => n.tag === "h3").length > 2);

// Scrubbing back to event 67339 updates the floor plan words from the same layout.
run("index = 0; current = false; selected = null; window.location.hash = ''; render();");
assert.ok(texts().includes("Ground floor · Event 67339"));
assert.ok(!texts().includes("Next in Council & Study: The Charter Room."));
assert.ok(texts().includes("Next in Council & Study: The Steward's Desk."));
assert.ok(texts().includes("End of this wing."));

// Switching to Floor 1 updates the floor label honestly.
run("index = 1; current = true; selectedFloor = 1; render();");
assert.ok(texts().includes("Floor 1 · Upper Loft · Event 94587"));
assert.ok(texts().includes("Courtyard Annex · The Upper Atelier"));
assert.ok(!texts().some(text => text.includes("Hearth Courtyard")));

// A known room may stand alone before the rest of its courtyard is recorded.
run(`
selectedFloor = 0;
frame = {...frame, rooms: frame.rooms.filter(room => room.id === "hearth")};
drawHouse();
`);
assert.ok(texts().includes("Opens onto: Garden path."));
assert.ok(!texts().some(text => text.includes("Hearth Courtyard")));

// Graceful degradation when EmberhallHallInWords is absent.
run("EmberhallHallInWords = undefined; selectedFloor = 0; drawHouse();");
assert.equal(byId["hall-in-words"].children.length, 0);
"""


@unittest.skipUnless(shutil.which("node"), "Node is required for the hall renderer")
class HallInWordsTests(unittest.TestCase):
    def _frames(self):
        raw = EARLY.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), EARLY_SHA256)
        early = json.loads(raw)["frames"][-1]
        later_path = os.environ.get("EMBERHALL_94587_FRAME")
        if later_path:
            later = json.loads(Path(later_path).read_bytes())
        else:
            later = {
                "seq": 94587, "at": 1796507418.3403468, "residents": [],
                "rooms": early["rooms"] + LATER_ADDITIONS,
            }
        return early, later

    def test_long_table_at_two_public_moments(self):
        early, later = self._frames()
        # Expectations come from the footprint positions in the dated
        # first-page drawings and the names in their room directories.
        for seq, moment, expected in (
            (67339, early, ["Across the passage: The Council.", "Next in Council & Study: The Steward's Desk."]),
            (94587, later, ["Across the passage: The Council.", "Next in Council & Study: The Charter Room."]),
        ):
            with self.subTest(event=seq):
                self.assertEqual(moment["seq"], seq)
                result = subprocess.run(
                    ["node", "-e", RENDER], cwd=ROOT, text=True, capture_output=True,
                    input=json.dumps({"moment": moment, "expected": expected}), check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_filter_selection_and_floor_options(self):
        early, later = self._frames()
        result = subprocess.run(
            ["node", "-e", FILTER_AND_OPTIONS], cwd=ROOT, text=True, capture_output=True,
            input=json.dumps({"early": early, "later": later}), check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_live_entrance_mount_history_filter_and_focus(self):
        early, later = self._frames()
        index_html = (ROOT / "site/index.html").read_text(encoding="utf-8")
        self.assertIn('<script src="hall-in-words.js?v=1" defer></script>', index_html)
        self.assertIn('href="#hall-in-words"', index_html)
        self.assertIn('id="hall-in-words"', index_html)
        result = subprocess.run(
            ["node", "-e", LIVE_MOUNT], cwd=ROOT, text=True, capture_output=True,
            input=json.dumps({"early": early, "later": later}), check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class HallInWordsPublicationTests(HouseCase):
    def test_room_scripts_and_publish_deliver_hall_in_words(self):
        parser = RoomScripts()
        parser.feed('<script src="hall-in-words.js?v=1" defer></script>')
        self.assertEqual(parser.paths, {"hall-in-words.js"})

        site = self.repo / "site"
        site.mkdir()
        (site / "index.html").write_text(
            '<!doctype html><html><head>'
            '<script src="hall-in-words.js?v=1" defer></script>'
            '<script src="house.js" defer></script>'
            '</head><body></body></html>',
            encoding="utf-8",
        )
        (site / "house.js").write_text("// house\n", encoding="utf-8")
        (site / "house.css").write_text("body{}\n", encoding="utf-8")
        hall_bytes = (ROOT / "site/hall-in-words.js").read_bytes()
        (site / "hall-in-words.js").write_bytes(hall_bytes)
        git(self.repo, "add", "site")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test",
            "-c", "user.email=test@local", "commit", "-m", "Hall in words publication")
        publish(self.record)

        published = subprocess.run(
            ["git", "-C", str(self.repo), "show", f"{BRANCH}:hall-in-words.js"],
            capture_output=True, check=True,
        ).stdout
        self.assertEqual(published, hall_bytes)
