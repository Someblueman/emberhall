"""Actual lesson producer seals through the lazy browser transport and query."""
import base64
import copy
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from house import history_archive_index as producer
from tests.test_history_archive_index import fixture, oracle

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('node'), 'Native streams, crypto and actual browser module')
class ArchiveBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        full = fixture();index = producer.build(full);files = producer.bundle(index)
        cases = [{'id': id, 'moment': frame} for id in [2, 3] for frame in full['frames']]
        partial = copy.deepcopy(full['frames'][5]);partial['archive'] = [dict(partial['archive'][0], claim='Selected wording')]
        cases += [{'id': 2, 'moment': partial}, {'id': 3, 'moment': partial}]
        payload = {'identity': {k: full[k] for k in producer.IDENTITY}, 'cases': cases,
                   'expected': oracle(full, cases),
                   'files': {name: base64.b64encode(body).decode() for name, body in files.items()}}
        prelude = r'''
const fs=require('fs'),assert=require('assert/strict'),zlib=require('zlib');
const api=require(process.argv[1]),input=JSON.parse(fs.readFileSync(process.argv[2]));
const files=Object.fromEntries(Object.entries(input.files).map(([p,b])=>[p,Buffer.from(b,'base64')]));
let mode=null,calls=[],release,cancelled=0;
const fetchImpl=async(path,options)=>{
 calls.push(path);assert.equal(options.redirect,'error');
 if(mode==='stall')return new Response(new ReadableStream({start(){},cancel(){cancelled++;}}));
 if(mode==='hold')await new Promise(r=>release=r);
 if(mode==='missing')return new Response('',{status:404});
 let raw=files[path];if(!raw)return new Response('',{status:404});
 if(mode==='identity'&&path==='archive.json'){const next=JSON.parse(raw);next.source_head='wrong';raw=Buffer.from(JSON.stringify(next));}
 if(mode==='overrun')raw=Buffer.alloc(500001,32);
 if(mode==='corrupt'&&path.endsWith('.gz')){raw=Buffer.from(raw);raw[12]^=1;}
 if(mode==='checksum'&&path==='archive.json'){
  const seal=JSON.parse(raw),entry=seal.lessons.find(row=>row[0]===3);
  const broken=Buffer.from(files[`history/archive-${entry[1]}.json.gz`]);broken[broken.length-8]^=1;
  entry[1]=require('crypto').createHash('sha256').update(broken).digest('hex');
  files[`history/archive-${entry[1]}.json.gz`]=broken;raw=Buffer.from(JSON.stringify(seal));
 }
 return new Response(raw);
};
const make=timeout=>new api.ArchiveLoader({fetchImpl,cryptoImpl:require('crypto').webcrypto,timeout:timeout||1000});
'''
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'input.json';path.write_text(json.dumps(payload))
            result = subprocess.run(['node', '-e', prelude+'\n(async()=>{'+checks+'})().catch(e=>{console.error(e);process.exitCode=1;});',
                                     str(ROOT/'site/history-archive.js'), str(path)], capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)

    def test_real_seals_query_equality_lazy_cache_and_copies(self):
        self.run_js(r'''
const loader=make();assert.equal(calls.length,0);
for(const [i,c] of input.cases.entries()){
 const result=await loader.load(input.identity,c.id,{otherTransferBytes:100});
 const actual=api.query(result.trail,c.moment);
 assert.deepEqual(actual,input.expected[i]);
 if(actual.length)actual[0].lesson.claim='changed';
 assert.deepEqual(api.query(result.trail,c.moment),input.expected[i]);
}
assert.equal(calls.length,5); // one listing; refetch only when switching the single retained lesson
const retained=loader.current;await loader.load(input.identity,3);assert.equal(loader.current,retained);assert.equal(calls.length,5);
await assert.rejects(loader.load(input.identity,true),/Invalid/);
await assert.rejects(loader.load(input.identity,999),/absent/);assert.equal(loader.current,retained);
''')

    def test_failed_identity_hash_budget_and_streams_keep_last_good(self):
        self.run_js(r'''
const loader=make(),retained=await loader.load(input.identity,2);
for(const bad of ['corrupt','missing']){mode=bad;await assert.rejects(loader.load(input.identity,3));assert.equal(loader.current,retained);}
mode='identity';await assert.rejects(loader.load({...input.identity,source_head:'new'},3),/publication/);assert.equal(loader.current,retained);
mode=null;const before=calls.length;
await assert.rejects(loader.load(input.identity,3,{otherTransferBytes:api.LIMITS.visit}),/budget/);assert.equal(calls.length,before);
mode='overrun';const fresh=make();await assert.rejects(fresh.load(input.identity,2),/byte ceiling/);assert.equal(fresh.current,null);
loader.listing=null;mode='checksum';await assert.rejects(loader.load(input.identity,3));assert.equal(loader.current,retained);
mode=null;await assert.rejects(loader.load({...input.identity,last_sequence:9,total_frames:9},3),/frame count/);assert.equal(loader.current,retained);
const recovered=await loader.load(input.identity,3);assert.equal(recovered.trail.lesson_id,3);
''')

    def test_timeout_supersession_and_input_mutation(self):
        self.run_js(r'''
const loader=make(),retained=await loader.load(input.identity,2);loader.listing=null;loader.timeout=25;
mode='stall';await assert.rejects(loader.load(input.identity,3),/timed out/);assert.equal(loader.current,retained);assert(cancelled>0);
mode='hold';const fresh=make();const identity={...input.identity},pending=fresh.load(identity,2);identity.source_head='mutated';
while(!release)await new Promise(r=>setTimeout(r,1));mode=null;release();await pending;assert.equal(fresh.current.identity.source_head,input.identity.source_head);
const other=make();release=null;mode='hold';const old=other.load(input.identity,2);while(!release)await new Promise(r=>setTimeout(r,1));
const resume=release;mode=null;const latest=await other.load(input.identity,3);resume();await assert.rejects(old,/superseded/);assert.equal(other.current,latest);
other.dispose();await assert.rejects(other.load(input.identity,2),/Invalid/);
''')

    def test_renderer_recovers_native_disabled_button_blur_without_stealing_focus(self):
        from tests.test_archive_lessons import HARNESS
        checks = r"""
(async()=>{
 document.body={tag:'body'};
 frame={seq:90,archive:[{...lesson('kept'),id:2}]};
 data={house_id:'h',journal_head:'j',source_head:'s',frames:[frame],history:{current_only:true,total_frames:90,last_sequence:90}};
 boundedNavigation={};selected='archive';archiveState.trailId=2;archiveState.query='kept';show();
 const blurOnDisable=button=>Object.defineProperty(button,'disabled',{configurable:true,get(){return this.blocked||false;},set(value){this.blocked=value;if(value&&document.activeElement===this)document.activeElement=document.body;}});
 boundedArchiveLoader={current:null,load:async()=>{throw Error('missing lesson body');}};
 let load=get('archive-history-load');blurOnDisable(load);load.focus();
 await load.listeners.click();assert.equal(document.activeElement,load);assert.equal(load.disabled,false);
 assert.equal(archiveState.query,'kept');assert.match(text(get('archive-trail')),/missing lesson body/);
 // A visitor's new keyboard place wins over recovery of the old button.
 let reject;boundedArchiveLoader.load=()=>new Promise((resolve,no)=>reject=no);
 const pending=load.listeners.click();get('archive-search').focus();reject(Error('missing again'));await pending;
 assert.equal(document.activeElement,get('archive-search'));
 boundedArchiveLoader.load=async()=>{boundedArchiveLoader.current={identity:{house_id:'h',journal_head:'j',source_head:'s'},trail:{lesson_id:2,last_sequence:90,rows:[[2,frame.archive[0]]]}};};
 refreshView=()=>show();load.focus();await load.listeners.click();
 assert.equal(document.activeElement,get('archive-trail'));assert.equal(get('archive-history-load'),null);
 assert.equal(archiveState.query,'kept');
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        script = HARNESS + "\nctx.EmberhallHistoryArchive=require(process.argv[2]);\nvm.runInContext(" + repr(checks) + ",ctx);"
        result = subprocess.run(['node', '-e', script, str(ROOT/'site/house.js'), str(ROOT/'site/history-archive.js')],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)

    def test_accepts_archive_counts_and_revision_numbers_above_the_old_limit(self):
        self.run_js(r'''
const loader=make(),result=await loader.load(input.identity,2);
const listing=JSON.parse(files['archive.json']);listing.total_frames=listing.last_sequence=225003;
listing.lessons.at(-1)[0]=225001;
assert.equal(api.validateListing(listing,{...input.identity,last_sequence:225003,total_frames:225003}),listing);
const trail=structuredClone(result.trail);trail.lesson_id=225001;trail.last_sequence=225003;
for(const row of trail.rows){row[0]+=225000;row[1].id=225001;}
trail.last_sequence=trail.rows.at(-1)[0];
assert.equal(api.validateTrail(trail,input.identity,225001,trail.last_sequence),trail);
assert(api.query(trail,{seq:trail.last_sequence,archive:[]}).length>0);
assert.throws(()=>api.validateListing({...listing,last_sequence:Number.MAX_SAFE_INTEGER+1},input.identity),/Invalid/);
''')

    def test_validator_refuses_dense_shapes_and_bad_revisions(self):
        self.run_js(r'''
const loader=make(),result=await loader.load(input.identity,2),before=JSON.stringify(result.trail);
let bad=structuredClone(result.trail);bad.rows[1][0]=bad.rows[0][0];assert.throws(()=>api.validateTrail(bad,input.identity,2,8));
bad=structuredClone(result.trail);bad.rows[0][1].claim=String.fromCharCode(0xd800);assert.throws(()=>api.validateTrail(bad,input.identity,2,8));
bad=structuredClone(result.trail);bad.rows[0][1].reviews=true;assert.throws(()=>api.validateTrail(bad,input.identity,2,8));
assert.throws(()=>api.validateListing({...JSON.parse(files['archive.json']),lessons:new Array(8001)},input.identity));
assert.throws(()=>api.query(result.trail,{seq:9,archive:[]}));assert.equal(JSON.stringify(result.trail),before);
''')


NATIVE_ARCHIVE_PROBE = r'''
<script>
window.addEventListener('DOMContentLoaded',()=>{
 const button=document.createElement('button');button.id='trial-archive';button.textContent='Try earlier lesson changes';document.body.prepend(button);
 const output=document.createElement('pre');output.id='trial-archive-result';output.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;max-width:100%';document.body.append(output);
 const wait=ms=>new Promise(r=>setTimeout(r,ms));
 async function until(check){for(let i=0;i<120&&!check();i++)await wait(50);if(!check())throw Error('Archive action did not finish');}
 button.onclick=async()=>{
  const report={};let loader,fetcher;
  try{
   if(!frame||frame.seq!==__ARCHIVE_LATEST__)throw Error('Retained latest snapshot not ready');
   choose('archive');archiveState={...archiveState,query:'filesystem-input-validation',status:'all',page:0,trailId:15,trailPage:0};roomPanel();
   const origin=frame.seq,prior=data,load=document.getElementById('archive-history-load');if(!load)throw Error('Lesson history load control missing');
   load.focus();loader=boundedArchiveLoader=new EmberhallHistoryArchive.ArchiveLoader();fetcher=loader.fetch;let refused=false;
   loader.fetch=async(path,options)=>{if(path.endsWith('.gz')&&!refused){refused=true;return new Response('',{status:404});}return fetcher(path,options);};
   load.click();await until(()=>!load.disabled);
   report.failure={refused,sameData:data===prior,sameFocus:document.activeElement===load,query:document.getElementById('archive-search')?.value,message:document.getElementById('archive-trail')?.textContent};
   if(!refused||data!==prior||document.activeElement!==load||archiveState.query!=='filesystem-input-validation')throw Error('Failed lesson load changed the selection or search');
   load.click();await until(()=>Boolean(archiveForMoment(15))&&!document.getElementById('archive-history-load'));
   report.loaded={revisions:archiveLessonChanges(15,data.frames,frame).length,focus:document.activeElement?.id,bytes:loader.current.transferBytes};
   let visit=document.getElementById('archive-visit-15-15');if(!visit){document.getElementById('archive-trail-older')?.click();visit=document.getElementById('archive-visit-15-15');}if(!visit)throw Error('First lesson view is missing after opening older views');visit.focus();visit.click();await until(()=>frame.seq===15);
   report.visit={sequence:frame.seq,frames:data.frames.length};
   const back=document.getElementById('archive-return');if(!back)throw Error('Archive return control missing');back.click();await until(()=>frame.seq===origin);
   await wait(300);report.returned={sequence:frame.seq,query:document.getElementById('archive-search')?.value,focus:document.activeElement?.id,selected,page:archiveState.trailPage};
   if(report.loaded.revisions!==__ARCHIVE_REVISIONS__||frame.seq!==origin||report.returned.query!=='filesystem-input-validation'||report.returned.focus!=='archive-visit-15-15'||report.returned.page!==1)throw Error('Archive search or keyboard place was not restored');
   report.done=true;
  }catch(error){report.error=error.message;}
  finally{if(loader&&fetcher)loader.fetch=fetcher;output.textContent='ARCHIVE TRIAL '+JSON.stringify(report);}
 };
});
</script>
'''


def prepare_native_archive_trial(destination):
    page = destination/'index.html'
    original = page.read_text()
    if 'id=\'trial-archive\'' in original:
        raise ValueError('Archive trial is already prepared')
    # Bind the probe to the retained fixture rather than one old publication.
    import gzip
    from house.history_archive_index import open_trail, query
    manifest = json.loads((destination/'current.json').read_bytes())
    snapshot = json.loads(gzip.decompress((destination/manifest['gzip']).read_bytes()))
    selected = snapshot['frames'][0]
    listing = json.loads((destination/'archive.json').read_bytes())
    entry = next(row for row in listing['lessons'] if row[0] == 15)
    trail = open_trail(listing, 15, (destination/f'history/archive-{entry[1]}.json.gz').read_bytes(), snapshot)
    probe = NATIVE_ARCHIVE_PROBE.replace('__ARCHIVE_LATEST__', str(selected['seq'])).replace(
        '__ARCHIVE_REVISIONS__', str(len(query(trail, selected))))
    page.write_text(original.replace('</body>', probe+'</body>'))
    (destination/'steps-archive.json').write_text(json.dumps([
        {'wait': 2000}, {'wait': 1500}, {'click': '#trial-archive'},
        {'wait': 2000}, {'wait': 2000}, {'wait': 2000}]))


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == '--prepare-native':
        prepare_native_archive_trial(Path(sys.argv[2]))
    else:
        unittest.main()
