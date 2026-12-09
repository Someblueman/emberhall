"""The Anteroom shows open help requests, oldest first, with who asked and how long each has waited."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import unittest

from house import first_page_scene as scene
from house.body import export, waiting_view
from tests.house_page_stage import node_available, run_stage
from tests.support import HouseCase
from tests.test_workshop_ui import RendererMixin

ROOT = Path(__file__).resolve().parents[1]


class WaitingProjectionTests(HouseCase):
    def life(self, kind, actor="alice", **fields):
        return self.record.append("life", actor, {"kind": kind, **fields})

    def latest_waiting(self):
        return export(self.record)["frames"][-1]["waiting"]

    def test_projection_is_absent_when_nothing_waits(self):
        result = export(self.record)
        self.assertNotIn("waiting", result["frames"][-1])

    def test_open_requests_are_oldest_first_with_who_and_reason(self):
        self.life("help", actor="alice", request="first", reason="Please check the handoff.")
        self.life("help", actor="bob", request="second", reason="Review my contribution.")
        exported = export(self.record)
        frame = exported["frames"][-1]
        self.assertEqual([item["id"] for item in frame["waiting"]], ["first", "second"])
        first = frame["waiting"][0]
        self.assertEqual(first["resident"], "alice")
        self.assertEqual(first["status"], "pending")
        self.assertEqual(first["reason"], "Please check the handoff.")
        self.assertIsInstance(first["at"], float)
        # An earlier moment cannot show a later request (history isolation).
        earlier = exported["frames"][-2]
        self.assertEqual([item["id"] for item in earlier.get("waiting", [])], ["first"])
        before = exported["frames"][0]
        self.assertNotIn("waiting", before)

    def test_resolved_requests_leave_the_queue(self):
        self.record.append("arrive", "watch-keeper", {"name": "Watch keeper"})
        self.life("help", actor="alice", request="live", reason="Live request.")
        self.life("help", actor="alice", request="done", reason="Finished request.")
        self.life("help-resolved", actor="watch-keeper", request="done", reason="Answered.")
        self.assertEqual([item["id"] for item in self.latest_waiting()], ["live"])

    def test_assignment_names_the_helper_only_when_the_record_knows_them(self):
        self.record.append("arrive", "watch-keeper", {"name": "Watch keeper"})
        self.life("help", request="needs-help", reason="Check the handoff.")
        self.life("run-start", actor="watch-keeper", run="helper", resident="resident-helper",
                  agent="codex", model="gpt-6.1-sol", source_head="a" * 40,
                  workspace="residents/helper", policy_revision="baseline", mode="work",
                  help_request="needs-help")
        self.record.append("arrive", "resident-helper", {"name": "Raven"})
        self.life("run-finish", actor="watch-keeper", run="helper", outcome="interrupted",
                  exit_code=None, usage={}, elapsed_seconds=1)

        frames = export(self.record)["frames"][-4:]
        pending, admitted, arrived, requeued = (frame["waiting"][0] for frame in frames)
        self.assertEqual([item["status"] for item in (pending, admitted, arrived, requeued)],
                         ["pending", "assigned", "assigned", "pending"])
        self.assertEqual(arrived["assigned_resident"], "resident-helper")
        for item in (pending, admitted, requeued):
            self.assertNotIn("assigned_resident", item)

    def test_reason_preview_is_bounded_and_single_line(self):
        self.life("help", actor="alice", request="long", reason="  word " + "x" * 500 + " end  ")
        item = self.latest_waiting()[0]
        self.assertLessEqual(len(item["reason"]), 160)
        self.assertNotIn("\n", item["reason"])
        self.assertNotIn("  ", item["reason"])


class WaitingViewTests(unittest.TestCase):
    def test_exclusions_mirror_the_resident_inbox(self):
        from house.life import NOTES

        state = {
            "life": {"requests": {
                "live": {"resident": "alice", "reason": "Live.", "at": 10.0, "status": "pending"},
                "assigned": {"resident": "bob", "reason": "Taken.", "at": 20.0, "status": "assigned",
                             "task": "build"},
                "resolved": {"resident": "alice", "reason": "Done.", "at": 5.0, "status": "resolved"},
                "note": {"resident": "alice", "reason": "A note.", "at": 15.0, "status": "pending",
                         "target_resident": "bob"},
                "withdrawn-work": {"resident": "alice", "reason": "Stale.", "at": 1.0,
                                   "status": "pending", "task": "gone"},
                "review": {"resident": "alice", "reason": "Review.", "at": 30.0,
                           "status": "pending", "review_run": "run1"},
            }},
            "tasks": {"gone": {"status": "withdrawn"}, "build": {"status": "claimed"}},
            "residents": {"alice": {"name": "Alice"}, "bob": {"name": "Bob"}},
            "maintenance": {"migrations": {NOTES: {}}},
        }
        items = waiting_view(state, 99)
        self.assertEqual([item["id"] for item in items], ["live", "assigned", "review"])
        self.assertEqual(items[0]["resident"], "alice")
        self.assertEqual(items[2]["review_run"], "run1")

    def test_without_migrations_a_targeted_request_is_plain_queue(self):
        state = {
            "life": {"requests": {
                "targeted": {"resident": "alice", "reason": "Help me.", "at": 10.0,
                             "status": "pending", "target_resident": "bob"},
            }},
            "tasks": {},
            "residents": {"alice": {"name": "Alice"}},
            "maintenance": {"migrations": {}},
        }
        self.assertEqual([item["id"] for item in waiting_view(state, 99)], ["targeted"])

    def test_no_open_requests_returns_none(self):
        state = {"life": {"requests": {}}, "tasks": {}, "maintenance": {"migrations": {}}}
        self.assertIsNone(waiting_view(state, 99))


@unittest.skipUnless(node_available(), "Node executes the shipped renderer")
class AnteroomRoomTests(RendererMixin, unittest.TestCase):
    def test_description_fact_furnishings_and_decor(self):
        scenario = r"""
