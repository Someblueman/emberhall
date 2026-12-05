import gzip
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
        self.assertEqual([compact["run_totals"][key] for key in ("runs", "reviews", "finishes")], [33, 33, 33])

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
        totals = decode(changed)["frames"][-1]["run_totals"]
        self.assertEqual([totals[key] for key in ("runs", "reviews", "finishes")], [33, 17, 1])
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

    def test_mailbox_revision_is_byte_identical_after_resuming(self):
        def history(count):
            frames, details = [], []
            for seq in range(1, count+1):
                if seq <= 33:
                    run = {"id": str(seq), "status": "launched", "sequence": seq, "agent": "codex"}
                    if seq <= 3:
                        run["waiting"] = {"measured_requests": 1, "mailbox_seconds": (.1, .1, .2)[seq-1]}
                    details.append(run)
                if seq == 34:
                    details[0] = {**details[0], "waiting": {"measured_requests": 1, "mailbox_seconds": .6}}
                if seq == 35:
                    details[-1] = {**details[-1], "status": "ended", "outcome": "failed"}
                frames.append({"seq": seq, "runs": list(details)})
            return encode({**IDENTITY, "version": 1, "frames": frames}, chunked=True)

        with tempfile.TemporaryDirectory() as temp:
            private = Path(temp)
            runs.prepare(history(34), private / "warm", "test")
            warm = runs.prepare(history(35), private / "warm", "test")
            cold = runs.prepare(history(35), private / "cold", "test")
        self.assertEqual(warm, cold)
        self.assertEqual(decode(warm[0])["frames"][-1]["run_totals"]["families"]["codex"]["mailbox"], .9)

    def test_same_head_portion_listing_and_generation_are_retained_or_expire_together(self):
        with tempfile.TemporaryDirectory() as temp:
            private = Path(temp)
            _, previous = runs.prepare(fixture(33), private, "test")
            _, current = runs.prepare(fixture(34), private, "test")
        alias = runs.directory_path(IDENTITY)
        old_directory, old = runs.bind_directory(previous, alias)
        new_directory, new = runs.bind_directory(current, alias)
        self.assertNotEqual(old, new)
        self.assertNotIn(alias, current)
        retained = "history-portion-listings/previous.json"
        unbound = "history-portion-listings/unbound.json"
        part = "history/previous.json.gz"
        old_listing = {"identity": IDENTITY, "version": 3, "run_generation": old, "portions": [{"path": part}]}
        previous[alias] = b"heads-only predecessor"
        initial = {**current, RETAINED_INDEX: json.dumps([retained, unbound]).encode(),
                   "history-portions.json": json.dumps({**old_listing, "run_generation": new, "portions": []}).encode(),
                   unbound: json.dumps({"identity": IDENTITY, "version": 2}).encode(),
                   retained: json.dumps(old_listing).encode(), part: b"old portion"}

        files = dict(initial)
        runs.retain(files, lambda name, limit: previous.get(name))
        self.assertIn(retained, files)
        self.assertNotIn(unbound, files)
        self.assertNotIn(alias, files)
        self.assertIn(part, files)
        self.assertEqual(files[old_directory], previous[old_directory])
        self.assertEqual(files[new_directory], current[new_directory])

        files = dict(initial)
        with patch.object(runs, "RETAINED_BYTES", 1):
            runs.retain(files, lambda name, limit: previous.get(name))
        self.assertEqual(json.loads(files[RETAINED_INDEX]), [])
        self.assertNotIn(retained, files)
        self.assertNotIn(part, files)
        self.assertNotIn(old_directory, files)

    def test_a_cross_page_review_carries_its_target_and_historical_task_receipts(self):
        def linked(count):
            full = decode(fixture(count))
            for frame in full["frames"]:
                frame["runs"] = [dict(run) for run in frame["runs"]]
                frame["event"] = {"op": "life"}
                frame["at"] = frame["seq"] + 4_000
                for i, run in enumerate(frame["runs"]):
                    run["resident"] = "person" if i == 0 else "reviewer"
                    run["agent"] = "muse" if i == 0 else "codex"
                    if i and i != 32:
                        run.update(end=1, status="ended")
                    if i == 32:
                        run.update(outcome="success", assignment={"lane": "review", "help_request": "source-review-run-1"})
                if frame["seq"] == 34:
                    frame["runs"][0]["end"] = frame["at"]
                    frame["event"] = {"op": "finish", "title": "task"}
            return encode(full, chunked=True)

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            prior, _ = runs.prepare(linked(33), root / "warm", "test")
            old = decode(prior)["frames"][-1]
            self.assertEqual([run["resident"] for run in old["run_presence"]], ["person", "reviewer"])
            self.assertEqual(old["run_totals"]["residents"]["person"], [1, 0])
            self.assertEqual(old["run_review_targets"]["run-1"]["resident"], "person")
            self.assertNotIn("finished_tasks", old["run_review_targets"]["run-1"])
            with patch.object(runs, "_page", wraps=runs._page) as seal:
                warm, files = runs.prepare(linked(34), root / "warm", "test")
                self.assertEqual([call.args[2] for call in seal.call_args_list], [0, 32])
            self.assertEqual((warm, files), runs.prepare(linked(34), root / "cold", "test"))
        frame = decode(warm)["frames"][-1]
        self.assertEqual(frame["run_task_reviewers"], {"task": ["reviewer"]})
        from house.history_room_index import _reviewers
        self.assertEqual(_reviewers({**frame, "residents": [{"id": "reviewer", "name": "Tern"}]}, {"task"}),
                         {"task": ["Tern"]})
        listing = json.loads(files[runs.directory_path(IDENTITY)])
        page = decode(json.loads(gzip.decompress(files[runs.page_path(listing["pages"][1][1])])))
        self.assertEqual(page["targets"]["run-1"], [
            [1, {"resident": "person", "agent": "muse"}],
            [34, {"resident": "person", "agent": "muse", "finished_tasks": [{"task": "task", "sequence": 34}]}],
        ])

    def test_compressed_current_snapshot_retains_its_run_pages_after_portion_expiration(self):
        from house.publish import CURRENT_RETENTION_INDEX
        old = {**IDENTITY, "journal_head": "c" * 40}
        path = "current/" + "a" * 16 + ".json.gz"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            _, previous = runs.prepare(fixture(34, journal=old["journal_head"]), root, "test")
            _, files = runs.prepare(fixture(35), root, "test")
        files[RETAINED_INDEX] = b"[]"
        files["history-portions.json"] = json.dumps({"identity": IDENTITY}).encode()
        previous[runs.CURRENT_RUNS] = json.dumps({path: old}).encode()
        current = {CURRENT_RETENTION_INDEX: json.dumps([path]).encode(), path: b"cached snapshot", "current.json": b"{}"}
        runs.retain(files, lambda name, limit: previous.get(name), current=current)
        self.assertIn(path, current)
        self.assertIn(runs.directory_path(old), files)
        for row in json.loads(previous[runs.directory_path(old)])["pages"]:
            self.assertIn(runs.page_path(row[1]), files)

    @unittest.skipUnless(shutil.which("node"), "Node runs the browser history reader")
    def test_browser_reads_the_selected_page_and_run_revision(self):
        script = r'''
const [site,root,oldGeneration,newGeneration]=process.argv.slice(1);
const assert=require("node:assert/strict"),fs=require("node:fs"),crypto=require("node:crypto");
const {RunHistory}=require(site+"/history-reader.js");
const identity={house_id:"house",journal_head:"a".repeat(40),source_head:"b".repeat(40)};
const calls=[];
let damage=false,missing=false,replacement=false,large=false;
const reader=new RunHistory({cryptoImpl:crypto.webcrypto,fetchImpl:async (name,options)=>{
  calls.push(name);
  if(name.endsWith(".json"))assert.equal(options.cache,"no-cache");
  if(missing&&name.endsWith(".gz"))return new Response("",{status:404});
  const path=!replacement&&name.endsWith(".json")?"old-"+name.replaceAll("/","-"):name;
  const data=fs.readFileSync(root+"/"+path);
  if(damage&&name.endsWith(".gz"))data[data.length-1]^=1;
  if(large&&name.endsWith(".json")){
    const directory=JSON.parse(data);
    directory.pages[1][2]=80000;
    return new Response(JSON.stringify(directory));
  }
  return new Response(data);
}});
(async()=>{
  const old=await reader.load(identity,32,0);
  assert.equal(old.runs.length,32);
  assert.equal(old.runs[0].status,"launched");
  assert.equal(calls.length,2);
  replacement=true;
  assert.equal((await reader.load(identity,32,1)).runs.length,0);
  assert.equal((await reader.load(identity,34,0)).runs[0].status,"ended");
  assert.equal((await reader.load(identity,34,1)).runs[0].id,"run-33");
  assert.equal(calls.filter(path=>path.endsWith(".json")).length,4);
  missing=true;
  await assert.rejects(reader.load(identity,34,1),/404/);
  missing=false;
  await reader.load(identity,34,1);
  assert.equal(calls.filter(path=>path.endsWith(".json")).length,6);
  damage=true;
  await assert.rejects(reader.load(identity,34,1),/seal/);
  await assert.rejects(reader.load(identity,34,1,{overhead:5999999}),/budget/);
  large=true;
  const start=calls.length;
  await assert.rejects(reader.load(identity,34,1,{overhead:5940000}),/complete visit budget/);
  assert.equal(calls.length,start+1);
  large=false;damage=false;
  assert.equal((await reader.load(identity,34,0,{generation:oldGeneration})).runs[0].status,"launched");
  assert.equal((await reader.load(identity,34,0,{generation:newGeneration})).runs[0].status,"ended");
  const sealedCalls=[];
  const wrong=new RunHistory({cryptoImpl:crypto.webcrypto,fetchImpl:async name=>{
    sealedCalls.push(name);
    return new Response(fs.readFileSync(root+"/"+name.replace(oldGeneration,newGeneration)));
  }});
  await assert.rejects(wrong.load(identity,34,0,{generation:oldGeneration}),/another revision/);
  assert.equal(sealedCalls.length,1);
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
        site = Path(__file__).resolve().parents[1] / "site"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _, old_files = runs.prepare(fixture(33), root, "test")
            _, files = runs.prepare(fixture(34), root, "test")
            directory = runs.directory_path(IDENTITY)
            (root / ("old-" + directory.replace("/", "-"))).write_bytes(old_files[directory])
            old_alias, new_alias = old_files[directory], files[directory]
            _, old_generation = runs.bind_directory(old_files, directory)
            _, new_generation = runs.bind_directory(files, directory)
            old_files[directory], files[directory] = old_alias, new_alias
            for name, body in {**old_files, **files}.items():
                target = root / name
                target.parent.mkdir(exist_ok=True)
                target.write_bytes(body)
            result = subprocess.run(["node", "-e", script, str(site), temp, old_generation, new_generation],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node runs the actual run controls")
    def test_renderer_charges_current_snapshot_and_ignores_a_late_run_page(self):
        script = r'''
