"""Open Gallery completion records survive the actual refresh rebuild (R74).

The Gallery's milestone and chapter completion <details> had no open-state
memory and its summary had no id, so every house update rebuilt the
Gallery and folded an opened record shut under its reader and dropped
keyboard focus. The same fault was repaired for the Steward's Desk (R64),
shelf entries (R67), the Tool Shed (R70), Accounts (R71), the Council
Room (R72) and resident histories (R73); the Gallery's own completion
records were missed. Found on a room turn: all seventeen rooms already
give each kind of house work a place, so this repairs what the Gallery
shows a visitor instead of opening an eighteenth room.
"""
import unittest
import json
import shutil
from pathlib import Path

from tests.house_page_stage import DEFAULT_HOUSE_JS, node_available, run_stage


def write_fixture(destination):
    """Offline native-browser trial with both Gallery copies mounted."""
    base = Path(destination)
    base.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parents[1]
    source = (root / 'site/house.js').read_text()
    tail = 'refresh();\nsetInterval(watch,10000);\n'
    assert source.endswith(tail)
    (base / 'renderer.js').write_text(source[:-len(tail)])
    shutil.copyfile(root / 'site/house.css', base / 'house.css')
    (base / 'visit.html').write_text('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Gallery completion refresh trial</title><link rel="stylesheet" href="house.css"><body><main style="max-width:60rem;margin:auto;padding:20px"><h1>Gallery completion refresh trial</h1><p>Offline component trial using the actual renderer. Both views remain mounted.</p><button id="trial-switch" type="button">Show room</button><button id="trial-refresh" type="button">Update room after a pause</button><button id="trial-changed" type="button">Update record after a pause</button><p id="trial-result" role="status">Ready</p><section id="trial-room" hidden></section><section id="creations"></section></main><script src="renderer.js"></script><script src="trial.js"></script></body></html>''')
    (base / 'trial.js').write_text('''
const chapter={id:'every-promise-two-endings',title:'Every Promise Has Two Endings',summary:'A completed opening chapter.',category:'creation',action:'Play',href:'projects/every-promise-two-endings/index.html',files:['projects/every-promise-two-endings/index.html']};
catalog=[chapter];frame={seq:90,rooms:[],residents:[],tasks:[],scars:[],shelf:{projects:[{id:'story',idea:chapter.id,status:'active',stage:1,completed:[{stage:0,sequence:80,evidence:'controlled trial',milestone:'The bridge and its next morning.'}]}]}};
data={timezone:'UTC',frames:[frame]};index=0;current=true;selected='gallery';
const roomHost=document.getElementById('trial-room'),collectionHost=document.getElementById('creations');
const rebuildBoth=()=>{roomHost.replaceChildren();renderGalleryRoom(roomHost);renderCollection();};
render=rebuildBoth;roomPanel=()=>{};renderAuxiliaryViews=rebuildBoth;
lighting=drawHouse=renderViewContext=renderRecentGrowth=renderLately=()=>{};
rebuildBoth();
document.getElementById('trial-switch').addEventListener('click',()=>{roomHost.hidden=!roomHost.hidden;collectionHost.hidden=!collectionHost.hidden;});
for(const [id,changed] of [['trial-refresh',false],['trial-changed',true]])document.getElementById(id).addEventListener('click',()=>setTimeout(()=>{
 frame={...frame,seq:frame.seq+1};refreshView(changed);
 const visible=roomHost.hidden?collectionHost:roomHost,a=document.activeElement;
 document.getElementById('trial-result').textContent+=' | '+(changed?'record':'room')+' update: '+(visible.contains(a)?'visible focus':'WRONG FOCUS')+' '+a.id+'; open '+visible.querySelector('details').open;
},700));
''')
    collection = '#gallery-completion-collection-every-promise-two-endings'
    room = '#gallery-completion-room-every-promise-two-endings'
    steps = [{'click': collection}]
    for summary in (collection, room):
        if summary == room:
            steps.append({'click': '#trial-switch'})
        for button in ('#trial-refresh', '#trial-changed'):
            steps.extend([{'click': button}, {'focus': summary}, {'wait': 1000}])
    (base / 'steps.json').write_text(json.dumps(steps))


