"""Room disclosures and reading links survive browser refresh boundaries."""
from pathlib import Path
import unittest

from tests.house_page_stage import node_available, run_stage


def write_about_fixture(destination, renderer_source, changed=True):
    """Freeze a labelled native-reader trial with one scheduled real refresh."""
    import json
    from tests.test_name_tag_layout import write_fixture
    destination = Path(destination)
    write_fixture(destination, residents=3)
    renderer = destination.with_suffix('.js')
    renderer.write_bytes(Path(renderer_source).read_bytes())
    page = destination.read_text().replace('../site/house.js', renderer.name)
    page = page.replace('window.fetch=async url=>{', """tagFixture.frames[0].rooms.find(r=>r.id==='archive').history=[{kind:'opened',at:1000,actor:'fixture-0',sequence:1,generation:0,purpose:'A controlled earlier room description.'}];
window.fetch=async url=>{""")
    probe = r'''<section style="padding:16px"><button id="schedule-refresh">Schedule a house update</button><p id="refresh-check">Waiting.</p></section><script>
window.addEventListener('load',()=>{
 const result=document.getElementById('refresh-check');
 const state=()=>['about='+!!document.querySelector('.room-about')?.open,'history='+!!document.querySelector('.room-history')?.open,'focus='+document.activeElement.tagName+'#'+document.activeElement.id].join('; ');
 document.getElementById('schedule-refresh').onclick=()=>setTimeout(()=>{
  const before=state();refreshView(CHANGED);result.textContent='Before: '+before+'. After: '+state()+'.';
 },800);
 document.addEventListener('keyup',e=>{if(e.key===' ')setTimeout(()=>{result.textContent+=' Space: '+state()+'.';},0);});
});</script>'''
    destination.write_text(page.replace('</body>', probe.replace('CHANGED', str(changed).lower())+'</body>'))
    steps = destination.with_suffix('.steps.json')
    steps.write_text(json.dumps([
        {'click': '#room-link-archive'}, {'click': '.room-about > summary'},
        {'click': '.room-history > summary'}, {'click': '#schedule-refresh'},
        {'focus': '.room-history > summary'}, {'wait': 1200}, {'press': 'Space'}]))
    return steps


SCRIPT = r'''
const {body} = document;
redraw(`
// Isolate the room panel from unrelated drawing and auxiliary views. The panel,
// its record/disclosure builders and both refresh branches run unchanged.
reconcileRoomCreation=()=>{};lighting=()=>{};drawHouse=()=>{};renderViewContext=()=>{};
renderAuxiliaryViews=()=>{};renderRecentGrowth=()=>{};renderLately=()=>{};
render=()=>{frame=data.frames[index];roomPanel();};
const history=[{kind:'opened',at:900,actor:'guest',sequence:1,generation:0}];
frame={seq:1,at:1000,rooms:[{id:'quiet room',name:'Quiet room',history},{id:'second',name:'Second room',history}],residents:[],tasks:[],scars:[],runs:[]};
data={timezone:'UTC',observed_at:1000,frames:[frame],scars:{}};index=0;current=false;selected='quiet room';roomPanel();
`);
const about=()=>document.getElementById('room-content').querySelector('.room-about');
const history=()=>about().querySelector('.room-history');
const summary=()=>history().children[0];
assert.equal(about().open,false);assert.equal(history().open,false);
// No toggle events: native open state must be captured even before events run.
about().open=true;history().open=true;summary().focus();
const old=summary();redraw('refreshView();');
assert(about().open&&history().open);assert.notEqual(summary(),old);
assert.equal(document.activeElement,summary());assert.equal(summary().focusOptions.preventScroll,true);
// New snapshot contents are rebuilt rather than retaining stale descriptions.
redraw("data.frames=[{...frame,seq:2,rooms:frame.rooms.map(r=>({...r,purpose:'A newer description'}))}];refreshView(true);");
assert(about().open&&history().open);assert.equal(document.activeElement,summary());
assert.equal(document.getElementById('room-description').textContent,'A newer description');
// Switching rooms starts independently, then returning restores both levels.
redraw("selected='second';roomPanel();");assert(!about().open&&!history().open);
redraw("selected='quiet room';roomPanel();");assert(about().open&&history().open);
// A reader's close wins, including a closed parent with its history still open.
about().open=false;redraw('refreshView();');assert(!about().open&&history().open);
about().open=true;history().open=false;redraw('refreshView();');assert(about().open&&!history().open);
const outside = mount('outside', 'input');
outside.focus();
redraw('refreshView(true);');assert.equal(document.activeElement,outside);
// History may disappear in an earlier record; never focus an unrelated element.
history().open=true;summary().focus();
redraw("data.frames=[{...frame,rooms:frame.rooms.map(r=>({...r,history:[]}))}];refreshView(true);");
assert.equal(history(),null);assert(about().open);assert.equal(document.activeElement,body);
// About summary itself also has a stable room-scoped refresh address.
about().children[0].focus();redraw('refreshView();');assert.equal(document.activeElement,about().children[0]);
redraw(`frame.rooms.push({id:'library',name:'The Library'},{id:'charter',name:'The Charter Room'});
selected='library';roomPanel();`);
const libraryLink=all(body).find(n=>n.id.startsWith('library-doc-'));
libraryLink.focus();redraw('refreshView(true);');
const rebuiltLink=document.getElementById(libraryLink.id);
assert.notEqual(rebuiltLink,libraryLink);assert.equal(rebuiltLink.href,libraryLink.href);
assert.equal(document.activeElement,rebuiltLink);
redraw("selected='charter';roomPanel();");
document.getElementById('charter-source-text').focus();redraw('refreshView();');
assert.equal(document.activeElement,document.getElementById('charter-source-text'));
outside.focus();redraw('refreshView(true);');assert.equal(document.activeElement,outside);
console.log('Both refresh paths preserve room reading state and focus.');
'''


@unittest.skipUnless(node_available(), 'Node executes actual renderer')
class RoomAboutRefreshTests(unittest.TestCase):
    def test_open_room_descriptions_survive_updates(self):
        run_stage(
            SCRIPT,
            mount=('room-content', 'room-kicker', 'room-title', 'room-description', 'room-context'),
        )
