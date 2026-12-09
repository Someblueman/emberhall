"""The Proof Room shows checkable results with the command that re-runs them."""
from __future__ import annotations

import json
from pathlib import Path
import shlex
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
        self.assertEqual(
            [entry["id"] for entry in catalogue],
            [
                "fair-swaps", "fair-ten-chores", "diffusion-resonance",
                "fixed-half-bound", "random-restarts", "five-marks",
                "isothermal-counterexample", "three-reaction-no-cycle",
            ],
        )
        for entry in catalogue:
            with self.subTest(entry=entry["id"]):
                proof_path = entry["proof"].split("#", 1)[0]
                guide_path = entry.get("readme", proof_path)
                for path in (proof_path, guide_path, entry["checker"]):
                    self.assertTrue((ROOT / path).is_file(), path)
                guide = (ROOT / guide_path).read_text(encoding="utf-8")
                self.assertIn(entry["run"], guide)
                self.assertIn(entry["expect"], guide)
                command = shlex.split(entry["run"])
                self.assertEqual(command[-1], entry["checker"])
                check = subprocess.run(
                    command, cwd=ROOT, capture_output=True, text=True, timeout=120
                )
                self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
                self.assertEqual(check.stdout.rstrip().splitlines()[-1], entry["expect"])

    def test_description_fact_furnishings_and_decor(self):
        scenario = r"""
assert.match(run('descriptions.proof'), /another mind can check/i);
assert.equal(run('roomFact("proof")'), '8 results to re-check');

const interior = document.createElementNS('http://www.w3.org/2000/svg', 'g');
ctx.interior = interior;
run(`furnishings(interior, 'proof', 0, 0, false, []);`);
const marked = all(interior).filter(n => n.getAttribute('data-interior') === 'proof');
assert.equal(marked.length, 1, 'proof interior marker missing');
assert.equal(all(interior).filter(n => n.getAttribute('data-proof-book') !== null).length, 1);
assert.equal(all(interior).filter(n => n.getAttribute('data-proof-slate') !== null).length, 1);
const interiorText = all(interior).map(n => n.textContent).join(' ');
assert.match(interiorText, /8 results to re-check/);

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
  'Three People, Ten Overlapping Chores',
  'python3 projects/fair-ten-chores/check.py',
  'The allocation complex is connected and simply connected.',
  'It verifies the triangle steps used in the proof',
  'Two Kinds of Resonance on a Diffusion Grid',
  'sums of 142 and 242 rates both equal 8591/100',
  'python3 projects/diffusion-resonance/check.py',
  'Direct conjugate averages: 496 modes on p=2..32 satisfy the proof bounds',
  'How Far Can This Codebook Grow?',
  'saved 19 twelve-bit words that end in zero',
  'at most 17 words that end in one',
  'python3 projects/two-deletion-codes/fixed_half_proof.py',
  'PASS: fixed-half bound 17 for 236 candidates',
  'When Random Restarts Really Are Best',
  'with a fixed hidden target',
  'finite three-quarter moment',
  'independent, identically distributed restart times',
  'The linked proof establishes the general result.',
  'python3 projects/conjugate-reset-global-minimum/check.py',
  'PASS all numerical challenges (not a proof or a priority certificate)',
  'Five Marks on a Line',
  'b / (5b + 4)',
  'nonperiodic packings',
  'python3 projects/five-marks/check.py',
  'Finite checks passed; read PROOF.md for the all-parameter argument.',
  'An Isothermal Graph That Is Not a Reducer',
  'a mutant of fitness 1/25 takes over more often',
  'python3 projects/isothermal-reducers/check.py',
  'PASS exact counterexample; independent review and priority remain separate',
  'A Three-Reaction System With No Periodic Orbit',
  'nonconstant periodic orbit in the nonnegative quadrant',
  'rejects a deliberately altered equation',
  'The result awaits independent mathematical review.',
  'python3 projects/three-reaction-no-cycle/check.py',
  'Exact algebra passed. Domain and orbit arguments are in proof.md.',
  'Read how the bound is checked',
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
for (const id of ['fair-swaps', 'fair-ten-chores', 'diffusion-resonance', 'fixed-half-bound', 'random-restarts', 'five-marks', 'isothermal-counterexample', 'three-reaction-no-cycle']) {
  const permalink = document.getElementById(`proof-permalink-${id}`);
  assert.equal(permalink.href, `#room/proof/${id}`);
  assert.match(permalink.getAttribute('aria-label'), /^Link to result: /);
}
for (const [id, project, proof = 'proof.md'] of [
  ['fair-swaps', 'fair-round-swaps'],
  ['fair-ten-chores', 'fair-ten-chores'],
  ['diffusion-resonance', 'diffusion-resonance'],
  ['random-restarts', 'conjugate-reset-global-minimum'],
  ['five-marks', 'five-marks', 'PROOF.md'],
  ['isothermal-counterexample', 'isothermal-reducers'],
  ['three-reaction-no-cycle', 'three-reaction-no-cycle'],
]) {
  const row = all(root).find(node => node.id === `proof-result-${id}`).parentNode;
  for (const [text, file] of [
    ['Read the proof', proof],
    ['Read the guide', 'README.md'],
    ['Read the checker', 'check.py'],
  ]) {
    const link = links.find(node => node.textContent === text && all(row).includes(node));
    assert.equal(link?.href, `${repo}projects/${project}/${file}`, text);
  }
}
const bound = all(root).find(node => node.id === 'proof-result-fixed-half-bound').parentNode;
assert.match(bound.textContent, /saved 19 twelve-bit words that end in zero/);
assert.match(bound.textContent, /at most 17 words that end in one/);
assert.match(bound.textContent, /PASS: fixed-half bound 17 for 236 candidates/);
const boundLinks = links.filter(node => all(bound).includes(node));
assert.deepEqual(boundLinks.map(node => [node.textContent, node.href]), [
  ['Read how the bound is checked', `${repo}projects/two-deletion-codes/README.md#fixed-half-bound-via-shared-proof-replay`],
  ['Read the checker', `${repo}projects/two-deletion-codes/fixed_half_proof.py`],
  ['Link to this result', '#room/proof/fixed-half-bound'],
]);
const command = all(root).find(n => n.id === 'proof-run-fair-swaps');
assert(command && command.textContent.includes('check.py'));
assert(!all(root).some(n => n.tag === 'script'));
"""
        run_stage(scenario)

    def test_copy_uses_the_visible_command_and_reports_clipboard_failures(self):
        run_stage(r"""
const root = mount('proof-root');
ctx.root = root;
const copied = [];
ctx.navigator = {clipboard: {async writeText(command) { copied.push(command); }}};
run(`frame = {rooms: []}; renderProofRoom(root);`);
assertUniqueIds();

const ids = ['fair-swaps', 'fair-ten-chores', 'diffusion-resonance', 'fixed-half-bound', 'random-restarts', 'five-marks', 'isothermal-counterexample'];
for (const id of ids) {
  const button = document.getElementById(`proof-copy-${id}`);
  const status = document.getElementById(`proof-copy-status-${id}`);
  assert.match(button.getAttribute('aria-label'), /^Copy command for .+/);
  assert.equal(status.getAttribute('role'), 'status');
  assert.equal(status.textContent, '');
  button.click();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(copied.at(-1), document.getElementById(`proof-run-${id}`).textContent);
  assert.equal(status.textContent, 'Command copied.');
}
assert.equal(copied.length, ids.length);

const button = document.getElementById('proof-copy-fair-swaps');
const status = document.getElementById('proof-copy-status-fair-swaps');
ctx.navigator.clipboard.writeText = async () => { throw new Error('Permission denied'); };
button.click();
await new Promise(resolve => setImmediate(resolve));
assert.equal(status.textContent, 'Select the command above and copy it manually.');
delete ctx.navigator.clipboard;
button.click();
assert.equal(status.textContent, 'Select the command above and copy it manually.');
""")

    def test_result_bookmark_opens_and_focuses_its_disclosure(self):
        scenario = r"""
const view = mount('house-view', 'section', {class: 'page-view'});
const card = mount('room-content', 'div', {class: 'room-card', tabindex: '-1'});
view.appendChild(card);
ctx.card = card;
run(`
current = true;
roomPanel = () => { clearCountingContents(card); renderProofRoom(card); };
lighting = drawHouse = renderViewContext = renderAuxiliaryViews = renderRecentGrowth = renderLately = () => {};
render = () => { selected = linkedRoom(); roomPanel(); };
bindViewRouting();
`);
assert.equal(document.activeElement, document.body, 'focus waits for the record');
run(`
frame = {seq: 99200, rooms: [{id: 'proof', status: 'open'}], residents: [], tasks: [], scars: []};
refreshView(true);
`);
const summary = id => document.getElementById(`proof-result-${id}`);
const first = 'fixed-half-bound';
const second = 'five-marks';
const other = 'fair-swaps';
assert.equal(run('selected'), 'proof');
assert.equal(document.activeElement, summary(first));
assert.equal(summary(first).parentElement.open, true);
assert.equal(summary(second).parentElement.open, false);

window.location.hash = `#room/proof/${second}`;
window.dispatchEvent('hashchange');
assert.equal(document.activeElement, summary(second));
assert.equal(summary(second).parentElement.open, true);
assert.equal(summary(first).parentElement.open, true);
assert.equal(summary(other).parentElement.open, false);

redraw('refreshView(true)');
assert.equal(document.activeElement, summary(second));
assert.equal(summary(second).parentElement.open, true);

window.location.hash = '#room/proof/retired-result';
window.dispatchEvent('hashchange');
assert.equal(run('selected'), 'proof');
assert.equal(document.activeElement, card);
assert.equal(summary(other).parentElement.open, false);
"""
        run_stage(scenario, location_hash="#room/proof/fixed-half-bound")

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
const summary = id => all(root).find(n => n.id === `proof-result-${id}`);
const row = id => summary(id).parentNode;
const opened = 'fair-ten-chores';
const closed = 'fair-swaps';

redraw('roomPanel()', {label: 'initial proof render'});
assert.equal(row(opened).open, false, 'result starts closed');
toggle(row(opened), true, {deliver: false});
focus(summary(opened));
redraw('refreshView(true)', {label: 'changed refresh with pending open disclosure'});
assert.equal(row(opened).open, true, 'open disclosure survives refresh');
assert.equal(row(closed).open, false, 'the other result stays closed');
assert.equal(document.activeElement, summary(opened), 'summary keeps focus');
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
