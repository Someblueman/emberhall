"""Exercise the page wiring with the real bounded sequence adapter."""
from pathlib import Path
import re
import shutil
import subprocess
import unittest

ROOT = Path(__file__).parents[1]


@unittest.skipUnless(shutil.which('node'), 'Node runs the renderer wiring')
class HistoryActivationTests(unittest.TestCase):
    def test_inline_components_match_reviewable_sources_and_gate_stays_dormant(self):
        page = (ROOT / 'site/index.html').read_text()
        for name in ('history-reader', 'history-navigation'):
            body = re.search(r'<script id="' + name + r'-bundle">\n([\s\S]*?)  </script>', page)[1]
            self.assertEqual(body, (ROOT / f'site/{name}.js').read_text())
        self.assertNotIn('history-portions.json', (ROOT / 'site/house.js').read_text())
        # The merge must compose both inline components with the independent
        # renderer refuge, without duplicating or moving the guard behind them.
        scripts = re.findall(r'<script\b[^>]*\bid="([^"]+)"', page.split("</head>", 1)[0])
        self.assertEqual(scripts, ['renderer-failure-guard', 'history-reader-bundle',
                                  'history-navigation-bundle', 'house-renderer'])
        self.assertEqual(page.count('id="renderer-failure"'), 1)
        self.assertNotRegex(page, r'EmberhallBoundedHistoryEnabled\s*=')

    def test_valid_event_load_failure_does_not_mark_the_number_invalid(self):
        from tests.test_event_navigation import EventNavigationTests
        EventNavigationTests.run_js(self, r'''
(async()=>{
 seed();boundedNavigation={present:{identity:{last_sequence:50}},jump:async()=>{throw Error('missing portion');}};
 input.focus();submit('20');for(let i=0;i<8;i++)await Promise.resolve();
 assert.equal(frame.seq,50);assert.equal(document.activeElement,input);assert(!input.attrs['aria-invalid']);
 assert.match(result.textContent,/current view is kept/);
 submit('51');assert.equal(input.attrs['aria-invalid'],'true');assert.match(result.textContent,/events 1–50/);
})();
''')

    def test_wiring_failure_cancellation_refresh_and_room_return(self):
        script = r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const root=process.argv[1],nodes={};
function node(id){return nodes[id]??=( {id,textContent:'',value:'',attrs:{},listeners:{},
 setAttribute(k,v){this.attrs[k]=v;},addEventListener(k,fn){this.listeners[k]=fn;},
 focus(){document.activeElement=this;}});}
const document={getElementById:node,activeElement:node('event-number')};
const pending=new Map(),calls=[];let failure=null;
const identity={house_id:'h',journal_head:'j',source_head:'s',total_frames:10,first_sequence:1,last_sequence:10};
const projection=seq=>({version:1,house_id:'h',journal_head:'j',source_head:'s',frames:[{seq,rooms:[{id:'hearth',floor:0}]}],
 history:{current_only:true,total_frames:10,last_sequence:10}});
class Reader {
 constructor(){this.identity=null;}cancel(){}async fetchListing(id){this.identity={...id};}
 async visit(seq){calls.push(seq);if(failure===seq)throw Error('missing portion');
  if(pending.has(seq))await pending.get(seq).promise;
  return {identity:this.identity,projection:{...projection(seq),house_id:this.identity.house_id,journal_head:this.identity.journal_head,source_head:this.identity.source_head}};}
}
const ctx=vm.createContext({document,console,Promise,TextEncoder,TextDecoder,AbortSignal,Response,Blob,DecompressionStream,gzip:value=>require('zlib').gzipSync(Buffer.from(value)),EmberhallHistoryReader:{HistoryReader:Reader},
 EmberhallHistoryNavigation:require(root+'/site/history-navigation.js')});
