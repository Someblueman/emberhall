"""Courtyard architectural plan, JS/Python geometry parity, and collision tests."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from house import first_page_scene as scene
from tests.house_page_stage import node_available, run_stage

ROOT = Path(__file__).resolve().parents[1]

FOUNDING_FIVE = [
    {"id": "door", "name": "The Door", "floor": 0, "status": "open"},
    {"id": "hearth", "name": "The Hearth", "floor": 0, "status": "open"},
    {"id": "workshop", "name": "The Workshop", "floor": 0, "status": "open"},
    {"id": "archive", "name": "The Archive", "floor": 0, "status": "open"},
    {"id": "council", "name": "The Council", "floor": 0, "status": "open"},
]

MID_GROWTH_FIFTEEN = FOUNDING_FIVE + [
    {"id": "bedroom", "name": "The Beds", "floor": 0, "status": "open"},
    {"id": "salvage", "name": "The Salvage Room", "floor": 0, "status": "open"},
    {"id": "study", "name": "The Study", "floor": 0, "status": "open"},
    {"id": "parlor", "name": "The Parlor", "floor": 0, "status": "open"},
    {"id": "gallery", "name": "The Gallery", "floor": 0, "status": "open"},
    {"id": "chronicle", "name": "The Chronicle Room", "floor": 0, "status": "open"},
    {"id": "counting", "name": "The Counting Room", "floor": 0, "status": "open"},
    {"id": "assay", "name": "The Assay Room", "floor": 0, "status": "open"},
    {"id": "steward", "name": "The Steward's Desk", "floor": 0, "status": "open"},
    {"id": "longtable", "name": "The Long Table", "floor": 0, "status": "open"},
]

PRESENT_NINETEEN = MID_GROWTH_FIFTEEN + [
    {"id": "toolshed", "name": "The Tool Shed", "floor": 0, "status": "open"},
    {"id": "bench", "name": "The Repair Bench", "floor": 0, "status": "open"},
    {"id": "library", "name": "The Library", "floor": 0, "status": "open"},
    {"id": "charter", "name": "The Charter Room", "floor": 0, "status": "open"},
]

EXPECTED_WINGS = {
    "door": "living",
    "hearth": "living",
    "parlor": "living",
    "bedroom": "living",
    "workshop": "making",
    "toolshed": "making",
    "bench": "making",
    "salvage": "making",
    "gallery": "making",
    "council": "council",
    "steward": "council",
    "charter": "council",
    "study": "council",
    "longtable": "council",
    "archive": "memory",
    "library": "memory",
    "chronicle": "memory",
    "assay": "memory",
    "counting": "memory",
}


def make_projection(rooms, residents=None, seq=96000):
    return {
        "house_id": "emberhall-test",
        "journal_head": "journal-head-test",
        "source_head": "source-head-test",
        "frames": [{
            "seq": seq,
            "at": 1796540000,
            "rooms": rooms,
            "residents": residents or [],
            "tasks": [],
        }],
    }


def write_courtyard_viewer_fixture(destination, rooms, residents=None, title_suffix="19 rooms"):
    """Build a self-contained local page-viewer fixture for courtyard verification."""
    snapshot = json.loads((ROOT / "site/history.json").read_text(encoding="utf-8"))
    moment = snapshot["frames"][-1]
    moment["seq"] = 96200
    moment["rooms"] = [dict(r) for r in rooms]
    moment["residents"] = [dict(p) for p in (residents or [])]
    moment["tasks"] = []
    snapshot.update(
        name=f"Emberhall · courtyard check ({title_suffix})",
        frames=[moment],
        journal_head="courtyard-fixture",
        source_head="courtyard-fixture",
        commits=[],
    )
    payload = json.dumps(snapshot, separators=(",", ":")).replace("<", "\\u003c")
    intercept = (
        "<script>const courtyardFixture=" + payload + r""";
