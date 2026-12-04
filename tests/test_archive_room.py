"""Exercise the separated Archive room asset, host isolation, and publisher delivery."""
from pathlib import Path
import shutil
import subprocess
import unittest

from house.home_work import git
from house.publish import BRANCH, publish
from tests.support import HouseCase

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
  constructor(tag){this.tag=tag;this.dataset={};this.style={};this.children=[];this.listeners={};this.attrs={};this.textContent='';this.isConnected=true;}
  contains(node){return all(this).includes(node);}
  appendChild(node){this.children.push(node);return node;}
  replaceChildren(...nodes){this.children=[...nodes];}
  setAttribute(k,v){this.attrs[k]=v;}
  addEventListener(k,fn){this.listeners[k]=fn;}
  focus(){document.activeElement=this;}
  setSelectionRange(start,end,direction){Object.assign(this,{selectionStart:start,selectionEnd:end,selectionDirection:direction});}
  scrollIntoView(){this.scrolled=true;}
}
const all=n=>[n,...n.children.flatMap(all)];
const text=n=>[n.textContent,...n.children.map(text)].filter(Boolean).join(' ');
const root=new Element('div'),nodes={};
let activeView='house-view';
const document={
  body:new Element('body'),
  activeElement:null,
  createElement:tag=>new Element(tag),
  querySelector:sel=>sel==='.page-view:not([hidden])'?(activeView?{id:activeView}:null):root,
  getElementById:id=>all(root).find(n=>n.id===id)||nodes[id]||null,
};
const ctx=vm.createContext({assert,document,URL,AbortSignal,console,Intl,Date,Math,process,root,all,text,nodes,Element,
  setActiveView:id=>{activeView=id;}});
const archiveAssetPath=require('node:path').join(require('node:path').dirname(process.argv[1]),'archive-room.js');
if(fs.existsSync(archiveAssetPath))vm.runInContext(fs.readFileSync(archiveAssetPath,'utf8'),ctx);
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));
vm.runInContext(source.slice(0,-tail.length),ctx);
vm.runInContext(`
const get=id=>document.getElementById(id);
const lesson=(id,key,status='observed',reviews=0,author='Fern',claim='Keep the record.')=>({id,key,status,reviews,author,claim});
const rooms=[
  {id:'archive',name:'The Archive',status:'open',floor:0},
  {id:'workshop',name:'The Workshop',status:'open',floor:0},
  {id:'gallery',name:'The Gallery',status:'open',floor:1},
  {id:'hearth',name:'The Hearth',status:'open',floor:0},
];
frame={seq:90,rooms,residents:[],tasks:[],scars:[],archive:[
  lesson(10,'keep-records','observed',1,'Alder','Keep each receipt.'),
  lesson(11,'check-bounds','contested',1,'Bay','Check bounds before saving.'),
]};
data={house_id:'h',journal_head:'j',source_head:'s',frames:[frame],scars:{}};
current=true;selected='archive';
const show=()=>{root.replaceChildren();renderLessons(root);};
`,ctx);
'''


@unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
class ArchiveRoomTests(unittest.TestCase):
    def run_renderer(self, checks):
        result = subprocess.run(
            ["node", "-e", HARNESS + "\nctx.EmberhallHistoryArchive=require(process.argv[2]);\nvm.runInContext(" + repr(checks) + ",ctx);",
             str(ROOT / "site/house.js"), str(ROOT / "site/history-archive.js")],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_separate_archive_asset_mounts_behind_host_and_keeps_search_compare_trail(self):
        self.run_renderer(r'''
assert.equal(globalThis.EmberhallArchiveRoom?.version,1);
assert.equal(typeof globalThis.EmberhallArchiveRoom?.render,'function');
const before=JSON.stringify(frame);
show();
assert.equal(mountedRoom?.room,'archive');
assert.equal(mountedRoom?.topic,'archive');
assert.equal(mountedRoom?.asset,globalThis.EmberhallArchiveRoom);
assert.equal(mountedRoom?.slot?.className,'room-asset');
assert.equal(mountedRoom?.slot?.tabIndex,-1);
get('archive-search').value='receipt';
get('archive-search').listeners.input();
assert.match(text(get('archive-results')),/^1 of 2 lessons/);
get('archive-follow-10').listeners.click();
assert.equal(get('archive-trail').hidden,false);
assert.match(text(get('archive-trail')),/First available view · event 90/);
assert.equal(JSON.stringify(frame),before);
''')

    def test_search_preserves_the_pending_lesson_history_and_retry(self):
        self.run_renderer(r'''
