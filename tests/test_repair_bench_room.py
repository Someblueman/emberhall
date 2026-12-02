"""The Repair Bench room mirrors the canonical repair list.

The catalogue in site/house.js is hand-written; these tests tie its ids and
open/done marks to docs/SITE_REPAIRS.md so the room and the list cannot
silently diverge.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOUSE_JS = ROOT / "site" / "house.js"
REPAIRS = ROOT / "docs" / "SITE_REPAIRS.md"

from tests.test_gallery_room import HARNESS  # noqa: E402


def write_fixture(destination):
    """Offline native-browser trial of the actual Repair Bench renderer."""
    source = HOUSE_JS.read_text().removesuffix('refresh();\nsetInterval(watch,10000);\n')
    setup = r'''
const target=document.getElementById('fixture');
frame={rooms:[
  {id:'bench',name:'The Repair Bench'},
  {id:'gallery',name:'The Gallery'},
  {id:'archive',name:'The Archive',status:'closed'},
]};
roomPanel=()=>{
  target.replaceChildren();
  const card=html('div','room-card',undefined,target);card.tabIndex=-1;
  const room=frame.rooms.find(room=>room.id===selected);
  if(room)html('h2','',room.name,card);
  if(selected==='bench')renderRepairBench(card);
};
render=()=>{selected=linkedRoom();roomPanel();};
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
window.addEventListener('hashchange',()=>showViewForHash(window.location.hash,true));
history.replaceState(null,'','#room/bench');
render();
document.getElementById('trial-back').addEventListener('click',()=>history.back());
document.getElementById('trial-redraw').addEventListener('click',()=>refreshView());
// Let a native keyboard trial exercise a timed update without moving focus.
document.getElementById('trial-schedule').addEventListener('click',()=>{
  setTimeout(()=>{refreshView();document.getElementById('trial-state').textContent='Room refreshed';},1200);
});
'''
    Path(destination).write_text(
        '<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<style>' + (ROOT / 'site/house.css').read_text() +
        'body{padding:20px}main{max-width:850px;margin:auto}</style></head><body><main id="house-view" class="page-view">'
        '<h1>Synthetic Repair Bench trial</h1><p>Actual room renderer and catalogue; '
        'offline trial, not live delivery. Other page renderers are disabled.</p>'
        '<button id="trial-redraw">Redraw room for trial</button>'
        '<button id="trial-schedule">Refresh room after a pause</button>'
        '<button id="trial-back">Back in browser history</button>'
        '<p id="trial-state" role="status"></p><div id="fixture"></div></main><script>' +
        source + setup + '</script></body></html>')


def catalogue_entries() -> list[tuple[str, bool, str]]:
    """(id, open, doc) triples from the JS catalogue, in order."""
    js = HOUSE_JS.read_text(encoding="utf-8")
    entries: list[tuple[str, bool, str]] = []
    for match in re.finditer(
        r'\{id:"(R\d+)",open:(true|false),title:"[^"]*",where:"[^"]*",note:"[^"]*",doc:"([^"]+)"\}',
        js,
    ):
        entries.append((match.group(1), match.group(2) == "true", match.group(3)))
    return entries


def list_entries() -> list[tuple[str, bool]]:
    """(id, open) pairs from the canonical markdown list, in order."""
    text = REPAIRS.read_text(encoding="utf-8")
    entries: list[tuple[str, bool]] = []
    for line in text.splitlines():
        match = re.match(r"^- \[( |x)\] \*\*(R\d+)\b", line)
        if match:
            entries.append((match.group(2), match.group(1) == " "))
    return entries


class RepairBenchRoomTests(unittest.TestCase):
    def test_catalogue_matches_canonical_repair_list(self) -> None:
        catalogue = catalogue_entries()
        canonical = list_entries()
        self.assertTrue(catalogue, "JS catalogue must be readable")
        self.assertTrue(canonical, "canonical list must be readable")
        self.assertEqual(
            [(ident, open_) for ident, open_, _ in catalogue],
            canonical,
            "catalogue ids and open/done marks must mirror docs/SITE_REPAIRS.md",
        )

    def test_every_linked_doc_exists(self) -> None:
        for ident, _, doc in catalogue_entries():
            self.assertTrue((ROOT / "docs" / doc).exists(), f"{ident} links missing {doc}")

    def test_room_is_wired_into_the_renderer(self) -> None:
        js = HOUSE_JS.read_text(encoding="utf-8")
        for needle in [
            'bench: "The house\'s public repairs',
            'bench:"plans"',
            '"data-interior":"bench"',
            'id==="bench"',
            'bench: ["See what is being mended"',
            'renderRepairBench(content)',
            "function renderRepairBench",
            "const REPAIR_BENCH",
        ]:
            self.assertIn(needle, js, f"renderer missing {needle}")

    def test_renderer_lists_all_catalogue_entries(self) -> None:
        # The renderer functions iterate REPAIR_BENCH; pin that wiring textually.
        js = HOUSE_JS.read_text(encoding="utf-8")
        self.assertIn('REPAIR_BENCH.filter(item=>item.open)', js)
        self.assertIn('REPAIR_BENCH.filter(item=>!item.open)', js)
        self.assertIn("Repairs on the bench", js)

    @unittest.skipUnless(shutil.which("node"), "node is required for JS syntax check")
    def test_js_syntax(self) -> None:
        result = subprocess.run(
            ["node", "--check", str(HOUSE_JS)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_open_repairs_link_affected_rooms_to_the_bench(self) -> None:
        self.run_node_checks(r"""
