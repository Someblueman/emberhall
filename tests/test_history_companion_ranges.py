import copy
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from house import history_companion_ranges as ranges, history_room_index as rooms, history_summary_index as summaries
from house.history_portions import Archive, decoded_work, json_bytes
from house.public_history import Encoder, encode


class CompanionRangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        seam = ranges.RANGE_FRAMES + 1
        cls.seam = seam
        cls.identity = {"house_id": "house", "journal_head": "journal", "source_head": "source",
                        "last_sequence": seam + 3}
        cls.frames = []
        for seq in range(1, seam + 4):
            tasks = []
            if 5 <= seq <= 6:
                tasks.append({"id": "old", "title": "Earlier work", "status": "open"})
            if seam - 603 <= seq <= seam:
                title = "New title" if seq >= seam else "Earlier title"
                tasks.append({"id": "span", "title": title, "status": "open"})
            if seq == seam - ranges.LOOKBACK:
                tasks.append({"id": "new", "title": "New at the lookback boundary", "status": "open"})
            event = {"op": "life"}
            if seq in (7, seam + 1):
                event = {"op": "finish", "title": "old" if seq == 7 else "span"}
            elif seq in (seam - 2, seam - 1):
                event = {"op": "say", "actor": "resident", "title": "span"}
            elif seq == seam - ranges.LOOKBACK:
                event = {"op": "task", "actor": "resident"}
            cls.frames.append({"seq": seq, "at": seq * 5, "tasks": tasks, "event": event,
                               "rooms": [{"id": "workshop", "name": "Workshop",
                                          "status": "open" if seq >= seam - ranges.LOOKBACK else "construction"}],
                               "shelf": {"projects": [{"id": "project", "idea": "idea", "title": "Work",
                                                       "status": "done" if seq >= 2 else "active"}]}})
        projection = {**cls.identity, "frames": cls.frames, "version": 1}
        wire = encode(projection, chunked=True)
        cls.full_summary = summaries.build(projection)
        cls.full_room = rooms.build(projection)
        cls.files, cls.index = ranges.prepare(json_bytes(wire), {}, public_nodes=wire["nodes"],
                                              expected_identity=cls.identity)
        cls.portions = Archive(wire).export(lambda *_: None)

    def open(self, name, index):
        row = self.index["ranges"][index]
        descriptor = row[1 if name == "rooms" else 2]
        seal = ranges.seal_listing(name, descriptor, self.identity)
        return ranges.open_range(name, seal, self.files[seal["path"]], self.identity,
                                 index * ranges.RANGE_FRAMES + 1, row[0])

    def test_boundary_preserves_activity_titles_growth_and_completion_dates(self):
        room, summary = self.open("rooms", 1), self.open("summary", 1)
        self.assertEqual(room["sequences"], summary["sequences"])
        self.assertLess(len(summary["sequences"]), len(self.frames))
        self.assertNotIn("old", room["tasks"])
        self.assertIn("old", self.open("rooms", 0)["tasks"])
        self.assertEqual(room["tasks"]["new"]["events"][0][1]["label"], "Created")
        self.assertNotIn("Created", [row["label"] for _, row in room["tasks"]["span"]["events"]])
        self.assertEqual(self.full_room["tasks"]["old"]["events"][-1][1]["label"], "Finished")
        ordinal = summary["sequences"].index(self.seam)
        full_end = self.seam - 1
        activities = summaries.lately_events(summary, ordinal, 6)
        full_activities = summaries.lately_events(self.full_summary, full_end, 6)
        self.assertEqual([{**row, "index": summary["sequences"][row["index"]] - 1} for row in activities],
                         full_activities)
        self.assertEqual(rooms.task_title_at(room, "span", activities[0]["index"], self.frames[full_end]),
                         "Earlier title")
        now = self.frames[full_end]["at"]
        self.assertEqual(summaries.recent_growth(summary, ordinal, now),
                         summaries.recent_growth(self.full_summary, full_end, now))
        self.assertEqual([(summary["sequences"][i], idea) for i, idea in summary["completions"]], [(2, "idea")])
        finished = rooms.workshop_tasks(room, ordinal + 1, self.frames[full_end + 1], now)
        self.assertEqual([(task["id"], task["state"]) for task in finished], [("span", "done")])
        large_run = {**self.frames[full_end + 1], "runs": [{"notes": "x" * (rooms.MAX_RESULT_BYTES + 1)}]}
        self.assertEqual(rooms.workshop_tasks(room, ordinal + 1, large_run, now), finished)

    def test_listing_covers_all_frames_and_budget_uses_the_matching_pair(self):
        broken = copy.deepcopy(self.index)
        broken["ranges"][0][0] -= 1
        with self.assertRaisesRegex(ValueError, "coverage"):
            ranges.validate_index(broken, self.identity)
        cost = ranges.transfers(self.files, self.index)
        self.assertGreater(ranges.verify_visit(json_bytes(self.portions), self.index, cost, 0), max(cost))
        with self.assertRaisesRegex(ValueError, "cold visit"):
            ranges.verify_visit(json_bytes(self.portions), self.index, cost, 6_000_000)

    def test_cheap_range_can_contain_a_large_single_frame(self):
        wire = encode({**self.identity, "frames": self.frames[:2], "version": 1}, chunked=True)
        archive = Archive(wire)
        original = archive.portion

        def measured(first, stop):
            entry, body = original(first, stop)
            entry["bytes"] = 2_250_000 if first == 0 else 195_000
            return entry, body

        archive.portion = measured
        costs = [200_000, 3_350_000]
        with patch("house.history_portions.MAX_FRAMES", 1), patch.object(ranges, "RANGE_FRAMES", 1):
            with self.assertRaisesRegex(ValueError, "Portion exceeds byte budget"):
                archive.export(lambda *_: None, overhead=max(costs))
            listing = archive.export(lambda *_: None, overhead=lambda first, stop: ranges.range_reserve(costs, first, stop))
            index = {**self.identity, "last_sequence": 2}
            self.assertLess(ranges.verify_visit(json_bytes(listing), index, costs, 0), 3_550_000)

    def test_append_reuses_completed_ranges_and_projects_only_new_frames(self):
        def make(count, journal, frames=None):
            identity = {**self.identity, "journal_head": journal, "last_sequence": count}
            wire = encode({**identity, "frames": (frames or self.frames)[:count], "version": 1}, chunked=True)
            return json_bytes(wire), {}, {"public_nodes": wire["nodes"], "expected_identity": identity}

        body, parts, kwargs = make(self.seam - 1, "before")
        _, _, checkpoint = ranges.prepare_incremental(body, parts, **kwargs)
        self.assertIsNotNone(checkpoint)
        body, parts, kwargs = make(self.seam, "after")
        projected = []
        built_rooms = []
        original = ranges.PublicViews.frames
        original_add = rooms.Builder.add

        def counted(view, start=0):
            for frame in original(view, start):
                projected.append(frame["seq"])
                yield frame

        def added(builder, frame):
            built_rooms.append(frame["seq"])
            return original_add(builder, frame)

        with patch.object(ranges.PublicViews, "frames", counted), patch.object(rooms.Builder, "add", added):
            warm, warm_index, checkpoint = ranges.prepare_incremental(body, parts, **kwargs, checkpoint=checkpoint)
        self.assertEqual(projected, [self.seam])
        self.assertEqual(built_rooms, list(range(self.seam - ranges.LOOKBACK, self.seam + 1)))
        cold, cold_index = ranges.prepare(body, parts, **kwargs)
        self.assertEqual((warm, warm_index), (cold, cold_index))
        self.assertIsNotNone(checkpoint)

        body, parts, kwargs = make(self.seam + 2, "partial-append")
        projected.clear()
        with patch.object(ranges.PublicViews, "frames", counted):
            warm, warm_index, _ = ranges.prepare_incremental(body, parts, **kwargs, checkpoint=checkpoint)
        self.assertEqual(projected, [self.seam + 1, self.seam + 2])
        self.assertEqual((warm, warm_index), ranges.prepare(body, parts, **kwargs))

        projected.clear()
        corrupt = checkpoint[:-1] + bytes([checkpoint[-1] ^ 1])
        with patch.object(ranges.PublicViews, "frames", counted):
            ranges.prepare_incremental(body, parts, **kwargs, checkpoint=corrupt)
        self.assertEqual(projected, list(range(1, self.seam + 3)))

        changed = [{**self.frames[0], "at": self.frames[0]["at"] + 1}, *self.frames[1:]]
        body, parts, kwargs = make(self.seam, "changed-prefix", changed)
        projected.clear()
        with patch.object(ranges.PublicViews, "frames", counted):
            ranges.prepare_incremental(body, parts, **kwargs, checkpoint=checkpoint)
        self.assertEqual(projected, list(range(1, self.seam + 1)))

    @unittest.skipUnless(shutil.which("node"), "Node runs the history decoder and Workshop query")
    def test_compact_duplicate_runs_cannot_trigger_unbounded_reviewer_work(self):
        finished = {"id": "same-run", "resident": "author", "finished_tasks": [{"task": "old", "sequence": 1}]}
        review = {"id": "review", "resident": "reviewer", "outcome": "success",
                  "assignment": {"lane": "review", "help_request": "source-review-same-run"}}
        moment = {"version": 1, "seq": 1, "tasks": [{"id": "old", "status": "open"}],
                  "runs": [finished] * 8000 + [review] * 8000}
        room = self.open("rooms", 0)
        with self.assertRaisesRegex(ValueError, "reviewer work"):
            rooms.workshop_tasks(room, 0, moment, 0)
        self.assertEqual(rooms.workshop_tasks(room, 0, {**moment, "tasks": []}, 0), [])
        plain = {"seq": 1, "runs": [{"id": "same-run", "resident": "author"}] * 8000 + [review] * 8000}
        self.assertEqual(rooms.workshop_tasks(room, 0, plain, 0), [])
        encoder = Encoder()
        root = encoder.value(moment)
        wire = {"version": 4, "parts": [], "root": root, "nodes": encoder.nodes}
        self.assertLess(len(json_bytes(wire)), 175_000)
        site = Path(__file__).resolve().parents[1] / "site"
        script = r"""
const [site,fixture]=process.argv.slice(1);
const assert=require("node:assert/strict"),fs=require("node:fs");
const {wire,slots,room}=JSON.parse(fs.readFileSync(fixture));
const moment=require(site+"/history-reader.js").decodeWire(wire,slots);
const api=require(site+"/history-companions.js");
assert.throws(()=>api.workshopTasks(room,0,moment,0),/reviewer work/);
assert.deepEqual(api.workshopTasks(room,0,{...moment,tasks:[]},0),[]);
const target=moment.runs[0];
delete target.finished_tasks;
assert.deepEqual(api.workshopTasks(room,0,moment,0)[0].reviewers,[]);
"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "runs.json"
            path.write_bytes(json_bytes({"wire": wire, "slots": decoded_work(wire), "room": room}))
            result = subprocess.run(["node", "-e", script, str(site), str(path)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node provides the browser streams and gzip API")
    def test_browser_loads_only_the_selected_pair_and_keeps_last_good_on_mixed_ranges(self):
        site = Path(__file__).resolve().parents[1] / "site"
        script = r'''
const assert=require("node:assert/strict"),fs=require("node:fs"),crypto=require("node:crypto");
const [site,folder]=process.argv.slice(1);
const {CompanionLoader}=require(site+"/history-companion-loader.js");
const api=require(site+"/history-companions.js"), path="history-companion-ranges.json";
const index=JSON.parse(fs.readFileSync(folder+"/"+path)), calls=[];
const body=(kind,part)=>"history/"+kind+"-"+part[0]+".json.gz";
let directory=index;
const fetchImpl=async name=>{
    calls.push(name);
    if(name===path)return new Response(JSON.stringify(directory));
    return new Response(fs.readFileSync(folder+"/"+name));
};
const make=()=>new CompanionLoader({fetchImpl,cryptoImpl:crypto.webcrypto,api});
(async()=>{
    const loader=make();
    const first=index.ranges[0],second=index.ranges[1],sequence=first[0]+1;
    const good=await loader.load(index,{rangePath:path,sequence});
    assert.deepEqual(calls.splice(0),[path,body("rooms",second[1]),body("summary",second[2])]);
    assert.equal(good.range.first,sequence);
    const ordinal=api.ordinalForSequence(good.values.rooms,sequence+1);
    const moment={seq:sequence+1,runs:[{notes:"x".repeat(api.LIMITS.result+1)}]};
    assert.equal(api.workshopTasks(good.values.rooms,ordinal,moment,0)[0].state,"done");
    await loader.load(index,{rangePath:path,sequence:sequence+1});
    assert.deepEqual(calls.splice(0),[]);
    await loader.load(index,{rangePath:path,sequence:first[0]});
    assert.deepEqual(calls.splice(0),[body("rooms",first[1]),body("summary",first[2])]);
    const lastGood=loader.current;
    await assert.rejects(loader.load(index,{rangePath:path,sequence,otherTransferBytes:5999999}),/budget/);
    assert.strictEqual(loader.current,lastGood);
    directory={...index,ranges:[first,[second[0],first[1],second[2]]]};
    const mixed=make();
    const preserved=await mixed.load(index,{rangePath:path,sequence:1});
    await assert.rejects(mixed.load(index,{rangePath:path,sequence}),/wrong sequences/);
    assert.strictEqual(mixed.current,preserved);
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
        with tempfile.TemporaryDirectory() as folder:
            for name, body in self.files.items():
                path = Path(folder) / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(body)
            result = subprocess.run(["node", "-e", script, str(site), folder], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node provides the browser streams and gzip API")
    def test_browser_retries_range_directory_after_falling_back_at_latest(self):
        site = Path(__file__).resolve().parents[1] / "site"
        files = dict(self.files)
        ranges.legacy_listings(files, self.index)
        script = r'''
const assert=require("node:assert/strict"),fs=require("node:fs"),crypto=require("node:crypto"),vm=require("node:vm");
const [site,folder]=process.argv.slice(1);
const {CompanionLoader}=require(site+"/history-companion-loader.js");
const api=require(site+"/history-companions.js"),path="history-companion-ranges.json";
const index=JSON.parse(fs.readFileSync(folder+"/"+path)),calls=[];
let directoryAvailable=false;
const fetchImpl=async name=>{
  calls.push(name);
  if(name===path&&!directoryAvailable)return new Response("",{status:404});
  return new Response(fs.readFileSync(folder+"/"+name));
};
const loader=new CompanionLoader({fetchImpl,cryptoImpl:crypto.webcrypto,api});
const context=vm.createContext({
  boundedCompanionLoader:loader,boundedPresentCompanions:null,boundedReader:null,
  boundedCatchup:null,boundedArchiveLoader:null
});
const renderer=fs.readFileSync(site+"/house.js","utf8");
vm.runInContext(renderer.slice(renderer.indexOf("function sameCompanionPublication("),
                               renderer.indexOf("// Publisher opt-in:")),context);
(async()=>{
  const latest=await context.prepareHistoryCompanions(index);
  assert.equal(latest.range,null);
  assert.equal(latest.values.rooms.sequences.at(-1),index.last_sequence);
  assert.ok(!latest.values.rooms.sequences.includes(1));
  context.boundedPresentCompanions=latest;
  assert.equal(calls[0],path);
  assert.ok(calls.includes("rooms.json")&&calls.includes("summary.json"));
  calls.length=0;

  directoryAvailable=true;
  const earlier=await context.prepareHistoryCompanions(index,1);
  assert.equal(earlier.range.first,1);
  assert.equal(api.ordinalForSequence(earlier.values.rooms,1),0);
  assert.deepEqual(calls,[path,"history/rooms-"+index.ranges[0][1][0]+".json.gz",
                              "history/summary-"+index.ranges[0][2][0]+".json.gz"]);
  calls.length=0;
  assert.equal(await context.prepareHistoryCompanions(index,2),earlier);
  assert.deepEqual(calls,[]);
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
        with tempfile.TemporaryDirectory() as folder:
            for name, body in files.items():
                path = Path(folder) / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(body)
            result = subprocess.run(["node", "-e", script, str(site), folder], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