const {readFileSync}=require("node:fs"),assert=require("node:assert/strict"),vm=require("node:vm");
const source=readFileSync(process.argv[1],"utf8");
const startup="refresh();\nsetInterval(watch,10000);";
const ctx=vm.createContext({assert,Response,TextDecoder,TextEncoder,AbortSignal,AbortController,Blob,DecompressionStream,
   currentFixture:{version:1,frames:[{}]}, gzip:require("node:zlib").gzipSync});
vm.runInContext(source.slice(0,source.lastIndexOf(startup)),ctx);
(async()=>{await vm.runInContext(`(async()=>{
  const nodes=[];
  const node=(text="")=>({textContent:text,children:[],handlers:{},setAttribute(){},
       addEventListener(name,fn){this.handlers[name]=fn;},replaceChildren(){this.children=[];}});
  html=(tag,cls,text,parent)=>{const el=node(text);nodes.push(el);parent?.children.push(el);return el;};
  workshopButton=(host,label,fn)=>{const button=html("button","",label,host);button.click=fn;return button;};
  workshopFocus=()=>{};
  roomPanel=()=>{};
  const plain=JSON.stringify(currentFixture),plainResult=await readBoundedCurrentSnapshot(new Response(plain));
  assert.equal(plainResult.currentTransferBytes,new TextEncoder().encode(plain).length);
  const sample={version:2,journal_head:"a".repeat(40),source_head:"b".repeat(40),history:{total_frames:64,run_generation:"stamp"}};
  const gz=gzip(JSON.stringify(sample)),manifest=JSON.stringify({
    version:1,gzip:"current/0123456789abcdef.json.gz",journal_head:sample.journal_head,
    source_head:sample.source_head,history:sample.history});
  fetch=async()=>new Response(gz);
  const snap=await readBoundedCurrentSnapshot(new Response(manifest));
  assert.equal(snap.currentTransferBytes,manifest.length+gz.length);
  globalThis.EmberhallHistoryReader={runReceiptVersion:2};
  let downloads=0;
  fetch=async name=>{
    if(!name.startsWith("head.json"))downloads++;
    return new Response(JSON.stringify({journal_head:"new",history_portions_version:3}));
  };
  await assert.rejects(readBoundedCurrentSnapshot(new Response(JSON.stringify({
    ...JSON.parse(manifest),payload_version:3}))),/Reload this page/);
  const status=node();
  const recovery={hidden:true};
  const retry={hidden:false};
  const reload={hidden:true,focus(){document.activeElement=this;}};
  const recoveryNodes={"record-load":recovery,"record-reload":reload,"record-retry":retry,error:status};
  globalThis.document={activeElement:retry,getElementById:id=>recoveryNodes[id]??null};
  data={journal_head:"old"};
  await watch();await watch();
  assert.match(status.textContent,/Reload this page/);
  assert.equal(recovery.hidden,false);
  assert.equal(reload.hidden,false);
  assert.equal(retry.hidden,true);
  assert.equal(document.activeElement,reload);
  assert.equal(downloads,0);
  clearRecordReload();
  assert.equal(reload.hidden,true);
  assert.equal(retry.hidden,false);
  data={house_id:"h",journal_head:sample.journal_head,source_head:sample.source_head,currentTransferBytes:5700000,
        history:{total_frames:64,last_sequence:64,run_generation:"stamp"}};
  frame={seq:64,runs:[{resident:"other"}],run_totals:{runs:64,residents:{bryn:[20,10]}}};
  current=true;selected="counting";
  boundedSelectedCompanions={transferBytes:240000};
  globalThis.EmberhallHistoryReader={RUN_PAGE:32};
  let resolve,received,signal;
  runHistoryLoader={load:async (identity,sequence,target,options)=>{
    ({overhead:received,signal}=options);return await new Promise(r=>resolve=r);
  }};
  renderRunPages(node(),"counting",{first:32,page:1,runs:[]});
  const pending=nodes.find(n=>n.id==="run-history-older").click();
  assert.equal(received,5940000);
  assert(received+80000>6000000);
  nodes.find(n=>n.id==="run-history-recent").click();
  assert(signal.aborted);
  resolve({first:0,page:0,runs:[]});await pending;
  assert.equal(runHistorySelection,null);

  current=false;nodes.length=0;
  data.historyTransferBytes=3400000;
  boundedReader={identity:null,listing:null};
  boundedSelectedCompanions={transferBytes:2500000};
  renderRunPages(node(),"counting",{first:32,page:1,runs:[]});
  const historical=nodes.find(n=>n.id==="run-history-older").click();
  assert.equal(received,5900000);
  nodes.find(n=>n.id==="run-history-recent").click();
  resolve({first:0,page:0,runs:[]});await historical;

  nodes.length=0;selected="bedroom";
  renderBedsRuns(node(),{id:"bryn",name:"Bryn"},"bryn");
  assert.match(nodes.find(n=>n.id==="beds-runs-status-bryn").textContent,/20 recorded runs/);
  const earlier=nodes.find(n=>n.id==="run-history-older-bryn");
  assert(earlier);
  assert(nodes.some(n=>n.textContent.includes("recent records")));
  assert(!nodes.some(n=>n.textContent.includes("No supervised run receipts")));
})()`,ctx);})().catch(error=>{console.error(error);process.exitCode=1;});
'''
        source = Path(__file__).resolve().parents[1] / "site/house.js"
        result = subprocess.run(["node", "-e", script, str(source)], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
