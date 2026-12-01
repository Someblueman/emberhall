"""Exercise the Gallery room's actual cards, browsing, and dated availability."""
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
 constructor(tag){this.tag=tag;this.dataset={};this.children=[];this.listeners={};this.attrs={};this.textContent='';}
 contains(n){return all(this).includes(n);}
 appendChild(n){this.children.push(n);return n;} replaceChildren(...children){this.children=children;}
 setAttribute(k,v){this.attrs[k]=v;} addEventListener(k,fn){this.listeners[k]=fn;}
 focus(){document.activeElement=this;} scrollIntoView(){this.scrolled=true;}
}
const all=n=>[n,...n.children.flatMap(all)],text=n=>[n.textContent,...n.children.map(text)].join(' ');
const root=new Element('div'),nodes={};
const document={createElement:t=>new Element(t),activeElement:null,querySelector:()=>root,
 getElementById:id=>all(root).find(n=>n.id===id)||nodes[id]||null};
const manifest=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const ctx=vm.createContext({assert,document,URL,AbortSignal,root,all,text,nodes,Element,manifest});
vm.runInContext(fs.readFileSync(require('node:path').join(require('node:path').dirname(process.argv[1]),'gallery-room.js'),'utf8'),ctx);
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),ctx);
vm.runInContext(`
catalog=manifest.projects;current=true;
frame={seq:90,rooms:[{id:'gallery',name:'The Gallery',status:'open'}],residents:[],tasks:[],scars:[],
 shelf:{projects:manifest.projects.map(p=>({idea:p.id,status:'done'}))}};
const get=id=>document.getElementById(id),show=()=>{root.replaceChildren();renderGalleryRoom(root);};
const images=()=>all(root).filter(n=>n.tag==='img');
`,ctx);
'''


@unittest.skipUnless(shutil.which('node'), 'Node executes the renderer')
class GalleryRoomTests(unittest.TestCase):
    def run_renderer(self, checks):
        result = subprocess.run(
            ['node', '-e', HARNESS + '\nvm.runInContext(' + repr(checks) + ',ctx);',
             str(ROOT / 'site/house.js'), str(ROOT / 'site/projects.json')],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_real_preview_direct_action_and_bounded_browsing(self):
        self.run_renderer(r'''
const before=JSON.stringify(frame);show();
assert.equal(all(root).filter(n=>n.tag==='article').length,1);
assert.equal(images().length,1);assert.match(images()[0].src,/tessera-loom/);
assert.match(images()[0].alt,/Blue quarter-circle arcs/);
assert.equal(all(root).find(n=>n.className==='creation-action').href,'projects/tessera-loom/index.html');
assert(get('gallery-room-previous').disabled);
const titles=[];
while(true){
 titles.push(text(get('gallery-room-position')));
 if(get('gallery-room-next').disabled)break;
 get('gallery-room-next').listeners.click();
 assert.equal(document.activeElement,get('gallery-room-display'));
 assert(get('gallery-room-display').scrolled);
}
assert(titles.length>=7);assert(titles.some(t=>/Night Ferry/.test(t)));
assert(!titles.some(t=>/Sow Ledger|Assay|Blackout/.test(t)));
assert.equal(new Set(titles).size,titles.length);
get('gallery-room-previous').listeners.click();assert(!get('gallery-room-next').disabled);
assert.equal(get('gallery-room-next').attrs['aria-controls'],'gallery-room-display');
assert.equal(get('gallery-room-position').attrs.role,'status');
assert.equal(JSON.stringify(frame),before);
''')

    def test_history_limits_entries_and_hides_present_output(self):
        self.run_renderer(r'''
show();get('gallery-room-next').listeners.click();
const chosen=galleryRoomChoice;show();assert.equal(galleryRoomChoice,chosen);
current=false;frame.shelf.projects=[{idea:'tessera-loom',status:'done'},{idea:'night-ferry',status:'active'}];show();
assert.equal(galleryRoomChoice,'tessera-loom');assert.equal(images().length,0);
assert.match(text(root),/Pictures are hidden; links open current published versions/);
assert(!all(root).some(n=>n.className==='creation-action'&&/Night Ferry/.test(n.textContent)));
assert(get('gallery-room-next').disabled);
frame.shelf.projects=[];show();assert.match(text(root),/No browser creations were completed/);
assert.equal(all(root).filter(n=>n.className==='creation-action').length,0);
''')

    def test_unavailable_manifest_refresh_and_safe_output(self):
        self.run_renderer(r'''
catalog=null;show();assert.match(text(root),/Creation links are unavailable/);
assert.equal(all(root).find(n=>n.tag==='a').href,'#gallery-view');
catalog=manifest.projects;show();assert.equal(images().length,1);
catalog=[{...catalog[0],title:'<img src=x>',summary:'<script>evil()</script>',files:[]}];show();
assert.match(text(root),/<img src=x>/);assert.match(text(root),/<script>evil/);
assert.equal(images().length,0);assert(!all(root).some(n=>n.tag==='script'));
catalog[0].href='javascript:evil()';show();
assert.equal(all(root).filter(n=>n.className==='creation-action').length,0);
''')

    def test_refresh_retains_the_selected_creation_and_keyboard_focus(self):
        self.run_renderer(r'''