const bench={id:'bench'};
frame={rooms:[bench]};
REPAIR_BENCH.splice(0,REPAIR_BENCH.length,
  {open:true,where:'The Archive'},
  {open:false,where:'The Archive'},
  {open:true,where:'The Gallery room'},
  {open:true,where:'Projects and Gallery'});
renderRoomRepairLink(root,{id:'archive'});
const signpost=all(root).find(node=>node.id==='repair-signpost-archive');
assert.equal(signpost.tag,'a');
assert.equal(signpost.href,'#room/bench/archive');
assert.match(signpost.textContent,/^1 open repair here/);
root.replaceChildren();
renderRoomRepairLink(root,{id:'gallery'});
assert.match(text(root).trim(),/^2 open repairs here/);
root.replaceChildren();
renderRoomRepairLink(root,{id:'hearth'});
renderRoomRepairLink(root,{id:'archive',status:'closed'});
assert.equal(root.children.length,0);
bench.status='closed';
renderRoomRepairLink(root,{id:'archive'});
assert.equal(root.children.length,0);
""")

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_signpost_replaces_stale_filters_only_on_navigation(self) -> None:
        self.run_node_checks(r"""
for (const repair of REPAIR_BENCH.filter(item=>['R58','R67'].includes(item.id))) {
  repair.open = true;
}
const find=id=>document.getElementById(id);
repairBenchState.query='unrelated search';
repairBenchState.status='done';
showViewForHash('#room/bench/gallery');
renderRepairBench(root);
assert.equal(find('repair-search').value,'');
assert.equal(find('repair-room').value,'The Gallery room');
assert.equal(find('repair-status').value,'open');
assert(find('repair-doc-R58'));
assert(find('repair-doc-R67'));
assert(!find('repair-doc-R61'));
assert(!find('repair-doc-R2'));
find('repair-search').value='R58';
find('repair-search').listeners.input();
root.replaceChildren();
renderRepairBench(root);
assert.equal(find('repair-search').value,'R58');
assert(!find('repair-doc-R67'));
showViewForHash('#room/bench');
assert.equal(repairBenchState.query,'R58');
assert.equal(linkedRepairArea('#room/bench/unknown'),null);
""")

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_plain_bench_route_releases_link_scope(self) -> None:
        self.run_node_checks(r"""