window.fetch=async url=>{
 const path=String(url).split('?')[0];
 if(path.endsWith('history.json'))return {ok:true,json:async()=>structuredClone(courtyardFixture)};
 if(path.endsWith('head.json'))return {ok:true,json:async()=>({journal_head:'courtyard-fixture',source_head:'courtyard-fixture'})};
 return {ok:false,status:404,json:async()=>({})};
};</script>"""
    )
    metrics = r"""<p id="courtyard-metrics" role="status" style="padding:16px;max-width:65ch;overflow-wrap:anywhere">Checking courtyard layout…</p>
<script>
function checkCourtyard(){
 const svg=document.getElementById('house');
 const rooms=[...svg.querySelectorAll('.room-hit')];
 if(!rooms.length){setTimeout(checkCourtyard,100);return;}
 const rects=[...svg.querySelectorAll('.life-tag rect')];
 const boxes=rects.map(n=>n.getBBox());
 const labels=[...svg.querySelectorAll('.room-label')].map(n=>n.getBBox());
 const facts=[...svg.querySelectorAll('.room-fact')].map(n=>n.getBBox());
 const interior=[...svg.querySelectorAll('.resident-label')].map(n=>n.getBBox());
 const allLabels=[...labels,...facts,...interior];
 const hit=(a,b)=>a.x<b.x+b.width&&a.x+a.width>b.x&&a.y<b.y+b.height&&a.y+a.height>b.y;
 let tagHits=0,tagLabelHits=0,labelHits=0,clipped=0;
 const vb=svg.viewBox.baseVal;
 boxes.forEach((a,i)=>{
  tagHits+=boxes.slice(0,i).filter(b=>hit(a,b)).length;
  tagLabelHits+=allLabels.filter(b=>hit(a,b)).length;
  if(a.x<vb.x||a.y<vb.y||a.x+a.width>vb.x+vb.width||a.y+a.height>vb.y+vb.height)clipped++;
 });
 labels.forEach((a,i)=>{labelHits+=labels.slice(0,i).filter(b=>hit(a,b)).length;});
 const drawing=svg.getBoundingClientRect();
 const nodes=svg.querySelectorAll('*').length;
 document.getElementById('courtyard-metrics').textContent=JSON.stringify({
  rooms:rooms.length,tags:boxes.length,svgNodes:nodes,
  viewBox:[Math.round(vb.x),Math.round(vb.y),Math.round(vb.width),Math.round(vb.height)],
  rendered:[Math.round(drawing.width),Math.round(drawing.height)],
  tagHits,tagLabelHits,labelHits,clipped,
  courtyardPresent:Boolean(svg.querySelector('.courtyard-plaza'))
 });
}
setTimeout(checkCourtyard,250);
document.addEventListener('click',()=>setTimeout(checkCourtyard,150));
</script>"""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    site_rel = Path(
        __import__("os").path.relpath(ROOT / "site", destination.resolve().parent)
    ).as_posix()
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    html = html.replace(
        "globalThis.EmberhallBoundedHistoryEnabled=true",
        "globalThis.EmberhallBoundedHistoryEnabled=false",
    )
    html = html.replace('href="house.css', f'href="{site_rel}/house.css')
    for script_name in (
        "dom-patch.js",
        "gallery-room.js",
        "archive-room.js",
        "study-room.js",
        "hall-in-words.js",
    ):
        html = html.replace(f'src="{script_name}', f'src="{site_rel}/{script_name}')
    html = html.replace('<script src="house.js', intercept + f'<script src="{site_rel}/house.js')
    html = html.replace("</body>", metrics + "</body>")
    destination.write_text(html, encoding="utf-8")
    return destination


def _run_js_scenes(cases):
    script = r"""