(async()=>{
data.history={current_only:true,total_frames:90,last_sequence:90};
boundedNavigation={};
let rejectLoad;
boundedArchiveLoader={current:null,load:()=>new Promise((_resolve,reject)=>{rejectLoad=reject;})};
show();
get('archive-follow-10').listeners.click();
const load=get('archive-history-load');
const pending=load.listeners.click();
const search=get('archive-search');
search.value='bounds';
search.listeners.input();
assert.match(text(get('archive-results')),/^1 of 2 lessons/);
assert.equal(get('archive-history-load')===load,true,'Search replaced the pending history button');
assert.equal(load.disabled,true);
assert.match(text(get('archive-trail')),/Loading earlier lesson changes/);
rejectLoad(new Error('fixture unavailable'));
await pending;
assert.match(text(get('archive-trail')),/fixture unavailable/);
assert.equal(load.disabled,false);
get('archive-follow-11').listeners.click();
assert.match(text(get('archive-trail')),/How check bounds changed/);
get('archive-trail-close').listeners.click();
assert.equal(get('archive-trail').hidden,true);
})().catch(error=>{console.error(error);process.exitCode=1;});
''')

    def test_following_the_open_lesson_keeps_its_pending_history_and_retry(self):
        self.run_renderer(r'''
(async()=>{
data.history={current_only:true,total_frames:90,last_sequence:90};
boundedNavigation={};
let rejectLoad;
boundedArchiveLoader={current:null,load:()=>new Promise((_resolve,reject)=>{rejectLoad=reject;})};
show();
const follow=get('archive-follow-10');
follow.listeners.click();
const load=get('archive-history-load');
const pending=load.listeners.click();
follow.listeners.click();
assert.match(text(get('archive-trail')),/Loading earlier lesson changes/);
assert.equal(get('archive-history-load'),load);
assert.equal(load.disabled,true);
assert.equal(document.activeElement,get('archive-trail'));
rejectLoad(new Error('fixture unavailable'));
await pending;
follow.listeners.click();
assert.match(text(get('archive-trail')),/fixture unavailable/);
assert.equal(load.disabled,false);
get('archive-trail-close').listeners.click();
follow.listeners.click();
assert.notEqual(get('archive-history-load'),load);
assert.doesNotMatch(text(get('archive-trail')),/fixture unavailable/);
get('archive-follow-11').listeners.click();
assert.match(text(get('archive-trail')),/How check bounds changed/);
})().catch(error=>{console.error(error);process.exitCode=1;});
''')

    def test_following_the_open_lesson_keeps_its_older_page(self):
        self.run_renderer(r'''
const versions=Array.from({length:6},(_,i)=>({...frame,seq:85+i,
  archive:[lesson(10,'keep-records','observed',1,'Alder',`Claim ${i}`),frame.archive[1]]}));
frame=versions.at(-1);
data.frames=versions;
show();
get('archive-follow-10').listeners.click();
get('archive-trail-older').listeners.click();
assert.match(text(get('archive-trail')),/5–6 of 6 changed views/);
get('archive-follow-10').listeners.click();
assert.match(text(get('archive-trail')),/5–6 of 6 changed views/);
get('archive-follow-11').listeners.click();
assert.equal(archiveState.trailPage,0);
''')

    def test_bounded_arrival_repaints_slot_in_place_and_ignores_stale_or_hidden(self):
        self.run_renderer(r'''