show();get('gallery-room-next').listeners.click();
const chosen=galleryRoomChoice;get('gallery-room-next').focus();
roomPanel=show;lighting=accounts=drawHouse=renderViewContext=renderCollection=renderRecentGrowth=renderLately=()=>{};
refreshView();assert.equal(galleryRoomChoice,chosen);
assert.equal(document.activeElement,get('gallery-room-next'));
get('gallery-room-previous').listeners.click();
refreshView();assert.equal(document.activeElement,get('gallery-room-display'));
''')

    def test_room_content_only_appears_when_open(self):
        self.run_renderer(r'''
for(const id of ['room-content','room-kicker','room-title','room-description','room-context'])nodes[id]=new Element('div');
selected='gallery';roomPanel();assert.match(text(nodes['room-content']),/Take something off the shelf/);
for(const status of ['construction','closed']){
 frame.rooms[0].status=status;roomPanel();
 assert.doesNotMatch(text(nodes['room-content']),/Take something off the shelf|Play Night Ferry/);
}
''')

    def test_leaving_the_room_route_dismisses_the_open_exhibit(self):
        self.run_renderer(r'''
selected='gallery';show();
document.body=root;
globalThis.window={scrollY:0,scrollTo(){}};

document.querySelectorAll=()=>[];
const accountsView=nodes['accounts-view']=new Element('section');
renderAuxiliaryViews=()=>{};
const opener=get('gallery-room-invite-tessera-loom');
Element.prototype.showModal=function(){this.open=true;};
Element.prototype.close=function(){this.open=false;this.listeners.close();};
Element.prototype.remove=function(){root.children=root.children.filter(node=>node!==this);};
opener.listeners.click();
const dialog=get('room-creation');
assert(dialog.open);
reconcileRoomCreation();
assert(dialog.open,'refreshing the same room keeps the exhibit open');
showViewForHash('#accounts-view',true);
assert.equal(get('room-creation'),null,'the old exhibit no longer blocks the destination');
assert.equal(document.activeElement,accountsView);
''')

    def test_room_asset_failures_are_local_and_discard_partial_output(self):
        self.run_renderer(r'''
const asset=globalThis.EmberhallGalleryRoom;
for(const id of ['room-content','room-kicker','room-title','room-description','room-context'])nodes[id]=new Element('div');
const content=nodes['room-content'];
frame.rooms.push({id:'workshop',name:'The Workshop',status:'open'});
frame.rooms.push({id:'hearth',name:'The Hearth',status:'open'});
const passages=()=>all(content).find(node=>node.attrs['aria-label']==='Continue through the house')
  ?.children.map(link=>link.href).join(' ');
selected='gallery';roomPanel();
const expectedPassages=passages();
assert.equal(expectedPassages,'#room/workshop #room/hearth');
for(const broken of [
  undefined,
  {version:2,render(){assert.fail('Incompatible asset must never run');}},
  {version:1,render(stage){html('p','','Partial output',stage);throw Error('Gallery failed');}},
]){
  globalThis.EmberhallGalleryRoom=broken;
  selected='gallery';roomPanel();
  assert.match(text(content),/This room’s display is unavailable/);
  const collection=all(content).find(node=>node.tag==='a'&&node.href==='#gallery-view');
  assert.equal(collection?.textContent,'Browse the Gallery collection');
  assert.equal(passages(),expectedPassages);
  assert.doesNotMatch(text(content),/Partial output|Take something off the shelf/);
  selected='workshop';roomPanel();
  assert.doesNotMatch(text(content),/This room’s display is unavailable/);
  assert.equal(mountedRoom,null);
}
globalThis.EmberhallGalleryRoom=asset;
selected='gallery';roomPanel();
assert.match(text(content),/Take something off the shelf/);
''')

    def test_failed_collection_update_replaces_the_display_and_keeps_focus_local(self):
        self.run_renderer(r'''
const asset=globalThis.EmberhallGalleryRoom;
globalThis.EmberhallGalleryRoom={...asset,render(stage,services,moment){
  asset.render(stage,services,moment);
  if(moment.collectionAvailable)throw Error('Gallery failed during update');
}};
selected='gallery';catalog=null;show();
assert.match(text(root),/Creation links are unavailable/);
document.querySelector=()=>({id:'house-view'});
get('gallery-room-catalog-retry').focus();
catalog=manifest.projects;updateMountedRoom('catalog');
assert.match(text(root),/This room’s display is unavailable/);
assert(all(root).some(node=>node.tag==='a'&&node.href==='#gallery-view'));
assert.doesNotMatch(text(root),/Creation links are unavailable|Take something off the shelf/);
assert.equal(document.activeElement,mountedRoom.slot);
''')


class GalleryRoomPublicationTests(HouseCase):
    def test_room_asset_comes_from_the_same_committed_source_as_the_page(self):
        site = self.repo / "site"
        site.mkdir()
        (site / "index.html").write_text('<script src="gallery-room.js?v=1" defer></script>')
        (site / "house.js").touch()
        (site / "house.css").touch()
        asset = site / "gallery-room.js"
        accepted = (ROOT / "site/gallery-room.js").read_bytes()
        self.commit_fixture()
        publish(self.record)
        self.assertIn("index.html", self.record.git("ls-tree", "--name-only", BRANCH).decode())
        self.assertNotIn("gallery-room.js", self.record.git("ls-tree", "--name-only", BRANCH).decode())

        asset.write_bytes(accepted)
        self.commit_fixture()
        asset.write_text("Private working draft")

        publish(self.record)

        self.assertEqual(self.record.git("show", BRANCH + ":gallery-room.js"), accepted)

    def commit_fixture(self):
        git(self.repo, "add", "site")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test",
            "-c", "user.email=test@local", "commit", "-m", "Gallery publication fixture")
