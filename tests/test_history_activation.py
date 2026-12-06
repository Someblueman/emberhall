"""Exercise the page wiring with the real bounded sequence adapter."""
from pathlib import Path
import re
import shutil
import subprocess
import unittest

from tests.support import HouseCase

ROOT = Path(__file__).parents[1]


@unittest.skipUnless(shutil.which('node'), 'Node runs the renderer wiring')
class HistoryActivationTests(unittest.TestCase):
    def test_inline_components_match_reviewable_sources_and_activation_is_coordinated(self):
        page = (ROOT / 'site/index.html').read_text()
        for name in ('history-reader', 'history-navigation', 'history-companions', 'history-companion-loader', 'history-archive'):
            body = re.search(r'<script id="' + name + r'-(?:bundle|script)">\n([\s\S]*?)  </script>', page)[1]
            self.assertEqual(body, (ROOT / f'site/{name}.js').read_text())
        self.assertTrue('history-portions.json' in (ROOT / 'site/house.js').read_text(),
                        'Committed renderer must request sealed history publication')
        # The merge must compose both inline components with the independent
        # renderer refuge, without duplicating or moving the guard behind them.
        scripts = re.findall(r'<script\b[^>]*\bid="([^"]+)"', page.split("</head>", 1)[0])
        self.assertEqual(scripts, ['renderer-failure-guard', 'history-activation', 'history-reader-bundle',
                                  'history-navigation-bundle', 'history-companions-script',
                                  'history-companion-loader-script', 'history-archive-script', 'house-renderer'])
        self.assertEqual(page.count('id="renderer-failure"'), 1)
        self.assertEqual(page.count('globalThis.EmberhallBoundedHistoryEnabled=true;'), 1)
        self.assertLess(page.index('id="history-activation"'), page.index('id="history-reader-bundle"'))
        self.assertIn('bounded-history=1', page)

    def test_new_publication_requires_matching_history_reader(self):
        script = r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(process.argv[1],'utf8');