(async()=>{
data={house_id:'h',journal_head:'j',source_head:'s',frames:[frame],scars:{},
  history:{current_only:true,total_frames:90,last_sequence:90}};
boundedNavigation={};
archiveState.trailId=10;archiveState.query='receipt';
show();
const initialSlot=mountedRoom.slot;
let wholeRefreshes=0;
refreshView=()=>{wholeRefreshes++;};
let resolveLoad;
boundedArchiveLoader={current:null,load:()=>new Promise(resolve=>{resolveLoad=resolve;})};
const load=get('archive-history-load');
Object.defineProperty(load,'disabled',{configurable:true,get(){return this.blocked||false;},
  set(v){this.blocked=v;if(v&&document.activeElement===this)document.activeElement=document.body;}});
load.focus();
const pending=load.listeners.click();
boundedArchiveLoader.current={identity:{house_id:'h',journal_head:'j',source_head:'s'},
  trail:{lesson_id:10,last_sequence:90,rows:[[10,frame.archive[0]]]}};
resolveLoad();
await pending;
assert.equal(wholeRefreshes,0,'Bounded archive arrival must repaint only the mounted room slot');
assert.equal(mountedRoom.slot,initialSlot);
assert.equal(get('archive-history-load'),null);
assert.match(text(get('archive-trail')),/First available view · event 10/);
assert.equal(document.activeElement,get('archive-trail'));
assert.equal(archiveState.query,'receipt');

// Obsolete or hidden updates must not repaint or steal focus.
let paints=0;
const orig=globalThis.EmberhallArchiveRoom;
mountedRoom.asset={version:1,render(...args){paints++;return orig.render(...args);}};
const search=get('archive-search');search.focus();
setActiveView('gallery-view');
assert.equal(updateMountedRoom('archive'),false);
assert.equal(paints,0);assert.equal(document.activeElement,search);
setActiveView('house-view');
selected='workshop';
assert.equal(updateMountedRoom('archive'),false);
assert.equal(paints,0);
selected='archive';
mountedRoom.slot.isConnected=false;
assert.equal(updateMountedRoom('archive'),false);
assert.equal(paints,0);
mountedRoom.slot.isConnected=true;
frame={...frame,seq:91};
assert.equal(updateMountedRoom('archive'),false);
assert.equal(paints,0);
})().catch(error=>{console.error(error);process.exitCode=1;});
''')

    def test_bounded_arrival_preserves_search_selection_while_editing(self):
        self.run_renderer(r'''
(async()=>{
boundedNavigation={};
data.history={current_only:true,total_frames:90,last_sequence:90};
archiveState.trailId=10;
show();
let resolveLoad;
boundedArchiveLoader={current:null,load:()=>new Promise(resolve=>{resolveLoad=resolve;})};
const load=get('archive-history-load');
load.focus();
const pending=load.listeners.click();
const search=get('archive-search');
search.focus();
search.value='receipt';
search.listeners.input();
search.setSelectionRange(2,5,'backward');
boundedArchiveLoader.current={identity:{house_id:'h',journal_head:'j',source_head:'s'},
  trail:{lesson_id:10,last_sequence:90,rows:[[10,frame.archive[0]]]}};
resolveLoad();
await pending;
const replacement=get('archive-search');
assert.notEqual(replacement,search);
assert.equal(document.activeElement,replacement);
assert.equal(replacement.value,'receipt');
assert.deepEqual([replacement.selectionStart,replacement.selectionEnd,replacement.selectionDirection],[2,5,'backward']);
assert.match(text(get('archive-trail')),/First available view · event 10/);
})().catch(error=>{console.error(error);process.exitCode=1;});
''')

    def test_missing_incompatible_and_throwing_archive_asset_stays_local_and_leaves_workshop_usable(self):
        self.run_renderer(r'''
const content=new Element('div');
for(const id of ['room-kicker','room-title','room-description','room-context'])nodes[id]=new Element('div');
nodes['room-content']=content;
const asset=globalThis.EmberhallArchiveRoom;
const passages=()=>all(content).filter(node=>node.className==='room-passages')
  .flatMap(nav=>all(nav).filter(node=>node.tag==='a').map(node=>node.href)).join(',');
