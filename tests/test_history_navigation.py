"""Run the sequence-control model as real JavaScript, with optional real reader."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from house.history_portions import Archive, json_bytes, read_portion
from house.public_history import encode

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {HistoryNavigation}=require(process.argv[1]),test=process.argv[2];
const id={house_id:'house',journal_head:'journal',source_head:'source',total_frames:10,first_sequence:1,last_sequence:10};
const result=(seq,identity=id)=>({identity:{...identity},projection:{version:1,house_id:identity.house_id,journal_head:identity.journal_head,source_head:identity.source_head,frames:[{seq}]}});
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};};
function setup(){
 const calls=[],errors=[],commits=[],waiting=new Map();let failing=null,delayed=false,readerIdentity=id;
 const reader={cancel(){},visit(seq){calls.push(seq);if(failing===seq)return Promise.reject(new Error('missing'));
  if(delayed){const d=deferred();waiting.set(seq,d);return d.promise;}return Promise.resolve(result(seq,readerIdentity));}};
 const nav=new HistoryNavigation({reader,present:{...result(10),room:'hearth',focus:'origin'},onSelect:next=>commits.push(next.sequence),onError:error=>errors.push(error.message)});
 return {nav,reader,calls,errors,commits,waiting,fail:seq=>failing=seq,delay:()=>delayed=true,identity:value=>readerIdentity=value};
}
(async()=>{
 if(test==='boundaries'){
  const {nav,calls}=setup();await nav.jump(1);await nav.previous();assert.equal(nav.snapshot().selection.sequence,1);
  await nav.next();assert.equal(nav.snapshot().selection.sequence,2);
  const before=calls.length;await nav.latest();assert.equal(calls.length,before);assert.equal(nav.snapshot().selection.current,true);
  for(const bad of [0,11,true,1.5])await assert.rejects(nav.jump(bad));assert.equal(nav.snapshot().selection.sequence,10);
 }else if(test==='competing'){
  const {nav,waiting,delay,commits}=setup();delay();const old=nav.jump(2),newer=nav.next();
  waiting.get(3).resolve(result(3));await newer;waiting.get(2).resolve(result(2));assert.equal(await old,null);
  assert.deepEqual(commits,[3]);assert.equal(nav.snapshot().selection.sequence,3);
  const pending=nav.jump(4);await nav.latest();waiting.get(4).resolve(result(4));assert.equal(await pending,null);
  assert.equal(nav.snapshot().selection.sequence,10);
 }else if(test==='failure'){
  const {nav,fail,errors}=setup();fail(4);await assert.rejects(nav.jump(4),/missing/);
  assert.equal(nav.snapshot().selection.sequence,10);assert.equal(nav.snapshot().pendingSequence,null);assert.deepEqual(errors,['missing']);
 }else if(test==='room-race'){
  const {nav,waiting,delay}=setup();delay();const first=nav.openRoom(2,'archive'),second=nav.openRoom(3,'study');
  waiting.get(3).resolve(result(3));await second;waiting.get(2).resolve(result(2));assert.equal(await first,null);
  assert.equal(nav.snapshot().returnDepth,1);await nav.returnRoom();assert.equal(nav.snapshot().selection.sequence,10);
  assert.equal(nav.snapshot().selection.room,'hearth');assert.equal(nav.snapshot().returnDepth,0);
 }else if(test==='room'){
  const {nav,fail,calls}=setup();await nav.jump(3);await nav.openRoom(7,'archive','destination');
  fail(3);await assert.rejects(nav.returnRoom());assert.equal(nav.snapshot().selection.sequence,7);assert.equal(nav.snapshot().returnDepth,1);
  fail(null);await nav.returnRoom();assert.equal(nav.snapshot().selection.sequence,3);assert.equal(nav.snapshot().selection.room,'hearth');
  assert.equal(nav.snapshot().selection.focus,'origin');assert.equal(nav.snapshot().returnDepth,0);assert.deepEqual(calls,[3,7,3,3]);
  for(let i=1;i<=6;i++)await nav.openRoom(i,'archive');assert.equal(nav.snapshot().returnDepth,4);
 }else if(test==='publication'){
  const {nav,identity}=setup();await nav.jump(3);await nav.openRoom(7,'archive');
  const next={...id,journal_head:'new',total_frames:11,last_sequence:11};identity(next);nav.setPresent({...result(11,next),room:'hearth'});
  assert.equal(nav.snapshot().selection.sequence,7);assert.equal(nav.snapshot().selection.identity.journal_head,'journal');
  await assert.rejects(nav.returnRoom(),/another publication/);assert.equal(nav.snapshot().returnDepth,1);
  await nav.latest();assert.equal(nav.snapshot().selection.sequence,11);assert.equal(nav.snapshot().returnDepth,0);
  assert.throws(()=>nav.setPresent(result(10)),/Older/);
 }else if(test==='bad-result'){
  const {nav,reader}=setup();reader.visit=async()=>result(8);await assert.rejects(nav.jump(3),/another publication or moment/);
  reader.visit=async()=>result(3,{...id,source_head:'wrong'});await assert.rejects(nav.jump(3),/another publication/);
  assert.equal(nav.snapshot().selection.sequence,10);nav.dispose();await assert.rejects(nav.jump(1),/disposed/);
 }else if(test==='callback-failure'){
  const {nav}=setup();nav.onSelect=()=>{throw new Error('renderer failed');};await assert.rejects(nav.jump(2),/renderer failed/);
  assert.equal(nav.snapshot().selection.sequence,10);assert.equal(nav.snapshot().pendingSequence,null);
 }else if(test==='actual'){
  const folder=process.argv[3],{HistoryReader}=require(process.argv[4]);const calls=[];
  const listingBody=fs.readFileSync(path.join(folder,'history-portions.json')),listing=JSON.parse(listingBody);
  const reader=new HistoryReader({cryptoImpl:require('node:crypto').webcrypto,fetchImpl:async url=>{calls.push(url);return new Response(fs.readFileSync(path.join(folder,url)));}});
  reader.install(listing,listing.identity,listingBody.length);
  const present=JSON.parse(fs.readFileSync(path.join(folder,'present.json')));
  const nav=new HistoryNavigation({reader,present:{identity:listing.identity,projection:present,room:'hearth',focus:'origin'}});
  await nav.jump(1);await nav.next();await nav.jump(256);await nav.next();assert.equal(nav.snapshot().selection.sequence,257);
  await nav.openRoom(513,'archive');await nav.next();await nav.returnRoom();assert.equal(nav.snapshot().selection.sequence,257);
  assert.equal(nav.snapshot().selection.room,'hearth');const before=calls.length;await nav.latest();assert.equal(calls.length,before);
  assert.equal(nav.snapshot().selection.sequence,520);assert.equal(reader.stats().cachedPortions,1);nav.dispose();reader.dispose();
 }else throw new Error('Unknown case');
 console.log('ok '+test);
})().catch(error=>{console.error(error);process.exitCode=1;});
'''


@unittest.skipUnless(shutil.which("node"), "Node is required for actual JavaScript checks")
class HistoryNavigationTests(unittest.TestCase):
    def run_case(self, case, *args):
        result = subprocess.run(["node", "--unhandled-rejections=strict", "-e", HARNESS,
                                 str(ROOT / "site/history-navigation.js"), case, *map(str, args)],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_control_state_boundaries_competing_requests_and_failures(self):
        for case in ("boundaries", "competing", "failure", "room-race", "room", "publication", "bad-result", "callback-failure"):
            with self.subTest(case=case):
                self.run_case(case)

    def test_with_completed_bounded_browser_reader(self):
        reader = Path(os.environ.get("EMBERHALL_HISTORY_READER", ROOT / "site/history-reader.js"))
        if not reader.is_file():
            self.skipTest("Set EMBERHALL_HISTORY_READER until the separate reader is integrated")
        source = {"version": 1, "house_id": "house", "journal_head": "journal", "source_head": "source",
                  "frames": [{"seq": i + 1, "rooms": [{"id": "hearth"}, {"id": "archive"}]} for i in range(520)]}
        archive = Archive(encode(source, chunked=True))
        files = {}
        listing = archive.export(files.__setitem__)
        files["history-portions.json"] = json_bytes(listing)
        projection = read_portion(listing, 520, listing["identity"], files.__getitem__)
        projection["frames"] = [projection["frames"][-1]]
        files["present.json"] = json_bytes(projection)
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            for name, body in files.items():
                path = folder / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(body)
            self.run_case("actual", folder, reader)


if __name__ == "__main__":
    unittest.main()