const source=fs.readFileSync(root+'/site/house.js','utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
vm.runInContext(source.slice(0,-tail.length),ctx);
ctx.projection=projection;ctx.assert=assert;ctx.calls=calls;ctx.pending=pending;
ctx.fail=value=>failure=value;
(async()=>{await vm.runInContext(`(async()=>{
 let renders=0,renderFailure=null;refreshView=()=>{frame=data.frames[index];renders++;if(frame.seq===renderFailure)throw Error("render failed");};
 data=projection(10);frame=data.frames[0];selected='hearth';
 installBoundedNavigation(data);assert.equal(await ensureHistory(),false);
 assert.equal(await jumpToSequence(1),true);assert.equal(frame.seq,1);assert.equal(current,false);
 assert.equal(data.frames.length,1);assert.equal(lastHistorySequence(),10);
 const oldData=data,oldFocus=document.activeElement;fail(4);
 assert.equal(await jumpToSequence(4),false);assert.equal(data,oldData);assert.equal(document.activeElement,oldFocus);
 assert.match($('event-number-result').textContent,/current view is kept/);fail(null);
 renderFailure=6;assert.equal(await jumpToSequence(6),false);assert.equal(data,oldData);
 assert.equal(frame.seq,1);assert.equal(document.activeElement,oldFocus);renderFailure=null;

 let release;pending.set(2,{promise:new Promise(r=>release=r)});
 const old=jumpToSequence(2);await Promise.resolve();await Promise.resolve();
 await boundedVisit(()=>boundedNavigation.latest());release();await old;
 assert.equal(frame.seq,10);assert.equal(current,true);assert.equal(calls.filter(s=>s===10).length,0);
 await jumpToSequence(5);await boundedVisit(()=>boundedNavigation.previous());assert.equal(frame.seq,4);
 await boundedVisit(()=>boundedNavigation.next());assert.equal(frame.seq,5);
 // A return fetches its evicted origin and restores state/focus only on success.
 let restored=0;workshopButton=(parent,label,handler)=>{const button=$('return');button.handler=handler;return button;};
 html=()=>{};choose=room=>selected=room;render=()=>{frame=data.frames[index];};workshopFocus=id=>$(id).focus();
 const trail={sequence:1,identity:publicationIdentity(data),target:'origin'};
 boundedRoomReturn({},trail,'hearth','Back','back',()=>restored++);
 fail(1);await $('return').handler();assert.equal(restored,0);assert.equal(frame.seq,5);
 fail(null);await $('return').handler();assert.equal(frame.seq,1);assert.equal(restored,1);assert.equal(document.activeElement.id,'origin');
 const newer=projection(11);newer.history.total_frames=11;newer.history.last_sequence=11;newer.journal_head='new';
 installBoundedNavigation(newer);assert.equal(frame.seq,1);assert.equal(data.journal_head,'j');
 let staleButton=false;workshopButton=()=>{staleButton=true;};
 boundedRoomReturn({},trail,'hearth','Back','back',()=>{});assert.equal(staleButton,false);
 await boundedVisit(()=>boundedNavigation.latest());assert.equal(frame.seq,11);assert.equal(data.journal_head,'new');
 // Explicit publication recovery is bounded and keeps a historical selection.
 await jumpToSequence(1);const selectedView=data;const oldSequence=frame.seq;
 const newest=projection(12);newest.history.total_frames=12;newest.history.last_sequence=12;newest.journal_head='newest';
 fetch=async()=>new Response(JSON.stringify(newest));recoveryReady=true;controlsReady=true;
 assert.equal(await refreshHistoryPublication(),true);assert.equal(data,selectedView);assert.equal(frame.seq,oldSequence);
 assert.equal(boundedNavigation.present.identity.last_sequence,12);
 assert.match($('event-number-result').textContent,/Latest opens event 12/);
 await boundedVisit(()=>boundedNavigation.latest());assert.equal(frame.seq,12);assert.equal(data.journal_head,'newest');
 // An unchanged publication does not cancel a later visitor's pending target.
 let done;pending.set(3,{promise:new Promise(r=>done=r)});const held=jumpToSequence(3);
 await Promise.resolve();const generation=boundedNavigation.generation;installBoundedNavigation(newest);
 assert.equal(boundedNavigation.generation,generation);done();await held;
 // Snapshot recovery retries a missing companion once, without an archive fetch.
 const manifest={version:1,gzip:'current/0123456789abcdef.json.gz',journal_head:newest.journal_head,source_head:newest.source_head,history:newest.history};
 let reads=[];fetch=async path=>{reads.push(path);return path.startsWith('current.json')?new Response(JSON.stringify(manifest)):
  reads.length===1?new Response('',{status:404}):new Response(gzip(JSON.stringify(newest)));};
 const recovered=await readBoundedCurrentSnapshot(new Response(JSON.stringify(manifest)));
 assert.equal(recovered.frames[0].seq,12);assert.equal(reads.length,3);assert(reads.every(path=>path.startsWith('current')));
 reads=[];fetch=async path=>{reads.push(path);return path.startsWith('current.json')?new Response(JSON.stringify(manifest)):new Response('',{status:404});};
 assert.equal(await readBoundedCurrentSnapshot(new Response(JSON.stringify(manifest))).then(()=>true,()=>false),false);
 assert.equal(reads.length,3);
 assert.equal(await readBoundedCurrentSnapshot(new Response(new Uint8Array(8000001))).then(()=>true,()=>false),false);


})()`,ctx);})().catch(e=>{console.error(e);process.exitCode=1;});
'''
        result = subprocess.run(['node', '-e', script, str(ROOT)], capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

@unittest.skipUnless(shutil.which('node'), 'Node runs catch-up reducer and streams')
class BoundedCatchupActivationTests(unittest.TestCase):
    def test_sparse_queries_match_existing_reducer_and_loader_fails_closed(self):
        import json
        import tempfile
        from house.history_changes import build, query, seal
        from tests.test_history_changes import fixture
        full = fixture()
        # The moment transport uses contiguous event sequences. Preserve fixture
        # disappearance and old wording while changing only the sequence labels.
        for i, frame in enumerate(full['frames']):
            frame['seq'] = i + 1
        index = build(full)
        listing, compressed = seal(index)
        cases = [[end, start] for end in range(80) for start in (None, 0, 1, end, end + 1, end + 2, True)]
        payload = {'full': full, 'index': index, 'cases': cases,
                   'expected': [query(index, *args) for args in cases],
                   'listing': listing, 'compressed': list(compressed)}
        script = r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict'),crypto=require('crypto').webcrypto;
const root=process.argv[1],fixture=JSON.parse(fs.readFileSync(process.argv[2]));
const nodes={},get=id=>nodes[id]??={id,textContent:'',disabled:false,focus(){document.activeElement=this;}};
const document={getElementById:get,activeElement:get('load')};
const ctx=vm.createContext({document,console,TextEncoder,TextDecoder,AbortController,Blob,DecompressionStream,
 setTimeout,clearTimeout,crypto,Response});
const source=fs.readFileSync(root+'/site/house.js','utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
vm.runInContext(source.slice(0,-tail.length),ctx);ctx.fixture=fixture;ctx.assert=assert;ctx.get=get;
(async()=>{await vm.runInContext(`(async()=>{
 const id={journal_head:fixture.full.journal_head,source_head:fixture.full.source_head,total_frames:80,last_sequence:80};
 validateCatchupIndex(fixture.index,id);
 for(let i=0;i<fixture.cases.length;i++){
  const [end,start]=fixture.cases[i],actual=queryCatchupIndex(fixture.index,end+1,start);
  assert.deepEqual(JSON.parse(JSON.stringify(actual)),JSON.parse(JSON.stringify(fixture.expected[i])));
  assert.deepEqual(JSON.parse(JSON.stringify(actual)),JSON.parse(JSON.stringify(buildCatchupDigest(fixture.full.frames,end,start))));
 }
 const answer=queryCatchupIndex(fixture.index,80,1);answer.tasks[0].title='changed';
 assert.notEqual(queryCatchupIndex(fixture.index,80,1).tasks[0].title,'changed');
 assert.throws(()=>validateCatchupIndex(fixture.index,{...id,journal_head:'other'}));
 const malformed=JSON.parse(JSON.stringify(fixture.index));malformed.rooms[0][1]=999;
 assert.throws(()=>validateCatchupIndex(malformed,id));
 data={...fixture.full,frames:[fixture.full.frames.at(-1)],history:{current_only:true,total_frames:80,last_sequence:80}};
 frame=data.frames[0];selected='parlor';boundedReader=null;let renders=0;refreshView=()=>renders++;
 const listing=fixture.listing,body=new Uint8Array(fixture.compressed),calls=[];
 fetch=async path=>{calls.push(path);return new Response(path==='changes.json'?JSON.stringify(listing):body);};
 assert.equal(await loadBoundedCatchup(get('load'),get('status')),true);assert.equal(renders,1);
 assert.equal(catchupForMoment().tasks.length,fixture.index.tasks.length);assert.equal(document.activeElement.id,'catchup-seq');
 const saved=boundedCatchup,view=data,focus=document.activeElement;
 fetch=async path=>new Response(path==='changes.json'?JSON.stringify({...listing,journal_head:'other'}):body);
 assert.equal(await loadBoundedCatchup(get('load'),get('status')),false);
 assert.equal(boundedCatchup,saved);assert.equal(data,view);assert.equal(document.activeElement,focus);
 const corrupt=body.slice();corrupt[20]^=1;
 fetch=async path=>new Response(path==='changes.json'?JSON.stringify(listing):corrupt);
 assert.equal(await loadBoundedCatchup(get('load'),get('status')),false);assert.equal(boundedCatchup,saved);
 assert.match(get('status').textContent,/current view is kept/);
 // A stream exceeding its listed size is refused before JSON parsing.
 assert.equal(await boundedBytes(new Response(new Uint8Array(20)).body,10).then(()=>true,()=>false),false);
})()`,ctx);})().catch(e=>{console.error(e);process.exitCode=1;});
'''
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'catchup.json'
            path.write_text(json.dumps(payload))
            result = subprocess.run(['node', '-e', script, str(ROOT), str(path)], capture_output=True, text=True, timeout=25)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


def prepare_native_fixture(portions, changes, destination, missing_middle=False):
    """Copy a retained public prefix into a disposable, offline native trial.

    No journal access, exporter activation, network requests or new dependencies.
    The production activation flag stays off; only this fixture opts in.
    """
    import gzip
    import hashlib
    import json
    from house.history_changes import open_index
    from house.history_portions import read_portion

    if destination.exists():
        raise ValueError('Use a new trial directory; existing files are preserved')
    listing_bytes = (portions / 'history-portions.json').read_bytes()
    listing = json.loads(listing_bytes)
    identity = listing['identity']
    last = identity['last_sequence']
    if last < 50000:
        raise ValueError('Native acceptance needs a retained public prefix of at least fifty thousand events')
    present = read_portion(listing, last, identity, lambda name: (portions / name).read_bytes())
    present['frames'] = [present['frames'][-1]]
    present['history'] = {'current_only': True, 'total_frames': identity['total_frames'], 'last_sequence': last}
    present['scars'] = {scar['id']: present['scars'][scar['id']] for scar in present['frames'][0]['scars']}
    sequences = [1, (last + 1) // 2, last, 256, 257]
    needed = sequences + [voice['seq'] for voice in present['frames'][0].get('hearth', []) if isinstance(voice.get('seq'), int)]
    destination.mkdir(parents=True)
    def write(name, body):
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
    write('history-portions.json', listing_bytes)
    entries = [listing['metadata']] + [entry for entry in listing['portions']
               if any(entry['first'] <= seq <= entry['last'] for seq in needed)]
    for entry in entries:
        if missing_middle and entry.get('first', last) <= sequences[1] <= entry.get('last', 0):
            continue
        write(entry['path'], (portions / entry['path']).read_bytes())
    raw = json.dumps(present, ensure_ascii=False, separators=(',', ':')).encode()
    body = gzip.compress(raw, mtime=0)
    path = 'current/' + hashlib.sha256(body).hexdigest()[:16] + '.json.gz'
    write(path, body)
    manifest = {'version': 1, 'gzip': path, 'journal_head': identity['journal_head'],
                'source_head': identity['source_head'], 'history': present['history']}
    write('current.json', json.dumps(manifest).encode())
    write('head.json', json.dumps({'journal_head': identity['journal_head'], 'source_head': identity['source_head'],
                                 'seq': last, 'history_portions_version': 1}).encode())
    change_listing_bytes = (changes / 'changes.json').read_bytes()
    change_listing = json.loads(change_listing_bytes)
    companion = (changes / change_listing['path']).read_bytes()
    open_index(change_listing, companion, identity['journal_head'], identity['source_head'])
    write('changes.json', change_listing_bytes)
    write(change_listing['path'], companion)
    for name in ('house.js', 'house.css', 'projects.json'):
        write(name, (ROOT / 'site' / name).read_bytes())
    source_hash = hashlib.sha256((destination / 'house.js').read_bytes()).hexdigest()
    probe = NATIVE_PROBE.replace('__SOURCE_SHA__', source_hash).replace('__SEQUENCES__', json.dumps(sequences))
    page = (ROOT / 'site/index.html').read_text().replace('<head>',
            '<head>\n<script>globalThis.EmberhallBoundedHistoryEnabled=true;</script>')
    write('index.html', page.replace('</body>', probe + '</body>').encode())
    steps = [{'wait': 2000}, {'wait': 1500}, {'click': '#trial-run'}] + [{'wait': 2000}] * 5 + [{'wait': 1500}]
    write('steps-twenty.json', json.dumps(steps).encode())
    steps = [{'wait': 2000}, {'wait': 1500}, {'fill': ['#event-number', '1']}, {'press': 'Enter'}, {'wait': 1200},
             {'fill': ['#event-number', str(sequences[1])]}, {'press': 'Enter'}, {'wait': 1500}]
    write('steps-failure.json', json.dumps(steps).encode())
    steps += [{'click': '#present'}, {'wait': 800}, {'fill': ['#event-number', '1']}, {'press': 'Enter'}, {'wait': 1200}]
    write('steps-keyboard.json', json.dumps(steps).encode())
    print(json.dumps({'frames': last, 'renderer_sha256': source_hash, 'directory': str(destination),
                      'note': 'Disposable public fixture: remove before coordinator preservation.'}))


NATIVE_PROBE = r'''
<script>
window.addEventListener('DOMContentLoaded',()=>{
 const button=document.createElement('button');button.id='trial-run';button.textContent='Run retained history trial';document.body.prepend(button);
 const probe=document.createElement('pre');probe.id='trial-measurement';probe.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;max-width:100%;';document.body.prepend(probe);
 const report={sourceSHA:'__SOURCE_SHA__',samples:[],peakHeap:0,room:null};
 const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 const sample=()=>({event:frame.seq,current,frames:data.frames.length,identity:[data.journal_head,data.source_head],heap:performance.memory?.usedJSHeapSize,cache:boundedReader?.stats()});
 const draw=()=>{report.requests=performance.getEntriesByType('resource').filter(e=>/history-portions/.test(e.name)).map(e=>({path:e.name.split('/').at(-1),bytes:e.encodedBodySize,transfer:e.transferSize}));probe.textContent='NATIVE TRIAL '+JSON.stringify(report);};
 setInterval(()=>{report.peakHeap=Math.max(report.peakHeap,performance.memory?.usedJSHeapSize||0);},50);
 button.addEventListener('click',async()=>{
  try {
   if(typeof frame==='undefined'||!frame)throw Error('snapshot not ready');
   const start=performance.now();
   for(let i=0;i<20;i++){
    const sequence=__SEQUENCES__[i%5];
    if(!await jumpToSequence(sequence))throw Error('visit failed '+sequence);
    await wait(300);report.samples.push(sample());draw();
   }
   await boundedVisit(()=>boundedNavigation.latest());choose('hearth');
   const origin=frame.seq,link=document.querySelector('[id^="hearth-visit-"]');
   if(!link)throw Error('room link missing');const reading=link.closest('details.room-reading');if(reading&&!reading.open){reading.querySelector('summary').click();await wait(100);}link.focus();link.click();
   for(let i=0;i<60&&frame.seq===origin;i++)await wait(50);
   const visited=frame.seq,back=document.getElementById('hearth-return');
   if(!back)throw Error('room return missing');back.click();
   for(let i=0;i<60&&frame.seq!==origin;i++)await wait(50);
   await wait(600);report.room={origin,visited,returned:frame.seq,selected,focus:document.activeElement?.id,target:link.id};if(frame.seq!==origin||document.activeElement?.id!==link.id)throw Error('room origin or focus was not restored');
   choose('parlor');await loadBoundedCatchup(document.getElementById('catchup-load'),document.getElementById('catchup-load-status'));await wait(600);report.catchup={loaded:Boolean(catchupForMoment()),answer:catchupForMoment()?queryCatchupIndex(catchupForMoment(),frame.seq,null):null};report.samples.push(sample());report.seconds=(performance.now()-start)/1000;report.done=true;draw();
  }catch(error){report.error=error.message;draw();}
 });
});
</script>
'''


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == '--prepare-native':
        import argparse
        parser = argparse.ArgumentParser()
        parser.add_argument('--prepare-native', action='store_true')
        parser.add_argument('--portions', type=Path, required=True)
        parser.add_argument('--changes', type=Path, required=True)
        parser.add_argument('--output', type=Path, required=True)
        parser.add_argument('--missing-middle', action='store_true')
        args = parser.parse_args()
        prepare_native_fixture(args.portions, args.changes, args.output, args.missing_middle)
    else:
        unittest.main()