const fs=require('node:fs');
const {scene}=require('./scripts/first_page_preview.js');
const cases=JSON.parse(fs.readFileSync(0,'utf8'));
const simplify=s=>({
  totalDepth:s.totalDepth,
  span:s.span,
  bounds:s.bounds,
  courtyard:s.courtyard,
  layouts:s.layouts.map(i=>({
    room:i.room.id,
    members:i.members.map(p=>p.id),
    depth:i.depth,
    label:i.label,
    col:i.col,
    row:i.row,
    x:i.x,
    y:i.y,
    wing:i.wing,
    wingName:i.wingName,
    facing:i.facing,
    opensToCourtyard:i.opensToCourtyard
  }))
});
const out=cases.map(proj=>{
  const f=proj.frames.at(-1);
  const floors=[...new Set(f.rooms.map(r=>r.floor??0))].sort((a,b)=>a-b);
  return (floors.length?floors:[0]).map(l=>simplify(scene(f,l)));
});
process.stdout.write(JSON.stringify(out));
"""
    result = subprocess.run(
        ["node", "-e", script],
        input=json.dumps(cases),
        text=True,
        capture_output=True,
        cwd=ROOT,
        check=True,
    )
    return json.loads(result.stdout)


class CourtyardPlanTests(unittest.TestCase):
    def _assert_no_room_overlap(self, layouts):
        for i, a in enumerate(layouts):
            for b in layouts[i + 1:]:
                overlap_x = a["x"] < b["x"] + 180 and a["x"] + 180 > b["x"]
                overlap_y = a["y"] < b["y"] + b["depth"] and a["y"] + a["depth"] > b["y"]
                self.assertFalse(
                    overlap_x and overlap_y,
                    f"Rooms {a['room']['id']} and {b['room']['id']} overlap: {a} vs {b}",
                )

    def test_nineteen_rooms_form_four_wings_around_open_courtyard(self):
        proj = make_projection(PRESENT_NINETEEN)
        _, scenes = scene.select_scenes(proj, {"projects": []})
        self.assertEqual(len(scenes), 1)
        sc = scenes[0]
        layouts = sc["layouts"]
        self.assertEqual(len(layouts), 19)
        self._assert_no_room_overlap(layouts)

        # Every canonical room sits in its designated wing.
        by_id = {item["room"]["id"]: item for item in layouts}
        for rid, expected_wing in EXPECTED_WINGS.items():
            self.assertEqual(by_id[rid]["wing"], expected_wing, rid)

        # Compact courtyard bounding box cuts horizontal bloat dramatically vs old 2068 strip.
        vb_x, vb_y, vb_w, vb_h = sc["bounds"]
        self.assertLess(vb_w, 1600, f"Courtyard viewBox too wide: {sc['bounds']}")
        self.assertGreater(vb_w / vb_h, 1.15)
        self.assertLess(vb_w / vb_h, 1.85)

        # Central Hearth Courtyard exists and does not overlap any room footprint.
        courtyard = sc["courtyard"]
        self.assertIsNotNone(courtyard)
        for rect in courtyard["zones"]:
            for item in layouts:
                ov_x = rect["x"] < item["x"] + 180 and rect["x"] + rect["w"] > item["x"]
                ov_y = rect["y"] < item["y"] + item["depth"] and rect["y"] + rect["h"] > item["y"]
                self.assertFalse(ov_x and ov_y, f"Courtyard zone {rect} overlaps {item['room']['id']}")

        # Row-major painter's order: every room's row/col is non-decreasing.
        keys = [(item["row"], item["col"]) for item in layouts]
        self.assertEqual(keys, sorted(keys))

    def test_organic_growth_from_founding_five_to_future_annex(self):
        future = PRESENT_NINETEEN + [
            {"id": "observatory", "name": "The Observatory", "floor": 0, "status": "open"},
            {"id": "kiln", "name": "The Kiln", "floor": 0, "status": "open"},
            {"id": "greenhouse", "name": "The Greenhouse", "floor": 0, "status": "open"},
            {"id": "belltower", "name": "The Bell Tower", "floor": 0, "status": "open"},
        ]
        widths = {}
        for label, rooms in (
            ("five", FOUNDING_FIVE),
            ("fifteen", MID_GROWTH_FIFTEEN),
            ("nineteen", PRESENT_NINETEEN),
            ("twentythree", future),
        ):
            _, scenes = scene.select_scenes(make_projection(rooms), {"projects": []})
            sc = scenes[0]
            self._assert_no_room_overlap(sc["layouts"])
            self.assertIsNotNone(sc["courtyard"], label)
            widths[label] = sc["bounds"][2]
            if label == "twentythree":
                annex = [i for i in sc["layouts"] if i["wing"] == "annex"]
                self.assertEqual(len(annex), 4)
        # Founding 5-room core is significantly more compact than the 19-room house.
        self.assertLess(widths["five"], widths["fifteen"])
        self.assertLessEqual(widths["fifteen"], widths["nineteen"] + 40)

    def test_crowded_rooms_expand_without_overlapping_neighbors(self):
        residents = [
            {"id": f"w{i}", "name": f"Maker {i}", "room": "workshop", "pose": "working", "presence": "awake"}
            for i in range(36)
        ] + [
            {"id": f"h{i}", "name": f"Speaker {i}", "room": "hearth", "pose": "talking", "presence": "awake"}
            for i in range(24)
        ]
        _, scenes = scene.select_scenes(make_projection(PRESENT_NINETEEN, residents), {"projects": []})
        sc = scenes[0]
        self._assert_no_room_overlap(sc["layouts"])
        by_id = {i["room"]["id"]: i for i in sc["layouts"]}
        self.assertGreater(by_id["workshop"]["depth"], 400)
        self.assertGreater(by_id["hearth"]["depth"], 240)
        # Courtyard zones remain clear of expanded room floors.
        for rect in sc["courtyard"]["zones"]:
            for item in sc["layouts"]:
                ov_x = rect["x"] < item["x"] + 180 and rect["x"] + rect["w"] > item["x"]
                ov_y = rect["y"] < item["y"] + item["depth"] and rect["y"] + rect["h"] > item["y"]
                self.assertFalse(ov_x and ov_y, f"Crowded room overlaps courtyard: {item['room']['id']}")

    @unittest.skipUnless(shutil.which("node"), "Node is needed for JS/Python geometry parity")
    def test_js_and_python_courtyard_parity_across_room_counts(self):
        crowded_residents = [
            {"id": f"p{i}", "name": f"Person {i}", "room": "hearth" if i < 20 else "workshop",
             "pose": "unconfirmed" if i == 0 else "working", "presence": "awake"}
            for i in range(42)
        ]
        annex = [
            {"id": f"annex-{i}", "name": f"The Annex {i}", "floor": 0, "status": "open"}
            for i in range(5)
        ]
        rooms = PRESENT_NINETEEN + annex
        cases = [make_projection(rooms[:count], residents)
                 for count in range(25) for residents in ([], crowded_residents)]
        cases.append(make_projection(PRESENT_NINETEEN + [
            dict(annex[0], floor=1),
            dict(annex[1], floor=1),
            dict(annex[2], floor=-1, status="closed"),
        ], crowded_residents))
        js_results = _run_js_scenes(cases)
        for idx, proj in enumerate(cases):
            with self.subTest(case=idx, rooms=len(proj["frames"][-1]["rooms"])):
                _, py_scenes = scene.select_scenes(proj, {"projects": []})
                if not py_scenes:
                    py_scenes = [scene._scene(proj["frames"][-1], 0)]
                for floor_scene in py_scenes:
                    self._assert_no_room_overlap(floor_scene["layouts"])
                py_norm = [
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
                    for s in py_scenes
                ]
                self.assertEqual(py_norm, js_results[idx])

    @unittest.skipUnless(node_available(), "Node executes actual live renderer")
    def test_live_renderer_courtyard_budget_labels_and_selection(self):
        rooms19_json = json.dumps(PRESENT_NINETEEN)
        scenario = f"""