const find=id=>document.getElementById(id);
const fullList=new RegExp(`^${REPAIR_BENCH.length} of ${REPAIR_BENCH.length} repairs match`);
nodes.overview=new Element('button');
document.querySelectorAll=()=>[];
drawHouse=dormControls=()=>{};
roomPanel=()=>{root.replaceChildren();renderRepairBench(root);};
for(const [scope,reopen] of [
  ['R6',()=>showViewForHash('#room/bench')],
  ['gallery',()=>choose('bench')],
]){
  showViewForHash('#room/bench/'+scope);
  roomPanel();
  assert.doesNotMatch(find('repair-results').textContent,fullList);
  reopen();
  roomPanel();
  assert.equal(find('repair-search').value,'');
  assert.equal(find('repair-room').value,'all');
  assert.equal(find('repair-status').value,'all');
  assert.match(find('repair-results').textContent,fullList);
}
""")

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_direct_links_open_only_the_named_repair(self) -> None:
        self.run_node_checks(r"""
const find=id=>document.getElementById(id);
const open=REPAIR_BENCH.find(item=>item.open).id;
const done=REPAIR_BENCH.find(item=>!item.open).id;
renderRepairBench(root);
assert.equal(find('repair-permalink-'+open).href,'#room/bench/'+open);
assert.equal(find('repair-permalink-'+done).href,'#room/bench/'+done);
for(const id of [open,done]){
  Object.assign(repairBenchState,{query:'stale',room:'The Gallery room',status:'open'});
  showViewForHash('#room/bench/'+id);
  root.replaceChildren();
  renderRepairBench(root);
  assert.equal(find('repair-search').value,id);
  assert.equal(find('repair-room').value,'all');
  assert.equal(find('repair-status').value,'all');
  assert.equal(all(root).filter(node=>node.id?.startsWith('repair-doc-')).map(node=>node.id).join(','),
               'repair-doc-'+id);
}
assert.equal(linkedRepairEntry('#room/bench/R999999'),null);
assert.equal(linkedRepairEntry('#room/bench/gallery'),null);
const currentLink=find('repair-permalink-'+done);
currentLink.hash=currentLink.href;
globalThis.window={location:{hash:currentLink.hash}};
assert.equal(linkedRoom(),'bench');
repairBenchState.query='';
let prevented=false;
const click={preventDefault:()=>{prevented=true;}};
currentLink.listeners.click({...click,metaKey:true});
assert.equal(prevented,false);
currentLink.listeners.click(click);
assert.equal(prevented,true);
assert.equal(repairBenchState.query,done);
""")

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_direct_link_lands_on_repair_after_first_mount_and_navigation(self) -> None:
        self.run_node_checks(r"""
const find=id=>document.getElementById(id);
const open=REPAIR_BENCH.find(item=>item.open).id;
const done=REPAIR_BENCH.find(item=>!item.open).id;
globalThis.window={location:{hash:'#room/bench/'+open}};
nodes['house-view']=root;
document.querySelectorAll=()=>[];
frame=undefined;
render=()=>{
  frame={rooms:[{id:'bench'}]};
  assert.equal(linkedRoom(),'bench');
  root.replaceChildren();
  renderRepairBench(root);
};
showViewForHash(window.location.hash,true);
refreshView(true);
assert(find('repair-title-'+open));
assert.equal(document.activeElement,find('repair-title-'+open));
assert.equal(document.activeElement.scrolled,true);
assert.equal(document.activeElement.tabIndex,-1);
window.location.hash='#room/bench/'+done;
showViewForHash(window.location.hash,true);
assert.equal(document.activeElement,find('repair-title-'+done));
assert.equal(document.activeElement.scrolled,true);
const search=find('repair-search');
search.focus();
refreshView(true);
assert.equal(document.activeElement,find('repair-search'));
""")

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_renderer_lists_every_repair(self) -> None:
        checks = r"""