assert.match(run('descriptions.anteroom'), /waiting for a second/i);
run(`
data = {timezone: 'UTC'};
frame = {rooms: [], residents: [], waiting: [{id: 'w2', resident: 'r', status: 'assigned', at: 2000, reason: 'Check that.'},
  {id: 'w1', resident: 'r', status: 'pending', at: 1000, reason: 'Check this.'}]};
`);
assert.equal(run('roomFact("anteroom")'), '2 open requests');
run(`frame.waiting = [];`);
assert.equal(run('roomFact("anteroom")'), '');

const interior = document.createElementNS('http://www.w3.org/2000/svg', 'g');
ctx.interior = interior;
run(`furnishings(interior, 'anteroom', 0, 0, false, []);`);
const marked = all(interior).filter(n => n.getAttribute('data-interior') === 'anteroom');
assert.equal(marked.length, 1, 'anteroom interior marker missing');

const backDecor = document.createElementNS('http://www.w3.org/2000/svg', 'g');
const frontDecor = document.createElementNS('http://www.w3.org/2000/svg', 'g');
ctx.backDecor = backDecor;
ctx.frontDecor = frontDecor;
run(`decor(backDecor, 'anteroom', 0, 0, 160, true, false);`);
run(`decor(frontDecor, 'anteroom', 0, 0, 160, true, true);`);
assert.equal(all(backDecor).filter(n => n.getAttribute('data-decor') === 'anteroom').length, 1);
assert.equal(all(frontDecor).filter(n => n.getAttribute('data-decor') === 'anteroom').length, 1);
"""
        run_stage(scenario)

    def test_panel_lists_oldest_first_with_wait_and_request_labels(self):
        scenario = r"""
