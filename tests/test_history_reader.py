"""Exercise the real standalone JS reader with browser stream/crypto APIs in Node.

These are runtime tests, not browser viewport or settled browser-heap evidence.
"""
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from house.public_history import encode

ROOT = Path(__file__).resolve().parents[1]


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def fixture():
    shared = {"rooms": [{"id": "archive", "history": [{"sequence": 1, "text": "earlier words"}]}],
              "literal": {"ref": 7}, "values": [False, None, 1.5, "é", ""]}
    return {"version": 1, "house_id": "house", "journal_head": "journal", "source_head": "source",
            "observed_at": 1000, "scars": {"a": {"title": "Not erased"}},
            "frames": [{"seq": i+1, "at": i, **shared, "task": {"title": f"wording at {i+1}"}}
                       for i in range(520)]}


def export_fixture(full):
    candidate = os.environ.get("EMBERHALL_PORTION_CODEC")
    if candidate:
        spec = importlib.util.spec_from_file_location("house._reader_test_portions", candidate)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        files = {}
        listing = module.Archive(encode(full, chunked=True)).export(files.__setitem__)
        return listing, files
    # A minimal independent fixture writer, with no concatenation nodes.
    files = {}
    def companion(value, **bounds):
        wire = encode(value)
        wire.update(version=4, parts=[])
        raw = packed(wire)
        body = gzip.compress(raw, mtime=0)
        digest = hashlib.sha256(body).hexdigest()
        path = f"history-portions/{digest}.json.gz"
        files[path] = body
        return {**bounds, "path": path, "sha256": digest, "bytes": len(body),
                "decoded_bytes": len(raw), "slots": sum(len(node) for node in wire["nodes"])}
    metadata = companion({key: value for key, value in full.items() if key != "frames"})
    portions = [companion({"version": 1, "frames": full["frames"][start:start+256]},
                          first=start+1, last=min(start+256, len(full["frames"])))
                for start in range(0, len(full["frames"]), 256)]
    identity = {key: full[key] for key in ("house_id", "journal_head", "source_head")}
    identity.update(total_frames=len(full["frames"]), first_sequence=1, last_sequence=len(full["frames"]))
    return {"version": 1, "identity": identity, "metadata": metadata, "portions": portions}, files


HARNESS = r'''
const fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path');
const {HistoryReader,validateListing,decodeWire,LIMITS}=require(process.argv[1]);
const folder=process.argv[2],original=JSON.parse(fs.readFileSync(path.join(folder,'full.json'),'utf8'));
const listing=JSON.parse(fs.readFileSync(path.join(folder,'history-portions.json'),'utf8'));
const copy=value=>JSON.parse(JSON.stringify(value)),identity=listing.identity;
const calls=[];let intercept=null;
const fetchImpl=async(url,options)=>{
 calls.push({url,signal:options.signal});
 if(intercept){const response=await intercept(url,options);if(response)return response;}
 const name=path.join(folder,url);
 if(!fs.existsSync(name))return new Response('',{status:404});
 return new Response(fs.readFileSync(name));
};
const reader=new HistoryReader({fetchImpl,cryptoImpl:require('node:crypto').webcrypto});
reader.install(listing,identity);
async function rejects(fn,pattern){await assert.rejects(fn,pattern);}
(async()=>{ CHECKS })().then(()=>process.stdout.write('ok')).catch(error=>{console.error(error);process.exitCode=1;});
'''


