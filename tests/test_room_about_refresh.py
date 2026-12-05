"""Room disclosures and reading links survive browser refresh boundaries."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]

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
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const all=n=>[n,...n.children.flatMap(all)];
class Element {
 constructor(tag,id=''){this.tagName=tag;this.id=id;this.children=[];this.dataset={};this.attrs={};this.listeners={};this.open=false;this.textContent='';this.classList={toggle(){}};}
 appendChild(n){this.children.push(n);return n;}
 replaceChildren(){if(all(this).includes(document.activeElement))document.activeElement=body;this.children=[];}
 setAttribute(k,v){this.attrs[k]=v;} addEventListener(k,fn){this.listeners[k]=fn;}
 querySelector(s){return all(this).find(n=>n.className===s.slice(1))||null;}
 focus(options){document.activeElement=this;this.focusOptions=options;}
}
const body=new Element('body'),nodes={};
for(const id of ['room-content','room-kicker','room-title','room-description','room-context'])nodes[id]=body.appendChild(new Element('div',id));
const document={activeElement:body,createElement:t=>new Element(t),getElementById:id=>all(body).find(n=>n.id===id)||null};
const ctx=vm.createContext({document,assert,Date});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),ctx);
const run=s=>vm.runInContext(s,ctx);
run(`
// Isolate the room panel from unrelated drawing and auxiliary views. The panel,
// its record/disclosure builders and both refresh branches run unchanged.
reconcileRoomCreation=()=>{};lighting=()=>{};drawHouse=()=>{};renderViewContext=()=>{};
renderAuxiliaryViews=()=>{};renderRecentGrowth=()=>{};renderLately=()=>{};
render=()=>{frame=data.frames[index];roomPanel();};
const history=[{kind:'opened',at:900,actor:'guest',sequence:1,generation:0}];
frame={seq:1,at:1000,rooms:[{id:'quiet room',name:'Quiet room',history},{id:'second',name:'Second room',history}],residents:[],tasks:[],scars:[],runs:[]};
data={timezone:'UTC',observed_at:1000,frames:[frame],scars:{}};index=0;current=false;selected='quiet room';roomPanel();
`);
const about=()=>nodes['room-content'].querySelector('.room-about');
const history=()=>about().querySelector('.room-history');
const summary=()=>history().children[0];
assert.equal(about().open,false);assert.equal(history().open,false);
// No toggle events: native open state must be captured even before events run.
about().open=true;history().open=true;summary().focus();
const old=summary();run('refreshView();');
assert(about().open&&history().open);assert.notEqual(summary(),old);
assert.equal(document.activeElement,summary());assert.equal(summary().focusOptions.preventScroll,true);
// New snapshot contents are rebuilt rather than retaining stale descriptions.
run("data.frames=[{...frame,seq:2,rooms:frame.rooms.map(r=>({...r,purpose:'A newer description'}))}];refreshView(true);");
assert(about().open&&history().open);assert.equal(document.activeElement,summary());
assert.equal(nodes['room-description'].textContent,'A newer description');
// Switching rooms starts independently, then returning restores both levels.
run("selected='second';roomPanel();");assert(!about().open&&!history().open);
run("selected='quiet room';roomPanel();");assert(about().open&&history().open);
// A reader's close wins, including a closed parent with its history still open.
about().open=false;run('refreshView();');assert(!about().open&&history().open);
about().open=true;history().open=false;run('refreshView();');assert(about().open&&!history().open);
const outside=body.appendChild(new Element('input','outside'));outside.focus();
run('refreshView(true);');assert.equal(document.activeElement,outside);
// History may disappear in an earlier record; never focus an unrelated element.
history().open=true;summary().focus();
run("data.frames=[{...frame,rooms:frame.rooms.map(r=>({...r,history:[]}))}];refreshView(true);");
assert.equal(history(),null);assert(about().open);assert.equal(document.activeElement,body);
// About summary itself also has a stable room-scoped refresh address.
about().children[0].focus();run('refreshView();');assert.equal(document.activeElement,about().children[0]);
run(`frame.rooms.push({id:'library',name:'The Library'},{id:'charter',name:'The Charter Room'});
selected='library';roomPanel();`);
const libraryLink=all(body).find(n=>n.id.startsWith('library-doc-'));
libraryLink.focus();run('refreshView(true);');
const rebuiltLink=document.getElementById(libraryLink.id);
assert.notEqual(rebuiltLink,libraryLink);assert.equal(rebuiltLink.href,libraryLink.href);
assert.equal(document.activeElement,rebuiltLink);
run("selected='charter';roomPanel();");
document.getElementById('charter-source-text').focus();run('refreshView();');
assert.equal(document.activeElement,document.getElementById('charter-source-text'));
outside.focus();run('refreshView(true);');assert.equal(document.activeElement,outside);
console.log('Both refresh paths preserve room reading state and focus.');
'''


@unittest.skipUnless(shutil.which('node'), 'Node executes actual renderer')
class RoomAboutRefreshTests(unittest.TestCase):
    def test_open_room_descriptions_survive_updates(self):
        result = subprocess.run(['node', '-e', SCRIPT, str(ROOT/'site/house.js')],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