const end=source.lastIndexOf("refresh();\nsetInterval(watch,10000);");
async function load(reader,version){
 const snapshot={version,house_id:"h",journal_head:"j",source_head:"s",frames:[{seq:1}],
                 history:{current_only:true,total_frames:1,last_sequence:1}};
 const ctx=vm.createContext({EmberhallBoundedHistoryEnabled:true,EmberhallHistoryReader:reader,
    AbortSignal,TextDecoder,Response,fetch:async()=>new Response(JSON.stringify(snapshot))});
 vm.runInContext(source.slice(0,end),ctx);
 return vm.runInContext(`(async()=>{
   const nodes=new Map();
   globalThis.document={getElementById(id){
     if(!nodes.has(id))nodes.set(id,{hidden:true,setAttribute(){}});
     return nodes.get(id);
   }};
   recoveryReady=true;controlsReady=true;
   refreshView=()=>{};loadCraftOutcomes=()=>{};loadCatalog=async()=>{};installBoundedNavigation=()=>{};
   let companions=0;
   prepareHistoryCompanions=async()=>{companions++;return {};};
   const opened=await loadRecord(false);
   return [opened,companions,$("presence-line").textContent];
 })()`,ctx);
}
(async()=>{
 const old=await load({runReceiptVersion:2},3);
 assert.equal(old[0],false);assert.equal(old[1],0);assert.match(old[2],/record is unavailable/);
 for(const version of [1,2,3]){
  const result=await load({runReceiptVersion:2,historyContractVersion:3},version);
  assert.equal(result[0],true);assert.equal(result[1],1);
 }
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
        result = subprocess.run(
            ['node', '-e', script, str(ROOT / 'site/house.js')], capture_output=True, text=True, timeout=25)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_polling_shows_a_reload_action_for_an_unsupported_publication(self):
        script = r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(process.argv[1],'utf8');
const end=source.lastIndexOf("refresh();\nsetInterval(watch,10000);");
const snapshot={version:1,journal_head:"j",source_head:"s",frames:[{seq:1}],
                history:{current_only:true,total_frames:1,last_sequence:1}};
let currentResponse=snapshot, reloads=0;
const location={hash:"",reload(){reloads++;}};
const ctx=vm.createContext({
  AbortSignal,Response,location,window:{location,addEventListener(){}},
  fetch:async path=>path.startsWith("head.json")
    ? new Response(JSON.stringify({history_portions_version:99}))
    : currentResponse ? new Response(JSON.stringify(currentResponse)) : new Response("",{status:503}),
});
vm.runInContext(source.slice(0,end),ctx);
vm.runInContext(`(async()=>{
  const nodes=new Map();
  globalThis.document={getElementById(id){
    if(!nodes.has(id))nodes.set(id,{hidden:true,setAttribute(){},
      addEventListener(type,listener){this[type]=listener;}});
    return nodes.get(id);
  },querySelectorAll(){return [];}};
  controlsReady=true;
  refreshView=()=>{};loadCraftOutcomes=()=>{};loadCatalog=async()=>{};
  await refresh(false);
})()`,ctx).then(async()=>{
  const get=id=>vm.runInContext(`document.getElementById(${JSON.stringify(id)})`,ctx);
  assert.equal(get("record-load").hidden,true);
  await vm.runInContext("watch()",ctx);
  assert.equal(get("record-load").hidden,false);
  assert.match(get("error").textContent,/Reload this page/);
  assert.equal(get("record-reload").hidden,false);
  assert.equal(vm.runInContext("data.frames[0].seq",ctx),1);
  get("record-reload").click();
  assert.equal(reloads,1);
  await vm.runInContext("refresh(false)",ctx);
  assert.equal(get("record-load").hidden,true);
  assert.equal(get("record-reload").hidden,true);
  currentResponse=null;
  await vm.runInContext("refresh(false)",ctx);
  assert.equal(get("record-load").hidden,false);
  assert.equal(get("record-retry").textContent,"Try again");
  currentResponse=snapshot;
  await get("record-retry").click();
  assert.equal(get("record-load").hidden,true);
  assert.equal(reloads,1);
}).catch(error=>{console.error(error);process.exitCode=1;});
'''
        result = subprocess.run(
            ['node', '-e', script, str(ROOT / 'site/house.js')], capture_output=True, text=True, timeout=25)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_connected_queries_use_global_ordinals_and_failed_budget_keeps_selection(self):
        import base64
        import json
        import tempfile
        from house import history_room_index as rooms, history_summary_index as summary
        from tests.test_history_companions import combined
        from tests.test_history_summary_index import catalog
        full = combined(650)
        for ordinal, moment in enumerate(full['frames']):
            moment['seq'] = ordinal + 1
        files = {}
        for kind, module in [('rooms', rooms), ('summary', summary)]:
            seal, body = module.seal(module.build(full))
            files[kind + '.json'] = base64.b64encode(json.dumps(seal).encode()).decode()
            files[seal['path']] = base64.b64encode(body).decode()
        queries = [{'end': i, 'at': full['frames'][i]['at'], 'limit': 6, 'catalog': catalog(),
                    'labels': [['t-0', max(0, i-1)]]} for i in [0, 310, 649]]
        # The unselected legacy path in the actual renderer remains the independent oracle.
        expected_rooms = rooms.javascript_oracle(full, queries, ROOT / 'site/house.js')
        expected_summary = summary.javascript_oracle(full, queries, ROOT / 'site/house.js')
        fixture = {'full': full, 'files': files, 'catalog': catalog(),
                   'expected': [{'room': a, 'summary': b} for a, b in zip(expected_rooms, expected_summary)]}
        script = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const root=process.argv[1],input=JSON.parse(fs.readFileSync(process.argv[2])),nodes={};
function node(id){return nodes[id]??={id,textContent:'',value:'',setAttribute(){},addEventListener(){},focus(){document.activeElement=this;}};}
const document={getElementById:node,activeElement:node('event-number')};
const full=input.full,last=full.frames.length;
const project=seq=>({...full,version:1,frames:[full.frames[seq-1]],history:{current_only:true,total_frames:last,last_sequence:last}});
class Reader{constructor(){this.identity=null;this.listingBytes=5;this.listing={metadata:{bytes:3},portions:[{bytes:4}]};}
 cancel(){} async fetchListing(id){this.identity=id;}async visit(seq){return {identity:this.identity,projection:project(seq)};}}
const files=Object.fromEntries(Object.entries(input.files).map(([p,b])=>[p,Buffer.from(b,'base64')]));
const ctx=vm.createContext({document,console,Promise,TextEncoder,TextDecoder,Response,Blob,DecompressionStream,AbortSignal,AbortController,
 setTimeout,clearTimeout,crypto:require('crypto').webcrypto,
 fetch:async path=>files[path]?new Response(files[path]):new Response('',{status:404}),
 EmberhallHistoryCompanions:require(root+'/site/history-companions.js'),
 EmberhallHistoryNavigation:require(root+'/site/history-navigation.js'),EmberhallHistoryReader:{HistoryReader:Reader}});
// The loader must bind to this context's fetch, not Node's network fetch.
vm.runInContext(fs.readFileSync(root+'/site/history-companion-loader.js','utf8'),ctx);
const source=fs.readFileSync(root+'/site/house.js','utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
vm.runInContext(source.slice(0,-tail.length),ctx);Object.assign(ctx,{project,input,assert});
vm.runInContext(`(async()=>{
 refreshView=()=>{frame=data.frames[index];};observationTime=()=>frame.at;
 data=project(${last});frame=data.frames[0];catalog=input.catalog;
 boundedPresentCompanions=await prepareHistoryCompanions(publicationIdentity(data));
 boundedSelectedCompanions=boundedPresentCompanions;installBoundedNavigation(data);
 // An unchanged poll must reuse the verified indexes without cancelling a
 // different UI operation through another loader.load call.
 const savedLoad=boundedCompanionLoader.load;
 boundedCompanionLoader.load=()=>{throw Error('unchanged poll cancelled a load');};
 assert.equal(await prepareHistoryCompanions(publicationIdentity(data)),boundedPresentCompanions);
 boundedCompanionLoader.load=savedLoad;

 for(const [j,seq] of [1,311,650].entries()){
  assert.equal(await jumpToSequence(seq),true);assert.equal(data.frames.length,1);
  const actual={room:{tasks:workshopTasks(data.frames,frame,frame.at),titles:[taskTitleAt('t-0',Math.max(0,seq-2))]},
   summary:{activity:latelyEvents(6),growth:recentGrowth(data.frames,index,frame.at),catalog:completedCatalog()}};
  assert.deepEqual(JSON.parse(JSON.stringify(actual)),JSON.parse(JSON.stringify(input.expected[j])));
 }
 await jumpToSequence(311);const retained=data,answers=boundedSelectedCompanions,focus=document.activeElement;
 boundedReader.listing.metadata.bytes=EmberhallHistoryCompanionLoader.LIMITS.visit;
 assert.equal(await jumpToSequence(1),false);assert.equal(data,retained);assert.equal(frame.seq,311);
 assert.equal(boundedSelectedCompanions,answers);assert.equal(document.activeElement,focus);
 assert.match($('event-number-result').textContent,/budget/);
 boundedReader.listing.metadata.bytes=3;
 const originalFetch=fetch,newer={...project(650),journal_head:'unmatched-publication'};
 fetch=async path=>path==='current.json'?new Response(JSON.stringify(newer)):originalFetch(path);
 recoveryReady=true;controlsReady=true;
 assert.equal(await refresh(false),false);assert.equal(data,retained);assert.equal(frame.seq,311);
 assert.equal(boundedSelectedCompanions,answers);assert.equal(document.activeElement,focus);
 assert.equal(boundedNavigation.present.identity.journal_head,input.full.journal_head);
 fetch=originalFetch;assert.equal(await jumpToSequence(1),true);
})()`,ctx).catch(error=>{console.error(error);process.exitCode=1;});
"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'fixture.json'
            path.write_text(json.dumps(fixture))
            result = subprocess.run(['node', '-e', script, str(ROOT), str(path)],
                                    capture_output=True, text=True, timeout=25)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_bounded_ledger_keeps_finished_task_labels_and_exact_handoff_links(self):
        from tests.test_counting_work_trail import CountingWorkTrailTests
        CountingWorkTrailTests.run_js(self, r'''
data.frames=[frame];data.history={current_only:true,total_frames:20,last_sequence:20};index=0;
boundedNavigation={};
workshopTasks=()=>[{id:'build',title:'Historic completed wording',status:'done',state:'done',events:[],finishedSeq:2}];
countingState.page=1;draw();
assert.match(text(root),/Historic completed wording/);
assert(get('counting-finish-2'),'The verified old handoff should remain navigable');
''')

    def test_workshop_present_uses_newest_present_and_waits_for_success(self):
        from tests.test_event_navigation import EventNavigationTests
        EventNavigationTests.run_js(self, r'''
(async()=>{
 seed();data.frames=[{seq:10}];data.history={current_only:true,total_frames:50,last_sequence:50};
 frame=data.frames[0];index=0;current=false;
 const stop=Error('stop after the return control'),calls=[],focus=[];let action,release;
 workshopTasks=()=>[{id:'t',state:'unassigned'}];observationTime=()=>100;
 html=(tag,cls)=>{if(cls==='workshop-filters')throw stop;return get('draw-'+tag+cls);};
 workshopButton=(host,label,handler)=>{if(label==='Return to present')action=handler;return get('return');};
 workshopFocus=id=>focus.push(id);
 boundedNavigation={latest:async()=>{calls.push(80);await new Promise(resolve=>release=resolve);return {sequence:80};}};
 try{renderWorkshopTasks(get('content'));}catch(error){if(error!==stop)throw error;}
 assert.equal(typeof action,'function');action();
 assert.deepEqual(calls,[80]);assert.deepEqual(focus,[]);
 release();for(let i=0;i<8;i++)await Promise.resolve();assert.deepEqual(focus,['workshop-detail']);
})();
''')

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
 getAttribute(k){return this.attrs[k]??null;},removeAttribute(k){delete this.attrs[k];},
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
 prepareHistoryCompanions=async()=>({identity:publicationIdentity(data),values:{},transferBytes:100});
 boundedPresentCompanions=await prepareHistoryCompanions();boundedSelectedCompanions=boundedPresentCompanions;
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
 $('history').max=11;$('history').value=oldSequence;
 const publicationButton=$('history-publication-refresh');publicationButton.focus();
 const newest=projection(12);newest.history.total_frames=12;newest.history.last_sequence=12;newest.journal_head='newest';
 fetch=async()=>new Response(JSON.stringify(newest));recoveryReady=true;controlsReady=true;
 assert.equal(await refreshHistoryPublication(),true);assert.equal(data,selectedView);assert.equal(frame.seq,oldSequence);
 assert.equal(boundedNavigation.present.identity.last_sequence,12);
 assert.equal(Number($('history').max),12);assert.equal(Number($('history').value),oldSequence);
 assert.equal($('next').disabled,false);
 assert.equal(document.activeElement,publicationButton);
 const publicationResult=$('history-publication-result');
 const successfulCheckMessage=publicationResult.textContent;
 assert.equal(await jumpToSequence(11),true);assert.equal(frame.seq,11);
 await boundedVisit(()=>boundedNavigation.next());assert.equal(frame.seq,12);assert.equal(data.journal_head,'newest');
 // A deferred check must leave newer event feedback readable when it settles.
 const realRefresh=refresh;let finishCheck;
 refresh=()=>new Promise(resolve=>finishCheck=resolve);
 const check=refreshHistoryPublication();
 const pendingCheckMessage=publicationResult.textContent;
 assert.equal(publicationButton.getAttribute('aria-disabled'),'true');
 assert.equal(await refreshHistoryPublication(),false);
 assert.equal(await jumpToSequence(5),true);
 const eventResult=$('event-number-result');
 assert.match(eventResult.textContent,/Opened event 5/);
 finishCheck(false);
 assert.equal(await check,false);
 assert.match(eventResult.textContent,/Opened event 5/);
 assert.match(successfulCheckMessage,/Latest opens event 12/);
 assert.match(pendingCheckMessage,/Checking for a newer published record/);
 assert.match(publicationResult.textContent,/Could not check the publication/);
 assert.equal(publicationButton.getAttribute('aria-disabled'),null);
 refresh=realRefresh;
 // An unchanged publication does not cancel a later visitor's pending target.
 let done;pending.set(3,{promise:new Promise(r=>done=r)});const held=jumpToSequence(3);
 await Promise.resolve();const generation=boundedNavigation.generation;installBoundedNavigation(newest);
 assert.equal(boundedNavigation.generation,generation);done();await held;
 // A newer publication must also let an in-flight visit finish.
 await boundedVisit(()=>boundedNavigation.latest());
 let finishVisit;pending.set(7,{promise:new Promise(r=>finishVisit=r)});
 const visit=jumpToSequence(7);
 const nextPublication=projection(13);
 nextPublication.history.total_frames=13;nextPublication.history.last_sequence=13;
 nextPublication.journal_head='next-publication';
 fetch=async()=>new Response(JSON.stringify(nextPublication));
 const refreshed=await refresh(false);
 finishVisit();
 assert.equal(await visit,true,'the publication refresh cancelled the event visit');
 assert.equal(refreshed,false);assert.equal(frame.seq,7);
 assert.match($('event-number-result').textContent,/Opened event 7/);
 assert.equal(await refresh(false),true);
 assert.equal(frame.seq,7);assert.equal(data.journal_head,'newest');
 assert.equal(boundedNavigation.present.identity.last_sequence,13);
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
        large = {**index, 'tasks': [
            [0, 'long', {'title': 'Long closed task ' + 'x' * 4_000_000, 'seq': 1}], *index['tasks']]}
        large_listing, large_body = seal(large)
        self.assertGreater(large_listing['decoded_bytes'], 4_000_000)
        payload = {'full': full, 'index': index, 'cases': cases,
                   'expected': [query(index, *args) for args in cases],
                   'listing': listing, 'compressed': list(compressed),
                   'largeListing': large_listing, 'largeBody': list(large_body)}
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
 // The raised index budget does not raise the individual query budget.
 fetch=async path=>new Response(path==='changes.json'?JSON.stringify(fixture.largeListing):new Uint8Array(fixture.largeBody));
 assert.equal(await loadBoundedCatchup(get('load'),get('status')),true);
 assert.throws(()=>queryCatchupIndex(boundedCatchup,80,1),/smaller catch-up range/);
 // A stream exceeding its listed size is refused before JSON parsing.
 assert.equal(await boundedBytes(new Response(new Uint8Array(20)).body,10).then(()=>true,()=>false),false);
})()`,ctx);})().catch(e=>{console.error(e);process.exitCode=1;});
'''
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'catchup.json'
            path.write_text(json.dumps(payload))
            result = subprocess.run(['node', '-e', script, str(ROOT), str(path)], capture_output=True, text=True, timeout=25)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class CommittedHistoryActivationTests(HouseCase):
    def test_actual_page_publishes_complete_matching_history(self):
        import json
        from house import publish as publisher
        from house import history_companion_ranges as ranges
        from house import history_archive_index as archive, history_changes as changes
        from house import history_runs
        from house.home_work import git
        target = self.repo / 'site'
        target.mkdir()
        # Use the actual activation pair, not a synthetic requesting comment.
        source = ROOT / 'site'
        assets = ('index.html', 'house.js', 'house.css', 'history-companions.js',
                  'history-companion-loader.js', 'history-archive.js', 'dom-patch.js',
                  'hall-in-words.js')
        for asset in [*(source / name for name in assets), *source.glob('*-room.js')]:
            shutil.copyfile(asset, target / asset.name)
        renderer = target / 'house.js'
        renderer.write_bytes(renderer.read_bytes().replace(ranges.LISTING.encode(), b'legacy-companion-client'))
        git(self.repo, 'add', 'site')
        git(self.repo, '-c', 'commit.gpgsign=false', '-c', 'user.name=Test',
            '-c', 'user.email=test@local', 'commit', '-m', 'Legacy bounded page')
        previous = publisher.publish(self.record)
        old_files = {}
        for kind in ranges.KINDS:
            seal = json.loads(self.record.git('show', previous['commit'] + ':' + kind + '.json'))
            old_files[seal['path']] = self.record.git('show', previous['commit'] + ':' + seal['path'])
        shutil.copyfile(source / 'house.js', renderer)
        git(self.repo, 'add', 'site/house.js')
        git(self.repo, '-c', 'commit.gpgsign=false', '-c', 'user.name=Test',
            '-c', 'user.email=test@local', 'commit', '-m', 'Actual bounded page')
        from unittest.mock import patch
        committed_blob = publisher.committed_blob
        def previous_renderer(record, head, path, **kwargs):
            body = committed_blob(record, head, path, **kwargs)
            if path == 'site/house.js':
                return body.replace(b'historyContractVersion===3', b'no-new-contract')
            return body
        with patch.object(publisher, 'committed_blob', side_effect=previous_renderer):
            limited = publisher.publish(self.record)
        old_head = json.loads(self.record.git('show', limited['commit'] + ':head.json'))
        self.assertEqual(old_head['history_portions_version'], 2)

        result = publisher.publish(self.record)
        self.assertTrue(result['changed'])
        blob = lambda path: self.record.git('show', result['commit'] + ':' + path)
        head = json.loads(blob('head.json'))
        self.assertEqual(head.get('history_portions_version'), 3)
        self.assertEqual(head.get('history_archive_version'), 1)
        self.assertEqual(head.get('history_runs_version'), history_runs.VERSION)
        self.assertRegex(head['history_run_generation'], r'^[0-9a-f]{64}$')
        self.assertEqual(head['history_companions_version'], ranges.VERSION)
        listing = json.loads(blob('history-portions.json'))
        self.assertEqual(listing['version'], 3)
        current = json.loads(blob('current.json'))
        if current.get('gzip'):
            import gzip
            current = json.loads(gzip.decompress(blob(current['gzip'])))
        self.assertEqual(current['version'], 3)
        self.assertEqual(current['history']['run_generation'], listing['run_generation'])
        self.assertEqual(current['history']['run_directory_version'], 1)
        identity = listing['identity']
        run_directory = history_runs.directory_path(identity, listing['run_generation'])
        actual = history_runs.validate_directory(blob(run_directory), identity)
        self.assertEqual(actual['generation'], listing['run_generation'])
        self.assertEqual(identity['journal_head'], head['journal_head'])
        self.assertEqual(identity['source_head'], head['source_head'])
        directory = json.loads(blob(ranges.LISTING))
        first = 1
        for last, *seals in ranges.validate_index(directory, identity):
            for kind, descriptor in zip(ranges.KINDS, seals):
                seal = ranges.seal_listing(kind, descriptor, identity)
                ranges.open_range(kind, seal, blob(seal['path']), identity, first, last)
            first = last + 1
        for kind, descriptor in zip(ranges.KINDS, directory['ranges'][-1][1:]):
            self.assertEqual(json.loads(blob(kind + '.json')), ranges.seal_listing(kind, descriptor, identity))
        for path, expected in old_files.items():
            self.assertEqual(blob(path), expected)
        seal = json.loads(blob('changes.json'))
        changes.open_index(seal, blob(seal['path']), identity['journal_head'], identity['source_head'])
        archive.validate_listing(json.loads(blob('archive.json')), identity)
        self.assertEqual(blob('house.js'), (ROOT / 'site/house.js').read_bytes())
        source_page = (ROOT / 'site/index.html').read_bytes()
        marker = b'<!-- portrait-hall-link -->'
        self.assertEqual(source_page.count(marker), 1)
        self.assertEqual(blob('index.html'), source_page.replace(
            marker, b'<a href="portraits/index.html">Portrait Hall</a>', 1))
        self.assertFalse(publisher.publish(self.record)['changed'])
        from unittest.mock import patch
        with patch.object(history_runs, 'source_generation', return_value='e' * 64):
            replacement = publisher.publish(self.record)
            self.assertTrue(replacement['changed'])
            self.assertEqual(json.loads(self.record.git('show', replacement['commit'] + ':head.json'))
                             ['history_run_generation'], 'e' * 64)
            self.assertFalse(publisher.publish(self.record)['changed'])
        self.task()
        appended = publisher.publish(self.record)
        self.assertEqual(self.record.git('show', appended['commit'] + ':' + run_directory), blob(run_directory))
        retained = json.loads(self.record.git('show', appended['commit'] + ':' + publisher.HISTORY_COMPANION_MANIFEST))
        self.assertIn(directory, [entry.get('ranges') for entry in retained])
        for kind, descriptor in zip(ranges.KINDS, directory['ranges'][0][1:]):
            path = ranges.seal_listing(kind, descriptor, identity)['path']
            self.assertEqual(self.record.git('show', appended['commit'] + ':' + path), blob(path))


def prepare_native_fixture(portions, changes, destination, missing_middle=False, companions=None, archive=None, memory_only=False):
    """Copy a retained public prefix into a disposable, offline native trial.

    No journal access, exporter activation, network requests or new dependencies.
    The fixture uses the actual page activation and installed-equivalent public data.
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
    # This history-only fixture has no journal-derived work-outcomes report.
    # The normal validator must display it as unavailable, never invented counts.
    write('craft.json', b'{"fixture_unavailable":true}')
    write('head.json', json.dumps({'journal_head': identity['journal_head'], 'source_head': identity['source_head'],
                                 'seq': last, 'history_portions_version': 1}).encode())
    change_listing_bytes = (changes / 'changes.json').read_bytes()
    change_listing = json.loads(change_listing_bytes)
    companion = (changes / change_listing['path']).read_bytes()
    open_index(change_listing, companion, identity['journal_head'], identity['source_head'])
    write('changes.json', change_listing_bytes)
    write(change_listing['path'], companion)
    if companions is None:
        raise ValueError('The connected renderer requires matching room and summary companions')
    from house import history_room_index as rooms, history_summary_index as summaries
    for kind, module in [('rooms', rooms), ('summary', summaries)]:
        seal_bytes = (companions / (kind + '.json')).read_bytes()
        seal = json.loads(seal_bytes)
        sealed = (companions / seal['path']).read_bytes()
        if kind == 'rooms':
            module.open_index(seal, sealed, identity['journal_head'], identity['source_head'], identity['house_id'])
        else:
            module.open_index(seal, sealed, identity)
        write(kind + '.json', seal_bytes)
        write(seal['path'], sealed)
    if archive is not None:
        from house import history_archive_index as archive_api
        listing_body = (archive / 'archive.json').read_bytes()
        archive_listing = archive_api.validate_listing(json.loads(listing_body), identity)
        write('archive.json', listing_body)
        for entry in archive_listing['lessons']:
            name = f'history/archive-{entry[1]}.json.gz'
            sealed = (archive / name).read_bytes()
            archive_api.open_trail(archive_listing, entry[0], sealed, identity)
            write(name, sealed)
    for name in ('house.js', 'house.css', 'projects.json'):
        write(name, (ROOT / 'site' / name).read_bytes())
    source_hash = hashlib.sha256((destination / 'house.js').read_bytes()).hexdigest()
    probe = NATIVE_PROBE.replace('__SOURCE_SHA__', source_hash).replace('__SEQUENCES__', json.dumps(sequences))
    page = (ROOT / 'site/index.html').read_text()
    if memory_only:
        page = page.replace('<head>', '<head><script>globalThis.EmberhallHistoryMemoryOnly=true;</script>')
    write('index.html', page.replace('</body>', probe + NATIVE_RETRY_PROBE.replace('__MIDDLE__', str(sequences[1])) + '</body>').encode())
    write('steps-retry.json', json.dumps([{'wait': 2000}, {'wait': 1500}, {'click': '#trial-failure'}, {'wait': 2000}, {'wait': 2000}, {'wait': 1000}]).encode())
    steps = [{'wait': 2000}, {'click': '#trial-run'}] + [{'wait': 2000}] * 4 + [{'wait': 1000}]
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
 const probe=document.createElement('pre');probe.id='trial-measurement';probe.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;max-width:100%;';document.body.append(probe);
 const report={sourceSHA:'__SOURCE_SHA__',samples:[],peakHeap:0,room:null};
 const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 const sample=()=>({event:frame.seq,current,frames:data.frames.length,identity:[data.journal_head,data.source_head],heap:performance.memory?.usedJSHeapSize,cache:boundedReader?.stats(),companions:boundedSelectedCompanions?.transferBytes,
   tasks:workshopTasks(data.frames,frame,observationTime()).length,activity:latelyEvents(6).length,
   growth:recentGrowth(data.frames,index,observationTime()).length,gallery:completedCatalog().length});
 const draw=()=>{report.requests=performance.getEntriesByType('resource').filter(e=>/history-portions/.test(e.name)).map(e=>({path:e.name.split('/').at(-1),bytes:e.encodedBodySize,transfer:e.transferSize}));probe.textContent='NATIVE TRIAL '+JSON.stringify(report);};
 setInterval(()=>{report.peakHeap=Math.max(report.peakHeap,performance.memory?.usedJSHeapSize||0);},50);
 button.addEventListener('click',async()=>{
  try {
   if(typeof frame==='undefined'||!frame)throw Error('snapshot not ready');
   const start=performance.now();
   for(let i=0;i<20;i++){
    const sequence=__SEQUENCES__[i%5];
    if(!await jumpToSequence(sequence))throw Error('visit failed '+sequence);
    await wait(50);report.samples.push(sample());draw();
   }
   if(globalThis.EmberhallHistoryMemoryOnly){
    await wait(600);report.samples.push(sample());report.seconds=(performance.now()-start)/1000;report.done=true;draw();return;
   }
   report.phase='returning to Latest';draw();await boundedVisit(()=>boundedNavigation.latest());choose('hearth');report.phase='opening Hearth message';draw();
   const origin=frame.seq,link=[...document.querySelectorAll('[id^="hearth-visit-"]')].find(item=>item.id!==`hearth-visit-${origin}`);
   if(!link)throw Error('room link missing');const reading=link.closest('details.room-reading');if(reading&&!reading.open){reading.querySelector('summary').click();await wait(100);}link.focus();link.click();
   for(let i=0;i<60&&frame.seq===origin;i++)await wait(50);
   report.phase='returning from Hearth';draw();const visited=frame.seq,back=document.getElementById('hearth-return');
   if(!back)throw Error('room return missing');back.click();
   for(let i=0;i<60&&frame.seq!==origin;i++)await wait(50);
   await wait(600);report.room={origin,visited,returned:frame.seq,selected,focus:document.activeElement?.id,target:link.id};if(frame.seq!==origin||document.activeElement?.id!==link.id)throw Error('room origin or focus was not restored');
   report.phase='loading catch-up';draw();choose('parlor');await loadBoundedCatchup(document.getElementById('catchup-load'),document.getElementById('catchup-load-status'));await wait(600);report.catchup={loaded:Boolean(catchupForMoment()),answer:catchupForMoment()?queryCatchupIndex(catchupForMoment(),frame.seq,null):null};report.samples.push(sample());report.seconds=(performance.now()-start)/1000;report.done=true;draw();
  }catch(error){report.error=error.message;draw();}
 });
});
</script>
'''


NATIVE_RETRY_PROBE = r'''
<script>
window.addEventListener('DOMContentLoaded',()=>{
 const button=document.createElement('button');button.id='trial-failure';button.textContent='Try a failed visit and retry';document.body.prepend(button);
 const output=document.createElement('pre');output.id='trial-failure-result';output.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;max-width:100%';document.body.append(output);
 button.onclick=async()=>{
  const report={};let fetcher;
  try {
   if(!await jumpToSequence(1))throw Error('First event did not load');
   const prior=data,answers=boundedSelectedCompanions,input=document.getElementById('event-number');input.focus();
   const sequence=__MIDDLE__,entry=boundedReader.listing.portions.find(e=>e.first<=sequence&&e.last>=sequence);
   fetcher=boundedReader.fetchImpl;let refused=false;
   boundedReader.fetchImpl=async(path,options)=>{if(path===entry.path&&!refused){refused=true;return new Response('',{status:404});}return fetcher(path,options);};
   const opened=await jumpToSequence(sequence);
   report.failure={opened,refused,sequence:frame.seq,sameData:data===prior,sameAnswers:boundedSelectedCompanions===answers,sameFocus:document.activeElement===input,message:document.getElementById('event-number-result').textContent};
   if(opened||!refused||data!==prior||frame.seq!==1||boundedSelectedCompanions!==answers||document.activeElement!==input)throw Error('Failure changed the visible selection');
   report.retry=await jumpToSequence(sequence);report.retriedSequence=frame.seq;
   if(!report.retry||frame.seq!==sequence)throw Error('Retry did not open exact middle');
   boundedReader.fetchImpl=fetcher;
   await boundedVisit(()=>boundedNavigation.latest());report.latest=frame.seq;
   choose('workshop');report.workshopTasks=workshopTasks(data.frames,frame,observationTime()).length;
   report.done=true;
  }catch(error){report.error=error.message;}
  finally{if(fetcher)boundedReader.fetchImpl=fetcher;output.textContent='FAILURE RETRY '+JSON.stringify(report);}
 };
});
</script>
'''


def prepare_native_hearth_trial(destination):
    """Check one native room trip separately from the longer memory stress run."""
    import json
    page = destination / 'index.html'
    probe = r'''<script>
window.addEventListener('DOMContentLoaded',()=>{
 const button=document.createElement('button');button.id='trial-hearth';button.textContent='Try Hearth visit and return';document.body.prepend(button);
 const output=document.createElement('pre');output.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;max-width:100%';document.body.append(output);
 const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 const until=async check=>{for(let i=0;i<80&&!check();i++)await wait(50);if(!check())throw Error('Room navigation did not finish');};
 button.onclick=async()=>{
  const report={};
  try{
   const origin=frame.seq;choose('hearth');
   const link=[...document.querySelectorAll('[id^="hearth-visit-"]')].find(item=>item.id!==`hearth-visit-${origin}`);if(!link)throw Error('Message link missing');
   const disclosure=link.closest('details.room-reading');if(disclosure&&!disclosure.open){disclosure.querySelector('summary').click();await wait(100);}
   report.origin=origin;report.target=link.id;link.focus();link.click();await until(()=>frame.seq!==origin);
   report.visited=frame.seq;report.frames=data.frames.length;
   const back=document.getElementById('hearth-return');if(!back)throw Error('Return control missing');back.click();await until(()=>frame.seq===origin);
   await wait(600);report.returned=frame.seq;report.focus=document.activeElement?.id;report.heap=performance.memory?.usedJSHeapSize;
   if(report.focus!==report.target)throw Error('Keyboard place was not restored');report.done=true;
  }catch(error){report.error=error.message;}
  output.textContent='HEARTH TRIAL '+JSON.stringify(report);
 };
});
</script>'''
    page.write_text(page.read_text().replace('</body>', probe+'</body>'))
    (destination / 'steps-hearth.json').write_text(json.dumps([
        {'wait': 2000}, {'wait': 1500}, {'click': '#trial-hearth'},
        *[{'wait': 2000}] * 4]))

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
        parser.add_argument('--companions', type=Path, required=True)
        parser.add_argument('--archive', type=Path)
        parser.add_argument('--memory-only', action='store_true')
        args = parser.parse_args()
        prepare_native_fixture(args.portions, args.changes, args.output, args.missing_middle, args.companions, args.archive, args.memory_only)
    else:
        unittest.main()
