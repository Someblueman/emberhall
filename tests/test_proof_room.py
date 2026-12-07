"""The Proof Room shows checkable results with the command that re-runs them."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import unittest

from house import first_page_scene as scene
from tests.house_page_stage import DEFAULT_HOUSE_JS, node_available, run_stage
from tests.test_courtyard_plan import PRESENT_NINETEEN, _run_js_scenes, make_projection

ROOT = Path(__file__).resolve().parents[1]
PRESENT_TWENTY = PRESENT_NINETEEN + [
    {"id": "proof", "name": "The Proof Room", "floor": 0, "status": "open"},
]


def _assert_no_overlap(test, layouts):
    for i, a in enumerate(layouts):
        for b in layouts[i + 1:]:
            overlap_x = a["x"] < b["x"] + 180 and a["x"] + 180 > b["x"]
            overlap_y = a["y"] < b["y"] + b["depth"] and a["y"] + a["depth"] > b["y"]
            test.assertFalse(
                overlap_x and overlap_y,
                f"Rooms {a['room']['id']} and {b['room']['id']} overlap",
            )


@unittest.skipUnless(node_available(), "Node executes the shipped renderer")
class ProofRoomTests(unittest.TestCase):
    def test_catalogue_matches_repository_and_checker_output(self):
        script = r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));
const document={createElement:()=>({}),createElementNS:()=>({}),getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[]};
const window={innerHeight:900,location:{hash:''},addEventListener(){},history:{pushState(){}}};
const ctx=vm.createContext({document,window,Date,URL,Intl,Math});
vm.runInContext(source.slice(0,-tail.length),ctx);
process.stdout.write(vm.runInContext('JSON.stringify(PROOF_CATALOGUE)',ctx));
"""
        result = subprocess.run(
            ["node", "-e", script, str(DEFAULT_HOUSE_JS)],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        catalogue = json.loads(result.stdout)
        self.assertEqual(len(catalogue), 1, "Proof Room ships one verified result")
        entry = catalogue[0]
        for key in ("proof", "readme", "checker"):
            self.assertTrue((ROOT / entry[key]).is_file(), entry[key])
        # The run command's script must be the catalogue's checker.
        self.assertIn(entry["checker"], entry["run"])
        # The command and expected output must appear verbatim in the guide.
        guide = (ROOT / entry["readme"]).read_text(encoding="utf-8")
        self.assertIn(entry["run"], guide)
        self.assertIn(entry["expect"], guide)
        # Actually re-run the checker and compare the last line.
        check = subprocess.run(
            ["python3", "-S", entry["checker"]],
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        last_line = [line for line in check.stdout.splitlines() if line.strip()][-1]
        self.assertEqual(last_line, entry["expect"])

    def test_description_fact_furnishings_and_decor(self):
        scenario = r"""
assert.match(run('descriptions.proof'), /another mind can check/i);
assert.equal(run('roomFact("proof")'), '1 result to re-check');

const interior = document.createElementNS('http://www.w3.org/2000/svg', 'g');
ctx.interior = interior;
run(`furnishings(interior, 'proof', 0, 0, false, []);`);
const marked = all(interior).filter(n => n.getAttribute('data-interior') === 'proof');
assert.equal(marked.length, 1, 'proof interior marker missing');
assert.equal(all(interior).filter(n => n.getAttribute('data-proof-book') !== null).length, 1);
assert.equal(all(interior).filter(n => n.getAttribute('data-proof-slate') !== null).length, 1);
const interiorText = all(interior).map(n => n.textContent).join(' ');
assert.match(interiorText, /1 result to re-check/);

const backDecor = document.createElementNS('http://www.w3.org/2000/svg', 'g');
const frontDecor = document.createElementNS('http://www.w3.org/2000/svg', 'g');
ctx.backDecor = backDecor;
ctx.frontDecor = frontDecor;
run(`decor(backDecor, 'proof', 0, 0, 160, true, false);`);
run(`decor(frontDecor, 'proof', 0, 0, 160, true, true);`);
assert.equal(all(backDecor).filter(n => n.getAttribute('data-decor') === 'proof').length, 1);
assert.equal(all(frontDecor).filter(n => n.getAttribute('data-decor') === 'proof').length, 1);
"""
        run_stage(scenario)

    def test_panel_shows_command_expectation_links_and_unique_ids(self):
        scenario = r"""
const root = mount('proof-root');
ctx.root = root;
run(`
data = {timezone: 'UTC'};
frame = {
  seq: 99200,
  rooms: [
    {id: 'proof', name: 'The Proof Room', status: 'open'},
    {id: 'gallery', name: 'The Gallery', status: 'open'},
    {id: 'assay', name: 'The Assay Room', status: 'open'},
  ],
  residents: [],
  tasks: [],
};
renderProofRoom(root);
`);
assertUniqueIds();
const body = all(root).map(n => n.textContent).join(' ');
for (const phrase of [
  'Check it yourself',
  'Fair Swaps After an Uneven Final Round',
  'python3 -S projects/fair-round-swaps/check.py',
  'PASS: exact finite checks support the implementations',
  'Read the proof',
  'Read the guide',
  'Read the checker',
  'See the finished exhibits in the Gallery',
  'See how source reviews were recorded in the Assay Room',
]) {
  assert(body.includes(phrase), 'missing phrase: ' + phrase);
}
const repo = 'https://github.com/Someblueman/emberhall/blob/main/';
const links = all(root).filter(node => node.tag === 'a');
for (const [text, path] of [
  ['Read the proof', 'projects/fair-round-swaps/proof.md'],
  ['Read the guide', 'projects/fair-round-swaps/README.md'],
  ['Read the checker', 'projects/fair-round-swaps/check.py'],
]) {
  const link = links.find(node => node.textContent === text);
  assert.equal(link?.href, repo + path, text);
}
const command = all(root).find(n => n.id === 'proof-run-fair-swaps');
assert(command && command.textContent.includes('check.py'));
assert(!all(root).some(n => n.tag === 'script'));
"""
        run_stage(scenario)

    def test_panel_disclosure_survives_live_refresh(self):
        scenario = r"""
const root = mount('room-content');
ctx.root = root;
run(`
data = {timezone: 'UTC'};
selected = 'proof';
current = true;
frame = {
  seq: 99200,
  at: 1796563500,
  rooms: [{id: 'proof', name: 'The Proof Room', status: 'open'}],
  residents: [],
  tasks: [],
  scars: [],
};
roomPanel = () => { clearCountingContents(root); renderProofRoom(root); };
lighting = drawHouse = renderViewContext = renderAuxiliaryViews = renderRecentGrowth = renderLately = () => {};
render = () => roomPanel();
`);
const row = () => all(root).find(n => n.className === 'proof-result');
const summary = () => row().children.find(n => n.tag === 'summary');

redraw('roomPanel()', {label: 'initial proof render'});
assert.equal(row().open, false, 'result starts closed');
toggle(row(), true, {deliver: false});
focus(summary());
redraw('refreshView(true)', {label: 'changed refresh with pending open disclosure'});
assert.equal(row().open, true, 'open disclosure survives refresh');
assert.equal(document.activeElement, summary(), 'summary keeps focus');
"""
        run_stage(scenario)

    def test_courtyard_slot_and_js_python_parity(self):
        proj = make_projection(PRESENT_TWENTY)
        _, scenes = scene.select_scenes(proj, {"projects": []})
        sc = scenes[0]
        self.assertEqual(len(sc["layouts"]), 20)
        _assert_no_overlap(self, sc["layouts"])
        by_id = {item["room"]["id"]: item for item in sc["layouts"]}
        self.assertEqual(by_id["proof"]["wing"], "memory")
        self.assertEqual((by_id["proof"]["col"], by_id["proof"]["row"]), (2, 2))
        self.assertIsNotNone(sc["courtyard"], "courtyard survives with proof room")
        for rect in sc["courtyard"]["zones"]:
            for item in sc["layouts"]:
                ov_x = rect["x"] < item["x"] + 180 and rect["x"] + rect["w"] > item["x"]
                ov_y = rect["y"] < item["y"] + item["depth"] and rect["y"] + item["depth"] > item["y"]
                self.assertFalse(ov_x and ov_y, "courtyard zone overlaps proof room")
        js = _run_js_scenes([proj])
        py = [
            {
                "totalDepth": s["totalDepth"],
                "span": s["span"],
                "bounds": s["bounds"],
                "courtyard": s["courtyard"],
                "layouts": [
                    {
                        "room": i["room"]["id"],
                        "members": [p["id"] for p in i["members"]],
                        "depth": i["depth"],
                        "label": i["label"],
                        "col": i["col"],
                        "row": i["row"],
                        "x": i["x"],
                        "y": i["y"],
                        "wing": i["wing"],
                        "wingName": i["wingName"],
                        "facing": i["facing"],
                        "opensToCourtyard": i["opensToCourtyard"],
                    }
                    for i in s["layouts"]
                ],
            }
            for s in scenes
        ]
        self.assertEqual(py, js[0])


if __name__ == "__main__":
    unittest.main()
