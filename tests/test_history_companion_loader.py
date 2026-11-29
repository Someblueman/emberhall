"""Real producer seals through browser transport and validators in Node."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PRODUCERS = Path(os.environ.get('HOUSE_COMPANION_SOURCE_ROOT', ROOT))


@unittest.skipUnless(shutil.which('node'), 'Node provides browser streams and gzip')
@unittest.skipUnless((PRODUCERS / 'house/history_room_index.py').is_file(),
                     'Accepted companion source required; set HOUSE_COMPANION_SOURCE_ROOT to inspected source')
class CompanionLoaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = '''
import base64,json
from house import history_room_index as rooms,history_summary_index as summary
identity={'house_id':'house','journal_head':'journal','source_head':'source'}
frames=[{'seq':i,'at':i,'tasks':[{'id':'t','title':'Earlier words','status':'open'}],
         'rooms':[],'event':{'op':'task','actor':'a','title':'t'}} for i in range(1,4)]
projection={**identity,'frames':frames}
files={}
for kind,module in [('rooms',rooms),('summary',summary)]:
 listing,body=module.seal(module.build(projection))
 files[kind+'.json']=base64.b64encode(json.dumps(listing,separators=(',',':')).encode()).decode()
 files[listing['path']]=base64.b64encode(body).decode()
print(json.dumps({'identity':identity,'files':files}))
'''
        cls.fixture = json.loads(subprocess.check_output([sys.executable, '-c', script], cwd=PRODUCERS))

    def run_js(self, body):
        prelude = r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),zlib=require('node:zlib');
const {CompanionLoader,LIMITS}=require(process.argv[1]);
const api=require(process.argv[2]),fixture=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
const identity=fixture.identity,files=Object.fromEntries(Object.entries(fixture.files).map(([p,b])=>[p,Buffer.from(b,'base64')]));
let calls=[],mode=null,release=null,cancelled=0;
const fetchImpl=async(path,options)=>{
 assert.equal(options.redirect,'error');calls.push(path);
 if(mode==='stall'&&path==='rooms.json')return new Response(new ReadableStream({start(){},cancel(){cancelled++;}}));
 if(mode==='hold'&&path==='rooms.json')await new Promise(resolve=>release=resolve);
 if(mode==='missing')return new Response('',{status:404});
 if(mode==='missing-summary'&&path==='summary.json')return new Response('',{status:404});
 let raw=files[path];if(!raw)return new Response('',{status:404});
 if(mode==='corrupt'&&path.startsWith('history/')){raw=Buffer.from(raw);raw[12]^=1;}
 if(mode==='identity'&&path.endsWith('.json')){const value=JSON.parse(raw);value.source_head='wrong';raw=Buffer.from(JSON.stringify(value));}
 if(mode==='listing-overrun'&&path.endsWith('.json'))raw=Buffer.alloc(2049,32);
 if(mode==='body-overrun'&&path.startsWith('history/'))raw=Buffer.concat([raw,Buffer.from('x')]);
 if(mode==='decoded-size'&&path.endsWith('.json')){const value=JSON.parse(raw);value.decoded_bytes++;raw=Buffer.from(JSON.stringify(value));}
 if(mode==='path'&&path.endsWith('.json')){const value=JSON.parse(raw);value.path='https://example.invalid/private';raw=Buffer.from(JSON.stringify(value));}
 return new Response(raw);
};
const make=(timeout=1000)=>new CompanionLoader({fetchImpl,cryptoImpl:require('node:crypto').webcrypto,api,timeout});
'''
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / 'fixture.json'
            fixture.write_text(json.dumps(self.fixture))
            result = subprocess.run(['node', '-e', prelude + '\n(async()=>{' + body +
                                     '})().catch(error=>{console.error(error);process.exitCode=1;});',
                                     str(ROOT / 'site/history-companion-loader.js'),
                                     str(PRODUCERS / 'site/history-companions.js'), str(fixture)],
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_producer_seals_lazy_cache_and_cold_visit_accounting(self):
        self.run_js(r'''
const loader=make();assert.equal(calls.length,0);
const first=await loader.load(identity,{kinds:['rooms'],otherTransferBytes:100});
assert.equal(first.values.rooms.sequences.length,3);assert(!first.values.summary);
assert.equal(api.taskTitleAt(first.values.rooms,'t',2,{seq:3}),'Earlier words');
const second=await loader.load(identity);
assert.equal(second.values.rooms,first.values.rooms);assert(second.values.summary);
assert.equal(api.latelyEvents(second.values.summary,2,8).length,3);
assert.equal(calls.length,4);assert.equal(second.transferBytes,Object.values(files).reduce((n,b)=>n+b.length,0));
await loader.load(identity);const retained=loader.current;assert.equal(calls.length,4);
await assert.rejects(loader.load(identity,{otherTransferBytes:LIMITS.visit}),/budget/);
assert.equal(loader.current,retained);assert.equal(calls.length,4);
// Count the new listing/body with an already retained room companion before fetching its body.
const other=make();const room=await other.load(identity,{kinds:['rooms']});calls=[];
await assert.rejects(other.load(identity,{kinds:['summary'],otherTransferBytes:LIMITS.visit-room.transferBytes-files['summary.json'].length-1}),/budget/);
assert.deepEqual(calls,['summary.json']);assert.equal(other.current,room);
const empty=make();calls=[];
await assert.rejects(empty.load(identity,{otherTransferBytes:LIMITS.visit}),/budget/);assert.equal(calls.length,0);
await assert.rejects(empty.load(identity,{otherTransferBytes:LIMITS.visit-1}),/ceiling/);assert.equal(empty.current,null);
loader.dispose();assert.equal(loader.current,null);await assert.rejects(loader.load(identity),/disposed/);
''')

    def test_corruption_identity_lengths_paths_and_limits_keep_last_good(self):
        self.run_js(r'''
const loader=make(),good=await loader.load(identity,{kinds:['rooms']});
for(const failure of ['corrupt','identity','listing-overrun','body-overrun','decoded-size','path','missing']){
 mode=failure;calls=[];await assert.rejects(loader.load(identity,{kinds:['summary']}));
 assert.equal(loader.current,good);assert(calls.every(p=>!p.includes('example.invalid')));
}
mode=null;const result=await loader.load(identity);assert(result.values.summary);
''')

    def test_hash_bound_broken_gzip_checksum_refuses_before_validation(self):
        self.run_js(r'''
const loader=make(),good=await loader.load(identity,{kinds:['rooms']});
const seal=JSON.parse(files['summary.json']);const broken=Buffer.from(files[seal.path]);
broken[broken.length-8]^=1;
seal.sha256=require('node:crypto').createHash('sha256').update(broken).digest('hex');
seal.path=`history/summary-${seal.sha256}.json.gz`;files[seal.path]=broken;
files['summary.json']=Buffer.from(JSON.stringify(seal));
await assert.rejects(loader.load(identity,{kinds:['summary']}));assert.equal(loader.current,good);
''')

    def test_second_companion_failure_does_not_commit_first_candidate(self):
        self.run_js(r'''
const loader=make();mode='missing-summary';
await assert.rejects(loader.load(identity),/404/);assert.equal(loader.current,null);
assert(calls.some(path=>path.startsWith('history/rooms-')));assert(calls.includes('summary.json'));
mode=null;calls=[];const good=await loader.load(identity);assert(good.values.rooms&&good.values.summary);
assert.equal(calls.filter(path=>path==='rooms.json').length,1);
''')

    def test_stalled_timeout_and_superseded_publication_do_not_commit(self):
        self.run_js(r'''
const loader=make(),good=await loader.load(identity,{kinds:['summary']});loader.timeout=30;
mode='stall';await assert.rejects(loader.load(identity,{kinds:['rooms']}),/timed out/);assert.equal(loader.current,good);
assert.equal(cancelled,1);
loader.timeout=1000;mode='hold';const old=loader.load(identity,{kinds:['rooms']}).then(()=>{throw Error('stale committed');},e=>e);
while(!release)await new Promise(r=>setTimeout(r,1));mode=null;
const newer=await loader.load(identity,{kinds:['summary']});release();await old;assert.equal(loader.current,newer);
// A different head cannot reuse either verified index from the old head.
calls=[];await assert.rejects(loader.load({...identity,journal_head:'other'}),/identity/);
assert.equal(loader.current,newer);assert.deepEqual(calls,['rooms.json']);
''')

    def test_validator_refusal_is_atomic_and_input_identity_is_copied(self):
        self.run_js(r'''
const loader=make(),good=await loader.load(identity,{kinds:['summary']});
const original=loader.api;loader.api={...api,validateRoom(){throw Error('invalid sparse rows');}};
await assert.rejects(loader.load(identity,{kinds:['rooms']}),/invalid sparse rows/);assert.equal(loader.current,good);loader.api=original;
mode='hold';const id={...identity};const promise=loader.load(id,{kinds:['rooms']});
while(!release)await new Promise(r=>setTimeout(r,1));id.journal_head='mutated';mode=null;release();
const result=await promise;assert.equal(result.identity.journal_head,identity.journal_head);
''')


if __name__ == '__main__':
    unittest.main()