@unittest.skipUnless(node_available(), 'Node executes the renderer')
class GalleryCompletionRefreshTests(unittest.TestCase):
    source = DEFAULT_HOUSE_JS

    def run_renderer(self, checks):
        site = DEFAULT_HOUSE_JS.parent
        manifest = (site / 'projects.json').read_text()
        run_stage(
            """
const roomView = mount('house-view', 'section', {class: 'page-view'});
const galleryView = mount('gallery-view', 'section', {class: 'page-view', hidden: ''});
const roomRoot = document.createElement('div');
roomRoot.id = 'room-content';
roomView.appendChild(roomRoot);
Object.assign(ctx, {all, toggle, deliverToggle, redraw, roomRoot, galleryView});
run(""" + json.dumps(f"""
const manifest = {manifest};
const root = roomRoot;
catalog = manifest.projects;
current = true;
frame = {{seq: 90, rooms: [{{id: 'gallery', name: 'The Gallery', status: 'open'}}],
 residents: [], tasks: [], scars: [],
 shelf: {{projects: manifest.projects.map(p => ({{idea: p.id, status: 'done'}}))}}}};
const show = () => {{root.replaceChildren(); renderGalleryRoom(root);}};
const mountCollection = (host = galleryView) => {{
  const box = document.createElement('div');
  box.id = 'creations';
  host.appendChild(box);
  return box;
}};
lighting = drawHouse = renderViewContext = renderRecentGrowth = renderLately = () => {{}};
""" + checks) + """);
assertUniqueIds();
""",
            source=self.source,
            extra_scripts=[site / 'gallery-room.js'],
        )

    SETUP = r'''
const chapter={id:'every-promise-two-endings',title:'Every Promise Has Two Endings — Opening chapter',
 summary:'A complete opening chapter; the remaining acts are unwritten.',
 category:'creation',action:'Play',href:'projects/every-promise-two-endings/index.html',
 files:['projects/every-promise-two-endings/index.html']};
catalog=[...catalog.filter(p=>p.id!==chapter.id),chapter];
frame.shelf.projects.push({id:'long-story',idea:chapter.id,status:'active',stage:1,
 completed:[{stage:0,sequence:80,evidence:'reviewed-opening',milestone:'The bridge and its next morning.'}]});
lighting=drawHouse=renderViewContext=renderRecentGrowth=renderLately=()=>{};
const record=(host=root)=>all(host).find(n=>n.tag==='details'&&n.textContent.includes('completion record'));
const summaryOf=d=>d&&d.children.find(n=>n.tag==='summary');
'''

    def test_action_link_focus_survives_refresh_in_each_mounted_view(self):
        self.run_renderer(self.SETUP + r'''
const room=root,collection=mountCollection();
roomPanel=show;
renderAuxiliaryViews=renderCollection;
render=()=>{roomPanel();renderAuxiliaryViews();};
render();
const action=host=>all(host).find(n=>n.className==='creation-action'&&n.href===chapter.href);
assert(action(room)&&action(collection),'both views show the same project link');
assert.notEqual(action(room).id,action(collection).id,'mounted copies have distinct identities');
for(const host of [room,collection]) {
  for(const changed of [true,false]) {
    const before=action(host);
    before.focus();
    redraw(() => refreshView(changed));
    assert.notEqual(action(host),before,'refresh replaces the action link');
    assert.equal(document.activeElement,action(host),'focus returns to the link in the same view');
  }
}
''')

    def test_open_record_and_summary_focus_survive_both_refresh_paths(self):
        self.run_renderer(self.SETUP + r'''
roomPanel=show;render=show;
show();
assert(record(),'completion record renders in the Gallery room');
assert.equal(record().open,false,'completion record starts closed');
assert(summaryOf(record()).id?.startsWith('gallery-'),'summary carries a gallery- id for focus restore');
toggle(record(),true);
summaryOf(record()).focus();
frame={...frame,seq:91};refreshView(true);
assert.equal(record().open,true,'opened record stays open after a new record');
assert.equal(document.activeElement,summaryOf(record()),'summary keeps focus after a new record');
frame={...frame,seq:92};refreshView(false);
assert.equal(record().open,true,'opened record stays open after an unchanged check');
assert.equal(document.activeElement,summaryOf(record()),'summary keeps focus after an unchanged check');
toggle(record(),false);
frame={...frame,seq:93};refreshView(true);
assert.equal(record().open,false,'closed record stays closed');
''')

    def test_collection_path_keeps_record_open(self):
        self.run_renderer(self.SETUP + r'''
roomPanel=()=>{};render=renderCollection;
root.parentNode.hidden=true;galleryView.hidden=false;
const collection=mountCollection();
renderCollection();
assert(record(collection),'completion record renders in the collection');
toggle(record(collection),true);
summaryOf(record(collection)).focus();
frame={...frame,seq:91};refreshView(false);
assert.equal(record(collection).open,true,'collection record stays open after a refresh');
assert.equal(document.activeElement,summaryOf(record(collection)),'collection summary keeps focus');
''')

    def test_focus_stays_in_each_view_with_both_copies_mounted(self):
        for changed in (False, True):
            for focused in ('room', 'collection'):
                with self.subTest(changed=changed, focused=focused):
                    self.run_renderer(self.SETUP + r''' 
const roomHost=root,collectionHost=mountCollection();
root.parentNode.hidden=FOCUSED!=='room';
galleryView.hidden=FOCUSED!=='collection';
const rebuildBoth=()=>{
 roomHost.replaceChildren();renderGalleryRoom(roomHost);renderCollection();
};
render=rebuildBoth;roomPanel=()=>{};renderAuxiliaryViews=rebuildBoth;
rebuildBoth();
const summaryIn=host=>all(host).find(n=>n.tag==='summary'&&n.textContent.includes('Chapter completion record'));
const detailIn=host=>all(host).find(n=>n.tag==='details'&&n.textContent.includes('Chapter completion record'));
assert(summaryIn(roomHost)&&summaryIn(collectionHost));
const host=FOCUSED==='room'?roomHost:collectionHost;
toggle(detailIn(host),true);
summaryIn(host).focus();redraw(() => refreshView(CHANGED));
assert(document.activeElement===summaryIn(host),'focus stays in its visible view');
assert.notEqual(summaryIn(roomHost).id,summaryIn(collectionHost).id,'mounted summaries have distinct ids');
assert(detailIn(host).open,'focused completion stays open');
'''.replace('FOCUSED', repr(focused)).replace('CHANGED', str(changed).lower()))

    def test_pending_toggle_survives_either_live_refresh_in_the_visible_gallery(self):
        self.run_renderer(self.SETUP + r"""
const room=root,collection=mountCollection();
roomPanel=show;renderAuxiliaryViews=renderCollection;
render=()=>{roomPanel();renderAuxiliaryViews();};
const detail=host=>all(host).find(n=>n.tag==='details'&&n.textContent.includes('Chapter completion record'));
selected='gallery';
for(const host of [room,collection]) {
  room.parentNode.hidden=host!==room;
  galleryView.hidden=host!==collection;
  for(const changed of [true,false]) {
    render();
    const before=detail(host);
    toggle(before,true,{deliver:false});
    summaryOf(before).focus();
    redraw(() => refreshView(changed));
    assert(detail(host).open,'pending open survives');
    assert.equal(document.activeElement,summaryOf(detail(host)));
    toggle(detail(host),false,{deliver:false});
    redraw(() => refreshView(changed));
    assert(!detail(host).open,'pending close survives despite the hidden copy');
  }
}
""")

    def test_removed_toggle_cannot_erase_open_state_or_affect_another_entry(self):
        self.run_renderer(self.SETUP + r'''
show();const old=record();toggle(old,true);
show();assert(record().open);
assert.equal(old.isConnected,false,'the replaced record is detached');
toggle(old,false,{deliver:false});deliverToggle(old);
show();assert(record().open,'queued toggle from removed record is ignored');
toggle(record(),false);show();assert(!record().open);
const other={...chapter,id:'other-chapter',completedChapter:{milestone:'Other',sequence:81,evidence:'other'}};
renderCreationCard(other,root);
assert(!all(root).filter(n=>n.tag==='details').at(-1).open,'separate entry starts closed');
''')

    def test_record_absent_without_completion_receipt(self):
        self.run_renderer(r'''
frame.shelf.projects=manifest.projects.map(p=>({id:'x-'+p.id,idea:p.id,status:'done',completed:[{sequence:85}]}));
const collection=mountCollection();renderCollection();
assert(!all(collection).some(n=>n.tag==='details'&&n.textContent.includes('completion record')),
  'no completion record without a chapter receipt');
''')

    def test_blended_colour_milestone_label_rendered(self):
        self.run_renderer(self.SETUP + r'''
const entry={id:'what-a-blended-colour-can-say',title:'What a Blended Colour Can Say',
 summary:'A first legend.',category:'creation',action:'Play',
 href:'projects/what-a-blended-colour-can-say/index.html',
 files:['projects/what-a-blended-colour-can-say/index.html']};
catalog=[...catalog.filter(p=>p.id!==entry.id),entry];
frame.shelf.projects.push({id:'blend',idea:entry.id,status:'done',
 completed:[{stage:0,sequence:87,evidence:'reviewed-first-legend',milestone:'The first legend is complete.'}]});
const collection=mountCollection();renderCollection();
const milestones=all(collection).filter(n=>n.tag==='details'&&n.textContent.includes('Milestone completion record'));
assert(milestones.length,'milestone completion record renders');
assert.equal(milestones[0].open,false,'milestone record starts closed');
''')

    def test_closed_record_stays_closed_in_collection(self):
        self.run_renderer(self.SETUP + r'''
roomPanel=()=>{};render=renderCollection;
root.parentNode.hidden=true;galleryView.hidden=false;
const collection=mountCollection();
renderCollection();
assert.equal(record(collection).open,false,'collection record starts closed');
frame={...frame,seq:91};refreshView(false);
assert.equal(record(collection).open,false,'closed collection record stays closed');
assert(!document.activeElement||document.activeElement.id!=='gallery-completion-every-promise-two-endings',
 'no focus steal when nothing was focused');
''')


class GalleryCompletionRefreshSourceTests(unittest.TestCase):
    def test_state_and_bench_entry_present(self):
        js = (Path(__file__).parents[1] / 'site/house.js').read_text()
        for needle in ('galleryCompletionOpen', 'gallery-completion-', '{id:"R74"'):
            self.assertTrue(needle in js, f'missing {needle!r}')


if __name__ == '__main__':
    unittest.main()