renderRepairBench(root);
const body=text(root);
assert.match(body,/Repairs on the bench/);
assert(body.includes(`${REPAIR_BENCH.filter(item=>item.open).length} repairs still open`));
assert(body.includes(`${REPAIR_BENCH.filter(item=>!item.open).length} done`));
const source=all(root).find(n=>n.id==='repair-source-list');
assert.equal(source.textContent,'Read the full repair list');
assert.match(source.href,/\/docs\/SITE_REPAIRS\.md$/);
for(const entry of REPAIR_BENCH){
  assert(body.includes(entry.id+' '+entry.title), 'renders '+entry.id);
  const link=all(root).find(n=>n.id===`repair-doc-${entry.id}`);
  assert.equal(link.textContent,`Read about ${entry.id} · ${entry.title}`);
  assert.equal(link.href,`https://github.com/Someblueman/emberhall/blob/main/docs/${entry.doc}`);
}
assert.equal(all(root).filter(n=>n.className==='repair-item').length,REPAIR_BENCH.length);
assert.equal(all(root).find(n=>n.tag==='summary').textContent,`Done (${REPAIR_BENCH.filter(item=>!item.open).length})`);
"""
        self.run_node_checks(checks)

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_repair_links_visit_open_rooms_and_keep_bench_filters(self) -> None:
        self.run_node_checks(r"""
for (const repair of REPAIR_BENCH.filter(item=>['R58','R67'].includes(item.id))) {
  repair.open = true;
}
frame={rooms:[
  {id:'gallery',name:'The Gallery'},
  {id:'archive',name:'The Archive',status:'closed'},
  {id:'toolshed',name:'The Tool Shed',status:'construction'},
  {id:'steward',name:'The Steward’s Desk'},
]};
const showBench=()=>{root.replaceChildren();renderRepairBench(root);};
const find=id=>document.getElementById(id);
showBench();
assert.equal(find('repair-visit-R58-gallery').href,'#room/gallery');
assert.equal(find('repair-visit-R67-gallery').textContent,'Visit The Gallery');
assert.equal(find('repair-visit-R67-projects-view').href,'#projects-view');
assert.equal(find('repair-visit-R76-projects-view').href,'#projects-view');
assert.equal(find('repair-visit-R57-accounts-view').href,'#accounts-view');
for(const id of ['R3','R6','R63','R75']) {
  assert.equal(find('repair-visit-'+id+'-house-view').href,'#house-view');
}
assert.equal(find('repair-visit-R64-steward').href,'#room/steward');
assert(!find('repair-visit-R61-archive'));
assert(!find('repair-visit-R70-toolshed'));
assert(!find('repair-visit-R68-council'));
find('repair-search').value='R67';find('repair-search').listeners.input();
find('repair-status').value='open';find('repair-status').listeners.change();
showBench();
assert.equal(find('repair-search').value,'R67');
assert.equal(find('repair-status').value,'open');
assert(find('repair-visit-R67-gallery'));
assert(!find('repair-visit-R58-gallery'));
""")

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_repair_links_keep_focus_on_both_updates(self) -> None:
        self.run_node_checks(r"""
roomPanel=()=>{root.replaceChildren();renderRepairBench(root);};
render=roomPanel;
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
roomPanel();
for(const id of ['repair-source-list','repair-visit-R57-accounts-view']){
  for(const changed of [false,true]){
    const old=document.getElementById(id);
    old.focus();
    refreshView(changed);
    const replacement=document.getElementById(id);
    assert.notEqual(replacement,old);
    assert.equal(document.activeElement,replacement);
  }
}
""")

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_bench_interior_draws_open_tickets(self) -> None:
        checks = r"""
document.createElementNS=(ns,t)=>new Element(t);
furnishings(root,'bench',0,0,true,[]);
const tickets=all(root).filter(n=>n.attrs['data-bench-ticket']);
assert.equal(tickets.length,6);
assert.equal(JSON.stringify(tickets.map(n=>n.attrs['data-bench-ticket'])),JSON.stringify(['R6','R57','R58','R60','R61','R63']));
assert(all(root).some(n=>n.attrs['data-interior']==='bench'));
"""
        self.run_node_checks(checks)

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_search_room_filter_empty_result_and_clear(self) -> None:
        self.run_node_checks(r"""
