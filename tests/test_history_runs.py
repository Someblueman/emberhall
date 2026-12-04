import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from house import history_runs as runs
from house.history_portion_publish import RETAINED_INDEX
from house.history_portions import Archive
from house.public_history import decode, encode

IDENTITY = {"house_id": "house", "journal_head": "a" * 40, "source_head": "b" * 40}


def fixture(count, *, journal=None):
    details = []
    frames = []
    for seq in range(1, count + 1):
        if seq <= 33:
            details.append({"id": f"run-{seq}", "sequence": seq, "status": "launched",
                            "assignment": {"lane": "review" if seq % 2 else "work"}})
        if seq == 34:
            details[0] = {**details[0], "status": "ended", "finished_tasks": [{"task": "task", "sequence": 34}]}
        frames.append({"seq": seq, "runs": list(details)})
    identity = {**IDENTITY, "journal_head": journal or IDENTITY["journal_head"]}
    return encode({**identity, "frames": frames, "version": 1}, chunked=True)


class RunHistoryTests(unittest.TestCase):
    def test_snapshot_preview_keeps_totals_and_bounds_text(self):
        frame = {"seq": 34, "runs": [{"id": str(i), "assignment": {"lane": "review"},
                                     "notes": "x" * 70_000, "finished_tasks": [{"sequence": 33}]} for i in range(33)]}
        compact = runs.preview(frame)
        self.assertEqual(compact["runs"], frame["runs"][-2:])
        self.assertEqual(compact["run_totals"], {"runs": 33, "reviews": 33, "finishes": 33})

    def test_appending_across_a_page_boundary_matches_cold_and_reuses_closed_page(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _, first = runs.prepare(fixture(32), root / "warm", "test")
            old_page = next(name for name in first if name.endswith(".gz"))
            with patch.object(runs, "_page", wraps=runs._page) as seal:
                appended, second = runs.prepare(fixture(33, journal="c" * 40), root / "warm", "test")
                self.assertEqual([call.args[2] for call in seal.call_args_list], [32])
            direct, cold = runs.prepare(fixture(33, journal="c" * 40), root / "cold", "test")
            self.assertEqual((appended, second), (direct, cold))
            self.assertEqual(second[old_page], first[old_page])
            changed, output = runs.prepare(fixture(34, journal="d" * 40), root / "warm", "test")
            rebuild, rebuild_files = runs.prepare(fixture(34, journal="d" * 40), root / "rebuild", "test")
            self.assertEqual((changed, output), (rebuild, rebuild_files))
        self.assertEqual(decode(changed)["frames"][-1]["run_totals"], {"runs": 33, "reviews": 17, "finishes": 1})
        self.assertEqual(decode(changed)["frames"][-1]["runs"][0]["id"], "run-2")
        self.assertLess(Archive(changed).portion(33, 34)[0]["bytes"], 3000)

    def test_same_head_rebuild_keeps_old_seals_without_replacing_the_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            private = Path(temp)
            _, previous = runs.prepare(fixture(33), private, "test")
            _, current = runs.prepare(fixture(34), private, "test")
        path = runs.directory_path(IDENTITY)
        current_directory = current[path]
        portion = "history-portion-listings/retained.json"
        current[RETAINED_INDEX] = json.dumps([portion]).encode()
        current[portion] = json.dumps({"identity": IDENTITY}).encode()
        old_only = set(previous) - set(current)
        self.assertTrue(old_only)
        runs.retain(current, lambda name, limit: previous.get(name))
        self.assertEqual(current[path], current_directory)
        self.assertTrue(old_only <= set(current))

    @unittest.skipUnless(shutil.which("node"), "Node runs the browser history reader")
    def test_browser_reads_the_selected_page_and_run_revision(self):
        script = r'''
const [site,root]=process.argv.slice(1);
const assert=require("node:assert/strict"),fs=require("node:fs"),crypto=require("node:crypto");
const {RunHistory}=require(site+"/history-reader.js");
const identity={house_id:"house",journal_head:"a".repeat(40),source_head:"b".repeat(40)};
const calls=[];
let damage=false,missing=false;
const reader=new RunHistory({cryptoImpl:crypto.webcrypto,fetchImpl:async (name,options)=>{
  calls.push(name);
  if(name.endsWith(".json"))assert.equal(options.cache,"no-cache");
  if(missing&&name.endsWith(".gz"))return new Response("",{status:404});
  const data=fs.readFileSync(root+"/"+name);
  if(damage&&name.endsWith(".gz"))data[data.length-1]^=1;
  return new Response(data);
}});
(async()=>{
  const old=await reader.load(identity,32,0);
  assert.equal(old.runs.length,32);
  assert.equal(old.runs[0].status,"launched");
  assert.equal(calls.length,2);
  assert.equal((await reader.load(identity,32,1)).runs.length,0);
  assert.equal((await reader.load(identity,34,0)).runs[0].status,"ended");
  assert.equal((await reader.load(identity,34,1)).runs[0].id,"run-33");
  assert.equal(calls.filter(path=>path.endsWith(".json")).length,1);
  missing=true;
  await assert.rejects(reader.load(identity,34,1),/404/);
  missing=false;
  await reader.load(identity,34,1);
  assert.equal(calls.filter(path=>path.endsWith(".json")).length,2);
  damage=true;
  await assert.rejects(reader.load(identity,34,1),/seal/);
  await assert.rejects(reader.load(identity,34,1,{overhead:5999999}),/budget/);
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
        site = Path(__file__).resolve().parents[1] / "site"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _, files = runs.prepare(fixture(34), root, "test")
            for name, body in files.items():
                target = root / name
                target.parent.mkdir(exist_ok=True)
                target.write_bytes(body)
            result = subprocess.run(["node", "-e", script, str(site), temp], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
