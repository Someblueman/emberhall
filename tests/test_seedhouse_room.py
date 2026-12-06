"""The Seedhouse shows daughter-house records, seed exchanges and boundaries."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest

from house import daughter
from house import first_page_scene as scene
from tests.house_page_stage import DEFAULT_HOUSE_JS, node_available, run_stage
from tests.test_courtyard_plan import PRESENT_NINETEEN, _run_js_scenes, make_projection

ROOT = Path(__file__).resolve().parents[1]
PRESENT_TWENTY = PRESENT_NINETEEN + [
    {"id": "seedhouse", "name": "The Seedhouse", "floor": 0, "status": "open"},
]


def _bundle_heads(rel_path: str) -> dict[str, str]:
    out = subprocess.check_output(
        ["git", "bundle", "list-heads", str(ROOT / rel_path)],
        text=True,
        timeout=15,
    )
    heads: dict[str, str] = {}
    for line in out.strip().splitlines():
        commit, ref = line.split()
        heads[ref] = commit
    return heads


@unittest.skipUnless(node_available(), "Node executes the shipped renderer")
class SeedhouseRoomTests(unittest.TestCase):
    def test_checkpoint_links_open_the_recorded_bundles(self):
        scenario = r"""
const root = document.createElement('div');
ctx.root = root;
run('frame = {rooms: []}; renderSeedhouseRoom(root)');
const links = all(root).filter(node => node.tag === 'a');
const repo = 'https://github.com/Someblueman/emberhall/blob/main/';
for (const watch of run('SEEDHOUSE_WATCHES')) {
  const link = links.find(node => node.textContent === 'Open bundle for ' + watch.title);
  assert.equal(link?.href, repo + watch.bundle, watch.title);
}
const latest = links.find(node => node.textContent === 'Open the latest Reedbank bundle');
assert.equal(latest?.href, repo + run('SEEDHOUSE_DAUGHTERS[0].latestBundle'));
"""
        run_stage(scenario)

    def test_seedhouse_catalogue_matches_committed_repository_records(self):
        script = r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));
const document={createElement:()=>({}),createElementNS:()=>({}),getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[]};
const window={innerHeight:900,location:{hash:''},addEventListener(){},history:{pushState(){}}};
const ctx=vm.createContext({document,window,Date,URL,Intl,Math});
vm.runInContext(source.slice(0,-tail.length),ctx);
const payload=vm.runInContext('JSON.stringify({daughters:SEEDHOUSE_DAUGHTERS,exchanges:SEEDHOUSE_EXCHANGES,watches:SEEDHOUSE_WATCHES})',ctx);
process.stdout.write(payload);
"""
        result = subprocess.run(
            ["node", "-e", script, str(DEFAULT_HOUSE_JS)],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)

        self.assertEqual(len(data["daughters"]), 1)
        reedbank = data["daughters"][0]
        self.assertEqual(reedbank["id"], daughter.IDENTITY)
        self.assertEqual(reedbank["anchor"], daughter.FOUNDATION)
        self.assertEqual(reedbank["allowedWakes"], daughter.WAKES)
        self.assertTrue((ROOT / reedbank["latestBundle"]).is_file(), reedbank["latestBundle"])
        self.assertTrue((ROOT / reedbank["doorSource"]).is_file(), reedbank["doorSource"])

        self.assertEqual(len(data["exchanges"]), 3)
        for exchange in data["exchanges"]:
            self.assertIn(exchange["direction"], ("out", "in"))
            self.assertTrue(exchange["sources"], exchange["id"])
            for rel in exchange["sources"]:
                self.assertTrue((ROOT / rel["path"]).is_file(), rel["path"])

        self.assertEqual(len(data["watches"]), 4)
        for watch in data["watches"]:
            self.assertTrue((ROOT / watch["bundle"]).is_file(), watch["bundle"])
            heads = _bundle_heads(watch["bundle"])
            self.assertEqual(heads.get("refs/house/foundation"), daughter.FOUNDATION)
            self.assertTrue(
                heads.get("refs/heads/house-ledger", "").startswith(watch["head"]),
                f"{watch['bundle']}: expected prefix {watch['head']}, got {heads}",
            )

    def test_description_fact_furnishings_and_decor(self):
        scenario = r"""
assert.match(run('descriptions.seedhouse'), /daughter houses/i);
assert.match(run('descriptions.seedhouse'), /unreviewed advice/i);
assert.equal(run('roomFact("seedhouse")'), '1 daughter house · 3 exchanged lessons');

const interior = document.createElementNS('http://www.w3.org/2000/svg', 'g');
ctx.interior = interior;
run(`furnishings(interior, 'seedhouse', 0, 0, false, []);`);
const marked = all(interior).filter(n => n.getAttribute('data-interior') === 'seedhouse');
assert.equal(marked.length, 1, 'seedhouse interior marker missing');
const packets = all(interior).filter(n => n.getAttribute('data-seed-packet') !== null);
assert.equal(packets.length, 3, 'three seed packets drawn on the bench');
const interiorText = all(interior).map(n => n.textContent).join(' ');
assert.match(interiorText, /1 daughter · 3 seed lessons/);

const backDecor = document.createElementNS('http://www.w3.org/2000/svg', 'g');
const frontDecor = document.createElementNS('http://www.w3.org/2000/svg', 'g');
ctx.backDecor = backDecor;
ctx.frontDecor = frontDecor;
run(`decor(backDecor, 'seedhouse', 0, 0, 160, true, false);`);
run(`decor(frontDecor, 'seedhouse', 0, 0, 160, true, true);`);
assert.equal(all(backDecor).filter(n => n.getAttribute('data-decor') === 'seedhouse').length, 1);
assert.equal(all(frontDecor).filter(n => n.getAttribute('data-decor') === 'seedhouse').length, 1);
"""
        run_stage(scenario)

    def test_panel_sections_bundles_boundary_and_unique_ids(self):
        scenario = r"""
const root = mount('seedhouse-root');
ctx.root = root;
run(`
data = {timezone: 'UTC'};
frame = {
  seq: 96980,
  rooms: [
    {id: 'seedhouse', name: 'The Seedhouse', status: 'open'},
    {id: 'charter', name: 'The Charter Room', status: 'open'},
    {id: 'archive', name: 'The Archive', status: 'open'},
    {id: 'steward', name: 'The Steward’s Desk', status: 'open'},
  ],
  residents: [],
  tasks: [],
};
renderSeedhouseRoom(root);
`);
assertUniqueIds();
const body = all(root).map(n => n.textContent).join(' ');
for (const phrase of [
  'Daughter house',
  'Reedbank',
  '0f2f93d7-37a9-49b2-9745-3e14829015b3',
  'cda48e97bc19afafc0c73fcc00860956b6a669ee',
  'Reed',
  'Osier',
  'Keeper visiting from Emberhall',
  'Siskin',
  'Seed exchanges',
  'filesystem-input-validation',
  'published-checkpoint-recovery',
  'process ownership through a worker crash',
  'Watches & bundles',
  'evidence/daughter-exchange/supervised-wake/reedbank.bundle',
  'What never travels',
  'committed Reedbank bundles',
  'not a live feed',
  'python3 -m house --repo',
  '--expect-anchor cda48e97bc19afafc0c73fcc00860956b6a669ee',
]) {
  assert(body.includes(phrase), 'missing phrase: ' + phrase);
}
for (const key of ['daughter', 'exchanges', 'watches', 'boundary']) {
  assert(all(root).find(n => n.id === 'seedhouse-jump-' + key), 'missing jump button ' + key);
  assert(all(root).find(n => n.id === 'seedhouse-section-' + key), 'missing section heading ' + key);
}
assert(!all(root).some(n => n.tag === 'script'));
"""
        run_stage(scenario)

    def test_direction_filter_disclosures_and_focus_survive_live_refresh(self):
        scenario = r"""
const root = mount('room-content');
ctx.root = root;
run(`
data = {timezone: 'UTC'};
selected = 'seedhouse';
current = true;
frame = {
  seq: 96980,
  at: 1796563500,
  rooms: [{id: 'seedhouse', name: 'The Seedhouse', status: 'open'}],
  residents: [],
  tasks: [],
  scars: [],
};
roomPanel = () => { clearCountingContents(root); renderSeedhouseRoom(root); };
lighting = drawHouse = renderViewContext = renderAuxiliaryViews = renderRecentGrowth = renderLately = () => {};
render = () => roomPanel();
`);
const rows = () => all(root).filter(n => n.className === 'seedhouse-exchange');
const summaryOf = row => row.children.find(n => n.tag === 'summary');
const filterBtn = key => all(root).find(n => n.id === 'seedhouse-filter-' + key);

redraw('roomPanel()', {label: 'initial seedhouse render'});
assert.equal(rows().length, 3, 'all 3 exchanges visible initially');
assert.equal(filterBtn('all').getAttribute('aria-pressed'), 'true');

// Filter to Reedbank -> Emberhall (1 exchange) and verify survival across refresh.
filterBtn('in').click();
assert.equal(rows().length, 1, 'only incoming exchange shown');
assert.equal(filterBtn('in').getAttribute('aria-pressed'), 'true');
focus(filterBtn('in'));
redraw('refreshView(false)', {label: 'unchanged refresh with filter focused'});
assert.equal(rows().length, 1, 'incoming filter survives refresh');
assert.equal(document.activeElement, filterBtn('in'), 'filter button keeps focus');

// Switch back to All, open a disclosure without delivering toggle yet (pending open).
filterBtn('all').click();
assert.equal(rows().length, 3);
const targetRow = rows()[1];
toggle(targetRow, true, {deliver: false});
focus(summaryOf(targetRow));
redraw('refreshView(true)', {label: 'changed refresh with pending open disclosure'});
assert.equal(rows()[1].open, true, 'pending open disclosure survives refresh');
assert.equal(document.activeElement, summaryOf(rows()[1]), 'disclosure summary keeps focus');

// Pending close survives refresh too.
toggle(rows()[1], false, {deliver: false});
redraw('refreshView(false)', {label: 'unchanged refresh with pending close disclosure'});
assert.equal(rows()[1].open, false, 'pending close disclosure survives refresh');
"""
        run_stage(scenario, mount=('room-kicker', 'room-title', 'room-description', 'room-context'))

    def test_conditional_cross_links_follow_viewed_moment(self):
        scenario = r"""
for (const [renderFn, dest, linkId] of [
  ['renderSeedhouseRoom', 'charter', 'seedhouse-charter-link'],
  ['renderSeedhouseRoom', 'archive', 'seedhouse-archive-link'],
  ['renderSeedhouseRoom', 'steward', 'seedhouse-steward-link'],
  ['renderCharterRoom', 'seedhouse', 'charter-seedhouse-link'],
]) {
  for (const status of ['absent', 'construction', 'closed', 'open']) {
    const root = document.createElement('div');
    ctx.root = root;
    const rooms = status === 'absent' ? [] : [{id: dest, status}];
    run(`frame = {seq: 96980, rooms: ${JSON.stringify(rooms)}, residents: [], tasks: []}; ${renderFn}(root);`);
    const link = all(root).find(node => node.id === linkId);
    assert.equal(link?.href, status === 'open' ? '#room/' + dest : undefined, `${linkId} when ${dest} is ${status}`);
  }
}
"""
        run_stage(scenario)

    @unittest.skipUnless(shutil.which("node"), "Node checks JS/Python courtyard parity")
    def test_courtyard_slot_and_js_python_parity_for_twenty_rooms(self):
        proj = make_projection(PRESENT_TWENTY)
        _, scenes = scene.select_scenes(proj, {"projects": []})
        self.assertEqual(len(scenes), 1)
        sc = scenes[0]
        layouts = sc["layouts"]
        self.assertEqual(len(layouts), 20)

        by_id = {item["room"]["id"]: item for item in layouts}
        sh = by_id["seedhouse"]
        self.assertEqual((sh["col"], sh["row"]), (0, 4))
        self.assertEqual(sh["wing"], "memory")
        self.assertEqual(sh["facing"], "north")

        # No overlap between any two rooms and courtyard stays clear.
        for i, a in enumerate(layouts):
            for b in layouts[i + 1:]:
                ov_x = a["x"] < b["x"] + 180 and a["x"] + 180 > b["x"]
                ov_y = a["y"] < b["y"] + b["depth"] and a["y"] + a["depth"] > b["y"]
                self.assertFalse(ov_x and ov_y, f"{a['room']['id']} overlaps {b['room']['id']}")
        for rect in sc["courtyard"]["zones"]:
            for item in layouts:
                ov_x = rect["x"] < item["x"] + 180 and rect["x"] + rect["w"] > item["x"]
                ov_y = rect["y"] < item["y"] + item["depth"] and rect["y"] + rect["h"] > item["y"]
                self.assertFalse(ov_x and ov_y, f"Courtyard overlaps {item['room']['id']}")

        vb_x, vb_y, vb_w, vb_h = sc["bounds"]
        self.assertLess(vb_w, 1600, f"20-room viewBox too wide: {sc['bounds']}")

        # Exact JS/Python parity.
        js_scene = _run_js_scenes([proj])[0][0]
        py_norm = {
            "totalDepth": sc["totalDepth"],
            "span": sc["span"],
            "bounds": sc["bounds"],
            "courtyard": sc["courtyard"],
            "layouts": [
                {
                    "room": item["room"]["id"],
                    "members": [p["id"] for p in item["members"]],
                    "depth": item["depth"],
                    "label": item["label"],
                    "col": item["col"],
                    "row": item["row"],
                    "x": item["x"],
                    "y": item["y"],
                    "wing": item["wing"],
                    "wingName": item["wingName"],
                    "facing": item["facing"],
                    "opensToCourtyard": item["opensToCourtyard"],
                }
                for item in layouts
            ],
        }
        self.assertEqual(py_norm, js_scene)


if __name__ == "__main__":
    unittest.main()