renderRepairBench(root);
const find=id=>document.getElementById(id);
const search=find('repair-search'),room=find('repair-room');
assert(find('repair-clear').disabled);
const visibleRepairs=()=>all(find('repair-entries')).filter(n=>n.className==='repair-item');
assert(!all(room).some(option=>option.value?.includes('px')));
room.value='The house drawing';room.listeners.change();
assert.equal(visibleRepairs().map(row=>text(row).match(/R\d+/)[0]).join(' '),'R3 R4 R5');
assert.match(text(visibleRepairs()[0]),/375 px/);
assert.match(text(visibleRepairs()[1]),/1280 px/);
for(const area of ['Projects','The Gallery room']) {
  room.value=area;room.listeners.change();
  assert(visibleRepairs().some(row=>text(row).trimStart().startsWith('R67')));
}
room.value='all';room.listeners.change();
search.value='  FRONT   page ';search.listeners.input();
const expected=REPAIR_BENCH.filter(item=>/front/i.test([item.id,item.title,item.where,item.note,item.doc,...repairAreas(item)].join(' '))&&/page/i.test([item.id,item.title,item.where,item.note,item.doc,...repairAreas(item)].join(' ')));
assert(expected.length>0);assert(expected.length<REPAIR_BENCH.length);
assert.equal(all(find('repair-entries')).filter(n=>n.className==='repair-item').length,expected.length);
room.value='The front page';room.listeners.change();
assert.equal(visibleRepairs().map(row=>text(row).match(/R\d+/)[0]).join(' '),'R6 R63 R1 R2');
search.value='no repair could match this sentence';search.listeners.input();
assert.match(text(find('repair-results')),/^0 of/);
assert.match(text(find('repair-entries')),/No repairs match/);
find('repair-clear').listeners.click();
assert.equal(search.value,'');assert.equal(room.value,'all');
assert.equal(document.activeElement,search);
assert.equal(all(find('repair-entries')).filter(n=>n.className==='repair-item').length,REPAIR_BENCH.length);
assert(find('repair-clear').disabled);
""")

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_completed_matches_are_visible_without_changing_disclosure_memory(self) -> None:
        self.run_node_checks(r"""
const showBench=()=>{root.replaceChildren();renderRepairBench(root);};
const find=id=>document.getElementById(id);
showBench();let disclosure=all(root).find(n=>n.tag==='details');
assert.equal(disclosure.open,false);
const completed=REPAIR_BENCH.find(item=>item.id==='R1');
find('repair-search').value=completed.id;find('repair-search').listeners.input();
find('repair-room').value='The front page';find('repair-room').listeners.change();
showBench();
assert.equal(find('repair-search').value,completed.id);
assert.equal(find('repair-room').value,'The front page');
assert(!all(root).some(n=>n.tag==='details'));
assert(text(find('repair-entries')).includes(completed.title));
find('repair-clear').listeners.click();
assert.equal(all(root).find(n=>n.tag==='details').open,false);
let currentDisclosure=all(root).find(n=>n.tag==='details');
currentDisclosure.open=true;currentDisclosure.listeners.toggle();
showBench();assert(all(root).find(n=>n.tag==='details').open);
// An old node's queued toggle must not overwrite the current preference.
disclosure.isConnected=false;disclosure.open=false;disclosure.listeners.toggle();
showBench();assert(all(root).find(n=>n.tag==='details').open);
// Explicitly seeking completed repairs does not erase the open preference either.
find('repair-status').value='done';find('repair-status').listeners.change();
assert(!all(root).some(n=>n.tag==='details'));
find('repair-clear').listeners.click();
assert(all(root).find(n=>n.tag==='details').open);
""")

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_exact_repair_number_and_affected_area_search(self) -> None:
        self.run_node_checks(r"""