const rooms19 = {rooms19_json};
mount('stage', 'div');
mount('house', 'svg');
ctx.__rooms19 = rooms19;

// 1) R5 SVG node budget check on the 13-room empty scene (must stay <= 811).
run(`data={{name:'Emberhall',frames:[],scars:[]}};current=false;
frame={{seq:1,at:1000,rooms:['door','hearth','workshop','archive','council','bedroom',
'counting','assay','study','parlor','gallery','chronicle','salvage'].map(id=>({{id,name:id}})),
residents:[],runs:[],scars:[],tasks:[],council:{{pending:0}},lessons:0}};data.frames=[frame];`);
redraw('drawHouse()', {{ label: '13-room empty courtyard' }});
const house = document.getElementById('house');
const empty13 = all(house);
assert(empty13.length <= 811, `13-room empty courtyard exceeded R5 node budget: ${{empty13.length}} > 811`);
assert(findOne('.courtyard-plaza', house), 'missing courtyard-plaza element');

// 2) In the crowded 19-room scene, every room keeps its keyboard and click handlers.
run(`frame={{seq:2,at:2000,rooms:__rooms19,
residents:Array.from({{length:18}},(_,i)=>({{id:'r'+i,name:'Resident '+i,
room:__rooms19[i%__rooms19.length].id,pose:i%6===0?'sleeping':'working',
agent:['codex','opencode','muse','agy'][i%4],presence:i%6===0?'asleep':'awake'}})),
runs:[],scars:[],tasks:[],council:{{pending:0}},lessons:0}};data.frames=[frame];`);
redraw('drawHouse()', {{ label: '19-room crowded courtyard' }});
const controls = find('[role="button"]', house);
assert.equal(controls.length, 19);
for (const c of controls) {{
  assert.equal(c.isConnected, true);
  assert.equal(c.getAttribute('tabindex'), '0');
  assert(c._listeners.has('click') && c._listeners.get('click').length > 0);
  assert(c._listeners.has('keydown') && c._listeners.get('keydown').length > 0);
}}
const vb = house.getAttribute('viewBox').split(' ').map(Number);
assert(vb[2] < 1600, `19-room live viewBox too wide: ${{vb}}`);
"""
        run_stage(scenario)

    @unittest.skipUnless(node_available(), "Node executes actual live renderer")
    def test_making_wing_rooms_have_distinct_decor_and_stay_lean(self):
        rooms19_json = json.dumps(PRESENT_NINETEEN)
        expected_wings_json = json.dumps(EXPECTED_WINGS)
        scenario = f"""