@unittest.skipUnless(shutil.which("node"), "Node runs the actual JS stream reader")
class HistoryReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="history-reader-")
        cls.folder = Path(cls.temporary.name)
        full = fixture()
        listing, files = export_fixture(full)
        (cls.folder/"full.json").write_bytes(packed(full))
        (cls.folder/"history-portions.json").write_bytes(packed(listing))
        for name, body in files.items():
            target = cls.folder/name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(body)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def run_js(self, checks):
        run = subprocess.run(["node", "-e", HARNESS.replace("CHECKS", checks),
                              str(ROOT/"site/history-reader.js"), str(self.folder)],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout, "ok")

    def test_every_frame_and_metadata_match_across_portions(self):
        self.run_js(r'''
for(let seq=1;seq<=520;seq++){
 const result=await reader.visit(seq);
 assert.deepEqual(result.projection,{...original,frames:[original.frames[seq-1]]});
 const part=reader.listing.portions.find(part=>part.first<=seq&&seq<=part.last);
 assert.equal(result.transferBytes,reader.listingBytes+reader.listing.metadata.bytes+part.bytes);
 assert.equal(reader.stats().cachedPortions,1);
}
assert.equal(calls.length,4); // metadata plus three portions, not 520 loads
assert.deepEqual(reader.current.projection.frames[0].literal,{ref:7});
assert.equal(reader.current.projection.frames.length,1);
''')

    def test_twenty_distant_visits_evict_and_return_exactly(self):
        self.run_js(r'''
for(let i=0;i<20;i++){
 const sequence=[1,520,257,256,513][i%5];
 const result=await reader.visit(sequence);
 assert.equal(result.projection.frames[0].seq,sequence);
 assert.equal(reader.stats().cachedPortions,1);
 assert.equal(reader.stats().cachedMetadata,1);
}
await reader.visit(1);assert.equal(reader.current.projection.frames[0].task.title,'wording at 1');
reader.dispose();assert.equal(reader.stats().cachedPortions,0);assert.equal(reader.current,null);
''')

    def test_failed_visit_preserves_last_good_and_does_not_cache_corruption(self):
        self.run_js(r'''
await reader.visit(1);const good=reader.current,target=listing.portions[1].path;
for(const response of [()=>new Response('',{status:404}),()=>new Response('broken')]){
 intercept=url=>url===target?response():null;
 await rejects(()=>reader.visit(257),/History/);
 assert.equal(reader.current,good);assert.equal(reader.stats().cachedPortions,0);
}
intercept=null;await reader.visit(257);assert.equal(reader.current.projection.frames[0].seq,257);
''')

    def test_competing_visit_aborts_stalled_stream_and_only_latest_commits(self):
        self.run_js(r'''
await reader.visit(1);const good=reader.current,target=listing.portions[1].path;
let started,signal,cancelled=false;
const pending=new Promise(resolve=>started=resolve);
intercept=(url,options)=>{
 if(url!==target)return null;
 signal=options.signal;started();
 return new Response(new ReadableStream({cancel(){cancelled=true;}}));
};
const slow=reader.visit(257);const rejected=rejects(()=>slow,/superseded|aborted/i);
await pending;
const latest=await reader.visit(520);await rejected;
assert(signal.aborted);assert(cancelled);
assert.equal(latest,reader.current);assert.equal(latest.projection.frames[0].seq,520);
assert.notEqual(reader.current,good);
''')

    def test_streaming_limit_cancels_before_accepting_oversized_response(self):
        self.run_js(r'''
await reader.visit(1);const good=reader.current,target=listing.portions[1];let stopped=false;
intercept=url=>url===target.path?new Response(new ReadableStream({
 start(control){control.enqueue(new Uint8Array(target.bytes+1));},cancel(){stopped=true;}
})):null;
await rejects(()=>reader.visit(257),/byte budget/);
assert(stopped);assert.equal(reader.current,good);
''')

    def test_valid_hash_wrong_moment_is_rejected_without_substitution(self):
        self.run_js(r'''
await reader.visit(1);const good=reader.current;
const changed=copy(listing),entry=changed.portions[1],zlib=require('node:zlib'),crypto=require('node:crypto');
const wire=JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(folder,entry.path))));
const frame=wire.nodes.find(node=>node&&node.seq===257);assert(frame);frame.seq=999;
const raw=Buffer.from(JSON.stringify(wire)),compressed=zlib.gzipSync(raw);
entry.sha256=crypto.createHash('sha256').update(compressed).digest('hex');
entry.path=`history-portions/${entry.sha256}.json.gz`;entry.bytes=compressed.length;entry.decoded_bytes=raw.length;
reader.install(changed,identity);intercept=url=>url===entry.path?new Response(compressed):null;
await rejects(()=>reader.visit(257),/Wrong historical moments/);
assert.equal(reader.current,good);assert.equal(reader.stats().cachedPortions,0);
''')

    def test_same_length_hash_corruption_is_rejected(self):
        self.run_js(r'''
await reader.visit(1);const good=reader.current,target=listing.portions[1];
const bad=fs.readFileSync(path.join(folder,target.path));bad[10]^=1;
intercept=url=>url===target.path?new Response(bad):null;
await rejects(()=>reader.visit(257),/hash differs/);assert.equal(reader.current,good);
''')

    def test_timeout_cancels_stream_and_preserves_last_good(self):
        self.run_js(r'''
const short=new HistoryReader({fetchImpl,cryptoImpl:require('node:crypto').webcrypto,timeout:1000});
short.install(listing,identity);await short.visit(1);const good=short.current;short.timeout=10;
let stopped=false;intercept=url=>url===listing.portions[1].path?new Response(new ReadableStream({cancel(){stopped=true;}})):null;
await rejects(()=>short.visit(257),/timed out/);assert(stopped);assert.equal(short.current,good);
''')

    def test_superseded_listing_cannot_overwrite_newer_install(self):
        self.run_js(r'''
let started,once=true,stopped=false;const pending=new Promise(resolve=>started=resolve);
intercept=url=>{if(url!=='history-portions.json'||!once)return null;once=false;started();
 return new Response(new ReadableStream({cancel(){stopped=true;}}));};
const slow=reader.fetchListing(identity),rejected=rejects(()=>slow,/superseded|aborted/i);
await pending;await reader.fetchListing(identity);await rejected;assert(stopped);
await reader.visit(520);assert.equal(reader.current.projection.frames[0].seq,520);
''')

    def test_listing_identity_intervals_and_mutation_are_fenced(self):
        self.run_js(r'''
await reader.visit(1);const good=reader.current;
for(const change of [x=>x.identity.source_head='new',x=>x.portions[1].first++,
 x=>x.portions[0].path='../private',x=>x.portions[0].slots=LIMITS.slots,
 x=>x.portions[0].bytes=LIMITS.compressed+1]){
 const bad=copy(listing);change(bad);assert.throws(()=>reader.install(bad,identity));
 assert.equal(reader.current,good);
}
const mutable=copy(listing);reader.install(mutable,identity);mutable.portions[0].path='../private';
await reader.visit(1);assert(!calls.some(c=>c.url==='../private'));
await rejects(()=>reader.visit(0),/outside/);await rejects(()=>reader.visit(521),/outside/);
await rejects(()=>reader.visit(1.5),/outside/);
''')

    def test_older_publication_is_not_installed_even_with_matching_old_identity(self):
        self.run_js(r'''
await reader.visit(520);const good=reader.current;
const older=copy(listing);older.portions=older.portions.slice(0,1);
older.identity.total_frames=256;older.identity.last_sequence=256;
assert.throws(()=>reader.install(older,older.identity),/older history publication/);
assert.equal(reader.current,good);assert.equal(reader.identity.total_frames,520);
''')

    def test_changed_publication_never_reuses_old_metadata(self):
        self.run_js(r'''
await reader.visit(1);const good=reader.current,newListing=copy(listing);
newListing.identity.source_head='new-source';reader.install(newListing,newListing.identity);
await rejects(()=>reader.visit(1),/Mixed history publication/);
assert.equal(reader.current,good);assert.equal(reader.current.identity.source_head,'source');
assert.equal(reader.stats().cachedMetadata,0);
''')

    def test_allocation_bomb_rejected_before_expanding_concat(self):
        self.run_js(r'''
const nodes=[['x']];for(let i=0;i<30;i++)nodes.push([[i,i]]);
nodes.push({version:1,frames:{ref:30}});
assert.throws(()=>decodeWire({version:4,parts:[],nodes,root:{ref:31}},1),/allocation/);
assert.throws(()=>decodeWire({version:4,parts:[],nodes:[{x:{ref:0}}],root:{ref:0}},1),/reference/);
''')

    def test_listing_fetch_and_failure_retain_visible_selection(self):
        self.run_js(r'''
await reader.fetchListing(identity);await reader.visit(1);const good=reader.current;
intercept=url=>url==='history-portions.json'?new Response('{broken'):null;
await rejects(()=>reader.fetchListing(identity),/JSON|property|position/i);
assert.equal(reader.current,good);
intercept=null;await reader.visit(2);assert.equal(reader.current.projection.frames[0].seq,2);
''')