renderRepairBench(root);
const find=id=>document.getElementById(id);
const search=find('repair-search');
function lookup(query) {
  search.value=query;search.listeners.input();
  return all(find('repair-entries')).filter(n=>n.className==='repair-item')
    .map(n=>all(n).find(child=>child.tag==='strong').textContent.split(' ')[0]).join(' ');
}
assert.equal(lookup(' r6 '),'R6');
assert.equal(lookup('6'),'R6');
assert.equal(lookup('1'),'R1');
assert.equal(lookup('R999'),'');
assert.equal(lookup('front page wrapped links'),'R6');
find('repair-status').value='open';find('repair-status').listeners.change();
assert.equal(lookup('1'),'');
find('repair-room').value='The Tool Shed';find('repair-room').listeners.change();
assert.equal(lookup('6'),'');
assert.equal(lookup('70'),'R70');
""")

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_status_combines_with_search_room_and_clear(self) -> None:
        self.run_node_checks(r"""
renderRepairBench(root);
const find=id=>document.getElementById(id);
const rows=()=>all(find('repair-entries')).filter(n=>n.className==='repair-item');
for(const status of ['open','done']) {
  find('repair-status').value=status;find('repair-status').listeners.change();
  const expected=REPAIR_BENCH.filter(item=>item.open===(status==='open'));
  assert.equal(rows().length,expected.length);
  assert(!all(root).some(n=>n.tag==='details'));
  assert(!find('repair-clear').disabled);
  assert(rows().every(row=>text(row).includes(status==='open'?' · Open':' · Done')));
}
const completed=REPAIR_BENCH.find(item=>item.id==='R1');
find('repair-room').value='The front page';find('repair-room').listeners.change();
find('repair-search').value=completed.title;find('repair-search').listeners.input();
assert.equal(rows().length,1);assert(text(rows()[0]).includes(completed.id));
find('repair-status').value='open';find('repair-status').listeners.change();
assert.equal(rows().length,0);assert.match(text(find('repair-results')),/^0 of/);
find('repair-clear').listeners.click();
assert.equal(find('repair-status').value,'all');assert.equal(find('repair-room').value,'all');
assert.equal(find('repair-search').value,'');assert.equal(document.activeElement,find('repair-search'));
assert.equal(rows().length,REPAIR_BENCH.length);assert(find('repair-clear').disabled);
""")

    @unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
    def test_live_refresh_preserves_keyboard_focus_and_text_selection(self) -> None:
        self.run_node_checks(r"""
Element.prototype.setSelectionRange=function(start,end,direction){
  Object.assign(this,{selectionStart:start,selectionEnd:end,selectionDirection:direction});
};
roomPanel=()=>{root.replaceChildren();renderRepairBench(root);};
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
roomPanel();const find=id=>document.getElementById(id);
let search=find('repair-search');search.value='front';search.listeners.input();
search.focus();search.setSelectionRange(1,4,'backward');refreshView();
assert.notEqual(find('repair-search'),search);
assert.equal(document.activeElement,find('repair-search'));
assert.equal(find('repair-search').value,'front');
assert.equal(find('repair-search').selectionStart,1);
assert.equal(find('repair-search').selectionEnd,4);
assert.equal(find('repair-search').selectionDirection,'backward');
find('repair-room').focus();refreshView();
assert.equal(document.activeElement,find('repair-room'));
find('repair-status').value='done';find('repair-status').listeners.change();
find('repair-status').focus();refreshView();
assert.equal(document.activeElement,find('repair-status'));
assert.equal(find('repair-status').value,'done');
assert(!all(root).some(n=>n.tag==='details'));
""")

    def run_node_checks(self, checks: str) -> None:
        result = subprocess.run(
            ["node", "-e", HARNESS + "\nvm.runInContext(" + repr(checks) + ",ctx);",
             str(HOUSE_JS), str(ROOT / "site" / "projects.json")],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