const rooms19 = {rooms19_json};
const expectedWings = {expected_wings_json};
mount('stage', 'div');
mount('house', 'svg');
ctx.__rooms19 = rooms19;

run(`data={{name:'Emberhall',frames:[],scars:[]}};current=false;
frame={{seq:10,at:2000,rooms:__rooms19,
residents:[
  {{id:'r-shed',name:'Wren',room:'toolshed',pose:'working',agent:'codex',presence:'awake'}},
  {{id:'r-bench',name:'Sorrel',room:'bench',pose:'working',agent:'agy',presence:'awake'}}
],
runs:[],scars:[],tasks:[],council:{{pending:0}},lessons:0}};data.frames=[frame];`);
redraw('drawHouse()', {{ label: '19-room making wing decor' }});
const house = document.getElementById('house');

for (const [roomId, wing] of Object.entries(expectedWings)) {{
  const node = findOne(`[data-room="${{roomId}}"]`, house);
  assert(node, `missing rendered room ${{roomId}}`);
  assert.equal(node.getAttribute('data-wing'), wing, `wrong wing for ${{roomId}}`);
}}

const toolshedRoom = findOne('[data-room="toolshed"]', house);
const toolshedDecor = find('[data-decor="toolshed"]', toolshedRoom);
assert.equal(toolshedDecor.length, 2, 'toolshed should render back and front data-decor="toolshed" groups');

const benchRoom = findOne('[data-room="bench"]', house);
const benchDecor = find('[data-decor="bench"]', benchRoom);
assert.equal(benchDecor.length, 2, 'bench should render back and front data-decor="bench" groups');
assert(findOne('.lantern-glow', benchRoom), 'awake bench should light its work lamp');

const salvageRoom = findOne('[data-room="salvage"]', house);
assert.equal(find('[data-decor]', salvageRoom).length, 0, 'salvage keeps generic crate/barrel/rope fallback');