const root = mount('anteroom-root');
ctx.root = root;
run(`
data = {timezone: 'UTC'};
current = false;
frame = {
  seq: 111050,
  at: 1796817000,
  rooms: [
    {id: 'anteroom', name: 'The Anteroom', status: 'open'},
    {id: 'assay', name: 'The Assay Room', status: 'open'},
    {id: 'workshop', name: 'The Workshop', status: 'open'},
  ],
  residents: [
    {id: 'r-alice', name: 'Alice', room: 'anteroom', pose: 'standing'},
    {id: 'r-bob', name: 'Bob', room: 'workshop', pose: 'standing'},
  ],
  tasks: [{id: 'small-work', title: 'Repair the latch', status: 'open'}],
  waiting: [
    {id: 'source-review-old', resident: 'r-alice', status: 'pending', at: 1796817000 - 7200, reason: 'Review my stopped contribution.', review_run: 'run-old'},
    {id: 'task-ask', resident: 'r-bob', status: 'assigned', at: 1796817000 - 600, reason: 'Take my small task.', task: 'small-work', target_resident: 'r-alice', assigned_resident: 'r-alice'},
  ],
};
renderAnteroomRoom(root);
`);
assertUniqueIds();
const body = all(root).map(n => n.textContent).join(' ');
assert(body.includes('Open requests for help'), 'heading missing');
assert(body.includes('Showing 2 of 2 listed requests · oldest first.'), 'count missing');
const rows = all(root).filter(n => n.className === 'anteroom-row');
assert.equal(rows.length, 2, 'two rows expected');
assert.equal(rows[0].id, 'anteroom-source-review-old', 'oldest first: ' + rows.map(r => r.id).join(','));
assert.equal(rows[1].id, 'anteroom-task-ask', 'oldest first: ' + rows.map(r => r.id).join(','));
assert.match(rows[0].textContent, /Awaiting assignment/);
assert.match(rows[1].textContent, /Assigned to Alice/);
assert.doesNotMatch(rows[1].textContent, /Asked of Alice/);
assert(body.includes('Alice'), 'asker name missing');
assert(body.includes('Review my stopped contribution.'), 'reason missing');
assert(body.includes('2h'), 'wait duration missing');
const links = all(root).filter(n => n.tag === 'a');
assert(links.some(n => n.href === '#room/assay'), 'assay cross-link missing');
assert(body.includes('Repair the latch'), 'requested task title missing');
assert(!body.includes('small-work'), 'task ID shown in place of a title');
const follow = all(root).find(n => n.id === 'anteroom-task-ask-workshop');
assert.equal(follow.tag, 'button');
assert.equal(follow.getAttribute('aria-label'), 'Open task history for Repair the latch in the Workshop');
assert(!all(root).some(n => n.tag === 'script'), 'script injection');

const filter = document.getElementById('anteroom-filter');
const results = all(root).find(n => n.getAttribute('role') === 'status');
assert.equal(all(root).find(n => n.tag === 'label').htmlFor, filter.id);
filter.focus();
filter.value = 'assigned';
filter.dispatchEvent('change');
assert.deepEqual(rows.filter(row => !row.hidden).map(row => row.id), ['anteroom-task-ask']);
assert.match(results.textContent, /Showing 1 of 2/);
assert.equal(document.activeElement, filter);
filter.value = 'pending';
filter.dispatchEvent('change');
assert.deepEqual(rows.filter(row => !row.hidden).map(row => row.id), ['anteroom-source-review-old']);

run(`
selected = 'anteroom';
frame.waiting = [frame.waiting[1]];
preserveRefreshPosition(() => { root.replaceChildren(); renderAnteroomRoom(root); });
`);
const refreshedFilter = document.getElementById('anteroom-filter');
assert.equal(refreshedFilter.value, 'pending');
assert.equal(document.activeElement, refreshedFilter);
assert.match(root.textContent, /No requests match this filter/);
refreshedFilter.value = 'all';
refreshedFilter.dispatchEvent('change');
assert.match(root.textContent, /Showing 1 of 1 listed request/);
run(`
delete frame.waiting[0].assigned_resident;
root.replaceChildren();
renderAnteroomRoom(root);
`);
assert.match(root.textContent, /Assigned/);
assert.doesNotMatch(root.textContent, /Assigned to/);
assert.match(root.textContent, /Asked of Alice/);
"""
        run_stage(scenario)

    def test_unavailable_task_has_no_misleading_workshop_link(self):
        run_stage(r"""
const root = mount('anteroom-missing-task');
ctx.root = root;
run(`
data = {timezone: 'UTC'};
current = false;
frame = {
  seq: 20, at: 1000, residents: [],
  rooms: [{id: 'workshop', status: 'open'}],
  waiting: [{id: 'missing', task: 'later-task', at: 900}],
};
data.frames = [frame, {seq: 21, tasks: [{id: 'later-task', title: 'Later task', status: 'open'}]}];
renderAnteroomRoom(root);
`);
assert(all(root).some(n => n.textContent === 'Task details are unavailable at this moment.'));
assert(!all(root).some(n => n.id === 'anteroom-missing-workshop'));
assert(!all(root).some(n => n.textContent === 'Later task'));
""")

    def test_opening_request_selects_task_and_preserves_viewed_moment(self):
        self.run_renderer(r'''
draw([
  {id:'other',title:'Other work',status:'open'},
  {id:'latch',title:'Repair the latch',status:'open'}
]);
const moment=frame;
moment.rooms.push({id:'anteroom',name:'The Anteroom',status:'open'});
moment.waiting=[{id:'help',task:'latch',at:900,reason:'Help with the latch.'}];
data.frames=[moment,{...moment,seq:11,tasks:[]}];
drawHouse=()=>{};dormControls=()=>{};
openRoomReaders.delete('workshop');openRoomReaders.add('anteroom');
workshopState.selectedId='other';workshopState.query='other';
selected='anteroom';roomPanel();
$('anteroom-help-workshop').click();
assert.equal(selected,'workshop');
assert.equal(frame,moment);assert.equal(current,false);
assert.equal(workshopState.selectedId,'latch');
assert.match(text($('workshop-detail')),/Repair the latch/);
assert.equal(document.activeElement.id,'workshop-detail');
assert(document.activeElement.scrolled);
''')

    def test_empty_state_and_literal_reasons(self):
        scenario = r"""
