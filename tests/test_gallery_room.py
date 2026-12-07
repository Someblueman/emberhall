"""Exercise the Gallery room's actual cards, browsing, and dated availability."""
from pathlib import Path
import re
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

    def test_real_completed_guides_show_checker_output_in_both_gallery_views(self):
        self.run_renderer(r'''
const cases=[
  ['fair-swaps-after-uneven-round','fair-swaps',/PASS: exact finite checks/],
  ['two-resonance-conditions-diffusion','diffusion-resonance',/496 modes/],
  ['fair-ten-chores','fair-ten-chores',/connected and simply connected/],
  ['conjugate-reset-global-minimum','random-restarts',/PASS all numerical challenges/],
];
frame.rooms.push({id:'proof',status:'open'});
nodes.creations=root;
galleryState.activity='Read guide';
renderCollection();
for(const [id,proofId,output] of cases) {
  const entry=manifest.projects.find(item=>item.id===id);
  const guide=get(`gallery-action-collection-${id}`);
  assert.equal(guide.href,entry.href);
  assert.equal(get(`gallery-proof-collection-${id}`).href,`#room/proof/${proofId}`);
  assert.equal(get(`gallery-archive-${id}`),null);
  const card=all(root).find(node=>node.tag==='article'&&node.contains(guide));
  assert.match(all(card).find(node=>node.tag==='code').textContent,output);
}
for(const [id,proofId,output] of cases) {
  galleryRoomChoice=id;
  show();
  assert.match(text(get('gallery-room-display')),output);
  assert.equal(get(`gallery-proof-room-${id}`).href,`#room/proof/${proofId}`);
  assert.equal(get(`gallery-room-invite-${id}`),null);
}
frame.rooms.find(room=>room.id==='proof').status='closed';
show();
assert.match(text(get('gallery-room-display')),cases.at(-1)[2]);
assert.equal(get('gallery-proof-room-conjugate-reset-global-minimum'),null);

current=false;
frame.shelf.projects.find(project=>project.idea==='fair-ten-chores').status='active';
renderCollection();
assert.equal(get('gallery-archive-fair-ten-chores'),null);
assert(get('gallery-archive-conjugate-reset-global-minimum'));
assert(!all(root).some(node=>node.tag==='code'));
show();
assert(!all(root).some(node=>node.tag==='code'));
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

    def test_refresh_keeps_focus_on_the_full_gallery_link(self):
        self.run_renderer(r'''
show();
const collectionLink=()=>all(root).find(node=>node.href==='#gallery-view');
const original=collectionLink();
original.focus();
roomPanel=show;lighting=accounts=drawHouse=renderViewContext=renderCollection=renderRecentGrowth=renderLately=()=>{};
refreshView();
assert.notEqual(collectionLink(),original);
assert.ok(document.activeElement===collectionLink(),'The replacement Gallery link should keep keyboard focus');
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

    def test_closing_an_exhibit_restores_the_opener_after_redraw(self):
        self.run_renderer(r'''
selected='gallery';show();
document.body=new Element('body');
globalThis.window={scrollY:0,scrollTo(){}};
Element.prototype.showModal=function(){this.open=true;};
Element.prototype.close=function(){this.open=false;this.listeners.close();};
Element.prototype.remove=function(){
 document.body.children=document.body.children.filter(node=>node!==this);
};

for(const openerId of ['gallery-room-invite-tessera-loom','gallery-room-try-tessera-loom']){
 const opener=get(openerId);
 assert(opener);
 opener.focus();
 opener.listeners.click();
 const dialog=document.body.children[0];
 assert(dialog.open);
 show();
 reconcileRoomCreation();
 assert(dialog.open);
 const replacement=get(openerId);
 assert.notEqual(replacement,opener);
 dialog.close();
 assert.equal(document.activeElement,replacement,openerId);
}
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

    def test_failure_collection_focus_survives_refresh_while_failure_persists(self):
        self.run_renderer(r'''
globalThis.EmberhallGalleryRoom={version:1,render(){throw Error('Gallery failed');}};
selected='gallery';show();
const first=document.getElementById('gallery-failure-collection');
assert(first,'Failure fallback must expose a stable collection link id');
assert.equal(first.href,'#gallery-view');
first.focus();
document.querySelector=()=>({id:'house-view'});
assert.equal(updateMountedRoom('catalog'),true);
assert.match(text(root),/This room’s display is unavailable/);
const rebuilt=document.getElementById('gallery-failure-collection');
assert(rebuilt&&rebuilt!==first,'Refresh must rebuild the fallback link');
assert.equal(document.activeElement,rebuilt);
assert.equal(document.activeElement.id,'gallery-failure-collection');
''')

    def test_room_invitations_declare_dialog_and_skip_missing_href(self):
        self.run_renderer(r'''
const broken=[
  {id:'missing-href',title:'Broken entry',category:'creation',action:'Try it'},
  {id:'non-string-href',title:'Numeric href',category:'creation',href:42,action:'Try it'},
  ...manifest.projects,
];
catalog=broken;selected='gallery';show();
const invites=all(root).filter(node=>node.id&&node.id.startsWith('gallery-room-invite-'));
assert(invites.length>0,'expected at least one room invitation button');
for(const invite of invites) {
  assert.equal(invite.attrs['aria-haspopup'],'dialog');
}
assert.doesNotMatch(text(root),/Broken entry|Numeric href/);
const direct=new Element('div');
globalThis.EmberhallGalleryRoom.render(direct,{
  html,composedRoom,renderCatalogRecovery,roomCreationUrl,workshopButton,
  openRoomCreation,$,renderCreationCard,roomPassages
},{current:true,collectionAvailable:true,entriesAtMoment:[null,...broken],choice:null,rememberChoice:()=>{}});
assert(all(direct).some(node=>node.id&&node.id.startsWith('gallery-room-invite-')));
assert.doesNotMatch(text(direct),/Broken entry|Numeric href/);
''')

    def test_separated_room_recovery_and_composed_gallery_light_mode_contrast(self):
        css = (ROOT / "site/house.css").read_text(encoding="utf-8")

        def parse_block(selector):
            pattern = re.compile(r"(?:^|[}\n])\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", re.S)
            decls = {}
            for body in pattern.findall(css):
                for raw in body.split(";"):
                    if ":" in raw:
                        prop, val = raw.split(":", 1)
                        decls[prop.strip()] = " ".join(val.split())
            return decls

        def resolve(val, vars_map):
            m = re.fullmatch(r"var\((--[^)]+)\)", val or "")
            return vars_map[m.group(1)] if m else val

        def luminance(hex_color):
            h = hex_color.lstrip("#")
            assert len(h) == 6, f"Expected 6-digit hex color, got {hex_color!r}"
            rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
            lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
            return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

        def contrast(fg, bg):
            l1, l2 = sorted((luminance(fg), luminance(bg)), reverse=True)
            return (l1 + 0.05) / (l2 + 0.05)

        def px(val):
            m = re.match(r"^([0-9]+(?:\.[0-9]+)?)px$", (val or "").strip())
            return float(m.group(1)) if m else 0.0

        dark_vars = parse_block(":root")
        light_vars = {
            **dark_vars,
            **parse_block('body.day:not([data-page-colours="dark"]), body[data-page-colours="light"]'),
        }

        passages_a = parse_block(".room-passages a")
        self.assertEqual(passages_a.get("color"), "var(--gold)")
        self.assertEqual(passages_a.get("text-decoration"), "underline")
        self.assertGreaterEqual(px(passages_a.get("min-height")), 44.0)
        for theme_name, theme_vars in (("dark", dark_vars), ("light", light_vars)):
            fg = resolve(passages_a.get("color"), theme_vars)
            bg = theme_vars["--room"]
            self.assertGreaterEqual(contrast(fg, bg), 4.5, f".room-passages a in {theme_name}")

        recovery_a = parse_block(".room-asset > div > a")
        self.assertEqual(recovery_a.get("color"), "var(--gold)")
        self.assertEqual(recovery_a.get("text-decoration"), "underline")
        self.assertGreaterEqual(px(recovery_a.get("min-height")), 44.0)
        for theme_name, theme_vars in (("dark", dark_vars), ("light", light_vars)):
            fg = resolve(recovery_a.get("color"), theme_vars)
            bg = theme_vars["--room"]
            self.assertGreaterEqual(contrast(fg, bg), 4.5, f".room-asset > div > a in {theme_name}")

        self.assertIn("outline", parse_block(".room-asset:focus"))

        composed_passages = parse_block(".composed-room .room-passages a")
        self.assertGreaterEqual(contrast(composed_passages.get("color", ""), "#3e392d"), 4.5)

        for selector, bg in (
            (".composed-gallery .empty-note", "#3e392d"),
            (".composed-gallery .quiet-button", "#3e392d"),
            (".composed-gallery .creation-card details.small", "#3e392d"),
            (".composed-gallery .creation-card details.small summary", "#3e392d"),
            (".composed-gallery .creation-card details.small p", "#3e392d"),
            (".composed-gallery .creation-picture-open", "#182d27"),
        ):
            decls = parse_block(selector)
            self.assertIn("color", decls, f"Missing explicit color on {selector}")
            self.assertGreaterEqual(contrast(decls["color"], bg), 4.5, f"Low contrast on {selector}")

        quiet_btn = parse_block(".composed-gallery .quiet-button")
        self.assertGreaterEqual(px(quiet_btn.get("min-height")), 44.0)
        self.assertIn("border-color", quiet_btn)



class GalleryRoomPublicationTests(HouseCase):
    def test_room_asset_comes_from_the_same_committed_source_as_the_page(self):
        site = self.repo / "site"
        site.mkdir()
        page = site / "index.html"
        page.write_text("<h1>Previous public page</h1>")
        (site / "house.js").touch()
        (site / "house.css").touch()
        asset = site / "gallery-room.js"
        accepted = (ROOT / "site/gallery-room.js").read_bytes()
        self.commit_fixture()
        previous = publish(self.record)["commit"]

        page.write_text('<script src="gallery-room.js?v=1" defer></script>')
        self.commit_fixture()
        with self.assertRaisesRegex(ValueError, "Missing committed public file: site/gallery-room.js"):
            publish(self.record)
        self.assertEqual(self.record.git("rev-parse", BRANCH).decode().strip(), previous)

        asset.write_bytes(accepted)
        self.commit_fixture()
        asset.write_text("Private working draft")

        publish(self.record)

        self.assertEqual(self.record.git("show", BRANCH + ":gallery-room.js"), accepted)

    def commit_fixture(self):
        git(self.repo, "add", "site")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test",
            "-c", "user.email=test@local", "commit", "-m", "Gallery publication fixture")