const countDecor = (roomId, lit) => {{
  const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
  ctx.__g = g;
  run(`decor(__g, ${{JSON.stringify(roomId)}}, 0, 0, 160, ${{Boolean(lit)}}, false); decor(__g, ${{JSON.stringify(roomId)}}, 0, 0, 160, ${{Boolean(lit)}}, true);`);
  return all(g).length - 1;
}};
const salvageNodes = countDecor('salvage', true);
const shedNodes = countDecor('toolshed', true);
const benchNodes = countDecor('bench', true);
assert(shedNodes < salvageNodes, `toolshed decor (${{shedNodes}}) should stay leaner than salvage fallback (${{salvageNodes}})`);
assert(benchNodes < salvageNodes, `bench decor (${{benchNodes}}) should stay leaner than salvage fallback (${{salvageNodes}})`);
"""
        run_stage(scenario)

    @unittest.skipUnless(node_available(), "Node executes actual live renderer")
    def test_courtyard_history_scrubbing_preserves_focus_and_unique_ids(self):
        snapshots_json = json.dumps([
            {"label": "5-room founding", "seq": 5, "rooms": FOUNDING_FIVE},
            {"label": "15-room mid-growth", "seq": 15, "rooms": MID_GROWTH_FIFTEEN},
            {"label": "19-room present", "seq": 19, "rooms": PRESENT_NINETEEN},
            {"label": "return to 5-room founding", "seq": 20, "rooms": FOUNDING_FIVE},
        ])
        scenario = f"""
const snapshots = {snapshots_json};
mount('stage', 'div');
mount('house', 'svg');
ctx.__snapshots = snapshots;
run(`data={{name:'Emberhall',frames:[],scars:[]}};current=false;`);

let prevWorkshop = null;
for (let i = 0; i < snapshots.length; i++) {{
  run(`frame={{seq:__snapshots[${{i}}].seq,at:2000+${{i}}*60,rooms:__snapshots[${{i}}].rooms,
  residents:[{{id:'w1',name:'Bramble',room:'workshop',pose:'working',agent:'agy',presence:'awake'}}],
  runs:[],scars:[],tasks:[],council:{{pending:0}},lessons:0}};data.frames=[frame];`);
  redraw('drawHouse()', {{ label: snapshots[i].label }});
  const house = document.getElementById('house');
  const controls = find('[role="button"]', house);
  assert.equal(controls.length, snapshots[i].rooms.length, snapshots[i].label);
  assert(findOne('.courtyard-plaza', house), `courtyard missing on ${{snapshots[i].label}}`);
  assert(findOne('.courtyard-garden', house), `garden missing on ${{snapshots[i].label}}`);

  const workshop = document.getElementById('room-map-workshop');
  assert(workshop && workshop.isConnected, `workshop control connected on ${{snapshots[i].label}}`);
  if (prevWorkshop) {{
    assert.equal(prevWorkshop.isConnected, false, `previous workshop control detached on ${{snapshots[i].label}}`);
    assert.notEqual(workshop, prevWorkshop, `workshop control replaced on ${{snapshots[i].label}}`);
    assert.equal(document.activeElement, workshop, `keyboard focus preserved on ${{snapshots[i].label}}`);
  }} else {{
    focus(workshop);
    assert.equal(document.activeElement, workshop);
  }}
  prevWorkshop = workshop;
}}

const house = document.getElementById('house');
const wholeBox = house.getAttribute('viewBox');
run(`selected='workshop'; selectDrawingRoom(false);`);
const roomBox = house.getAttribute('viewBox');
assert.notEqual(roomBox, wholeBox, 'selecting a room zooms viewBox onto that room');
assert(document.getElementById('room-map-workshop').classList.contains('room-selected'));
run(`selected=null; selectDrawingRoom(false);`);
assert.equal(house.getAttribute('viewBox'), wholeBox, 'clearing selection restores full courtyard viewBox');
"""
        run_stage(scenario)


if __name__ == "__main__":
    unittest.main()