MEASUREMENT_HARNESS = r'''
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {HistoryReader}=require(process.argv[1]),folder=process.argv[2];
const listingBytes=fs.readFileSync(path.join(folder,'history-portions.json'));
const listing=JSON.parse(listingBytes);
const requests=[];
const reader=new HistoryReader({cryptoImpl:crypto.webcrypto,fetchImpl:async url=>{
 const raw=fs.readFileSync(path.join(folder,url));requests.push({bytes:raw.length,url});return new Response(raw);
}});
reader.install(listing,listing.identity,listingBytes.length);
(async()=>{
 const results=[],started=performance.now();let maxHeap=0;
 const n=listing.identity.total_frames;
 const sequenceList=[1,Math.ceil(n/2),n,Math.min(256,n),Math.min(257,n)];
 for(let i=0;i<20;i++){
  const seq=sequenceList[i%5],before=requests.length;
  let visit=await reader.visit(seq);
  const hash=crypto.createHash('sha256').update(JSON.stringify(visit.projection.frames[0])).digest('hex');
  if(visit.projection.frames[0].seq!==seq||reader.stats().cachedPortions!==1)throw Error('wrong view/cache');
  results.push({seq,sha256:hash,companionBytes:requests.slice(before).reduce((n,r)=>n+r.bytes,0)});
  visit=null;await new Promise(resolve=>setImmediate(resolve));global.gc();global.gc();
  maxHeap=Math.max(maxHeap,process.memoryUsage().heapUsed);
 }
 await reader.visit(1);global.gc();global.gc();
 const report={frames:listing.identity.total_frames,identity:listing.identity,listingBytes:listingBytes.length,
  visits:results,maxSettledNodeHeap:maxHeap,finalNodeHeap:process.memoryUsage().heapUsed,
  peakNodeRSS:process.resourceUsage().maxRSS*1024,seconds:(performance.now()-started)/1000,
  cache:reader.stats(),limits:'Node V8 + native web APIs; not browser heap, viewport or network acceptance'};
 process.stdout.write(JSON.stringify(report,null,2));
})().catch(error=>{console.error(error);process.exitCode=1;});
'''

def measure_archive(folder):
    """Node-only retained-heap experiment; no browser acceptance assertion."""
    run = subprocess.run(["node", "--expose-gc", "-e", MEASUREMENT_HARNESS,
                          str(ROOT/"site/history-reader.js"), str(folder)],
                         capture_output=True, text=True, check=True, timeout=180)
    return json.loads(run.stdout)


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "--measure-archive":
        print(json.dumps(measure_archive(Path(sys.argv[2])), indent=2))
    else:
        unittest.main()