const root = mount('anteroom-empty');
ctx.root = root;
run(`
data = {timezone: 'UTC'};
current = false;
frame = {
  seq: 111000,
  at: 1796817000,
  rooms: [{id: 'anteroom', name: 'The Anteroom', status: 'open'}],
  residents: [],
};
renderAnteroomRoom(root);
`);
const body = all(root).map(n => n.textContent).join(' ');
assert(body.includes('Nothing is waiting for help at this moment.'), 'empty state missing');
assert.equal(all(root).filter(n => n.className === 'anteroom-row').length, 0, 'no rows when nothing waits');

root.replaceChildren();
run(`
frame = {
  seq: 111050,
  at: 1796817000,
  rooms: [{id: 'anteroom', name: 'The Anteroom', status: 'open'}],
  residents: [],
  waiting: [
    {id: 'danger', resident: 'r', status: 'pending', at: 1796817000 - 60, reason: '<script>check</script>'},
  ],
};
renderAnteroomRoom(root);
`);
assert(!all(root).some(n => n.tag === 'script'), 'reason must render as text, never HTML');
const rendered = all(root).map(n => n.textContent).join(' ');
assert(rendered.includes('<script>check</script>'), 'reason shown literally');
"""
        run_stage(scenario)

    def test_door_guide_and_panel_dispatch_cover_the_anteroom(self):
        source = (ROOT / "site" / "house.js").read_text(encoding="utf-8")
        self.assertIn('anteroom: ["See what waits for help"', source)
        self.assertIn('if(openRoom?.id==="anteroom") renderAnteroomRoom(content);', source)

    def test_courtyard_annex_slot_and_python_parity(self):
        source = (ROOT / "site" / "house.js").read_text(encoding="utf-8")
        self.assertIn('anteroom: {col: 0, row: 5, wing: "annex", facing: "north"}', source)
        self.assertEqual(scene.COURTYARD_SLOTS["anteroom"],
                         {"col": 0, "row": 5, "wing": "annex", "facing": "north"})

        script = r"""
const fs=require('node:fs');
const {scene}=require('./scripts/first_page_preview.js');
const proj=JSON.parse(fs.readFileSync(0,'utf8'));
function simplify(s){return s.layouts.map(i=>({room:i.room.id,col:i.col,row:i.row,x:i.x,y:i.y,
  depth:i.depth,label:i.label,wing:i.wing,wingName:i.wingName,facing:i.facing}));}
const out=(floors=[...new Set(proj.frames.at(-1).rooms.map(r=>r.floor??0))])
  .map(l=>simplify(scene(proj.frames.at(-1),l)));
process.stdout.write(JSON.stringify(out));
"""
        from tests.test_courtyard_plan import PRESENT_NINETEEN, make_projection

        rooms = PRESENT_NINETEEN + [
            {"id": "proof", "name": "The Proof Room", "floor": 0, "status": "open"},
            {"id": "seedhouse", "name": "The Seedhouse", "floor": 0, "status": "open"},
            {"id": "anteroom", "name": "The Anteroom", "floor": 0, "status": "open"},
        ]
        proj = make_projection(rooms, seq=96980)
        result = subprocess.run(["node", "-e", script], input=json.dumps(proj),
                                text=True, capture_output=True, cwd=ROOT, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        js_layouts = json.loads(result.stdout)[0]
        _, scenes = scene.select_scenes(proj, {"projects": []})
        py_layouts = scenes[0]["layouts"]
        self.assertEqual(len(js_layouts), len(py_layouts))
        js_by_id = {item["room"]: item for item in js_layouts}
        for item in py_layouts:
            js = js_by_id[item["room"]["id"]]
            for key in ("col", "row", "x", "y", "depth", "label", "wing", "wingName", "facing"):
                self.assertEqual(js[key], item[key], f"{item['room']['id']}.{key}")
        anteroom = js_by_id["anteroom"]
        self.assertEqual((anteroom["col"], anteroom["row"]), (0, 5))
        self.assertEqual(anteroom["wing"], "annex")


if __name__ == "__main__":
    unittest.main()