for(const broken of [
  undefined,
  {version:2,render(){assert.fail('Incompatible asset must never run');}},
  {version:1,render(stage,services){services.html('p','','Partial archive output',stage);throw Error('Archive failed');}},
]){
  globalThis.EmberhallArchiveRoom=broken;
  selected='archive';roomPanel();
  assert.match(text(content),/This room’s display is unavailable/);
  assert.equal(passages(),'#room/workshop,#room/gallery,#room/hearth');
  assert.doesNotMatch(text(content),/Partial archive output|Find a lesson/);
  selected='workshop';roomPanel();
  assert.doesNotMatch(text(content),/This room’s display is unavailable/);
  assert.equal(mountedRoom,null);
}
globalThis.EmberhallArchiveRoom=asset;
selected='archive';roomPanel();
assert.match(text(content),/Find a lesson/);
assert.doesNotMatch(text(content),/This room’s display is unavailable/);
''')

    def test_failed_bounded_update_replaces_display_and_keeps_focus_local(self):
        self.run_renderer(r'''
(async()=>{
data={house_id:'h',journal_head:'j',source_head:'s',frames:[frame],scars:{},
  history:{current_only:true,total_frames:90,last_sequence:90}};
boundedNavigation={};
archiveState.trailId=10;
const asset=globalThis.EmberhallArchiveRoom;
globalThis.EmberhallArchiveRoom={...asset,render(stage,services,moment){
  asset.render(stage,services,moment);
  if(services.hasArchiveTrail(10))throw Error('Archive failed during update');
}};
show();
assert(get('archive-history-load'));
boundedArchiveLoader={current:null,load:async()=>{
  boundedArchiveLoader.current={identity:{house_id:'h',journal_head:'j',source_head:'s'},
    trail:{lesson_id:10,last_sequence:90,rows:[[10,frame.archive[0]]]}};
}};
const load=get('archive-history-load');load.focus();
await load.listeners.click();
assert.match(text(root),/This room’s display is unavailable/);
assert(all(root).some(node=>node.tag==='a'&&node.href==='#room/workshop'));
assert.doesNotMatch(text(root),/Find a lesson|First available view/);
assert.equal(document.activeElement,mountedRoom.slot);
})().catch(error=>{console.error(error);process.exitCode=1;});
''')


class ArchiveRoomPublicationTests(HouseCase):
    def test_room_assets_publish_committed_bytes_for_gallery_archive_and_future_rooms(self):
        site = self.repo / "site"
        site.mkdir()
        (site / "index.html").write_text(
            '<script src="gallery-room.js?v=1" defer></script>\n'
            '<script src="archive-room.js?v=1" defer></script>\n'
            '<script src="workshop-room.js?v=1" defer></script>\n'
        )
        (site / "house.js").touch()
        (site / "house.css").touch()
        gallery_bytes = (ROOT / "site/gallery-room.js").read_bytes()
        archive_bytes = (ROOT / "site/archive-room.js").read_bytes()
        workshop_bytes = b"// Committed third room fixture\n"
        (site / "gallery-room.js").write_bytes(gallery_bytes)
        (site / "archive-room.js").write_bytes(archive_bytes)
        (site / "workshop-room.js").write_bytes(workshop_bytes)
        (site / "unreferenced-room.js").write_bytes(b"// Must not publish\n")
        self.commit_fixture()
        (site / "archive-room.js").write_text("Private uncommitted draft")
        (site / "workshop-room.js").write_text("Private third room draft")

        publish(self.record)

        published = set(self.record.git("ls-tree", "--name-only", BRANCH).decode().splitlines())
        self.assertIn("gallery-room.js", published)
        self.assertIn("archive-room.js", published)
        self.assertIn("workshop-room.js", published)
        self.assertNotIn("unreferenced-room.js", published)
        self.assertEqual(self.record.git("show", BRANCH + ":gallery-room.js"), gallery_bytes)
        self.assertEqual(self.record.git("show", BRANCH + ":archive-room.js"), archive_bytes)
        self.assertEqual(self.record.git("show", BRANCH + ":workshop-room.js"), workshop_bytes)

    def commit_fixture(self):
        git(self.repo, "add", "site")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test",
            "-c", "user.email=test@local", "commit", "-m", "Archive room publication fixture")


if __name__ == "__main__":
    unittest.main()
