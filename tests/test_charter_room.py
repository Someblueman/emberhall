"""The Charter Room shows the founding charter on the public page."""
from pathlib import Path
import re
import shutil
import subprocess
import unittest

REPO = Path(__file__).parents[1]


def charter_headings():
    return re.findall(r"^## (.+)$", (REPO / "docs/CONSTITUTION.md").read_text(), re.M)


DOM_HEAD = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag,id=''){this.tag=tag;this.id=id;this.children=[];this.attrs={};this.listeners={};this.dataset={};this.style={};this.textContent='';this.className='';this.classList={toggle(){}};}
 appendChild(n){this.children.push(n);return n;} replaceChildren(){this.children=[];}
 setAttribute(k,v){this.attrs[k]=String(v);} removeAttribute(k){delete this.attrs[k];}
 addEventListener(k,fn){this.listeners[k]=fn;}
 focus(){document.activeElement=this;} scrollIntoView(){}
}
const all=n=>[n,...n.children.flatMap(all)],text=n=>[n.textContent,...n.children.map(text)].join(' '),nodes={};
const get=id=>Object.values(nodes).flatMap(all).find(n=>n.id===id)||nodes[id]||(nodes[id]=new Element('div',id));
const document={activeElement:null,body:new Element('body'),getElementById:get,
 createElement:t=>new Element(t),createElementNS:(_,t)=>new Element(t),
 querySelector:()=>null,querySelectorAll:()=>[]};
const window={innerHeight:900,location:{hash:''},addEventListener(){},history:{pushState(){}}};
const ctx=vm.createContext({assert,document,window,Date,URL,Intl,Element,all,text,get});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),ctx);
const run=s=>vm.runInContext(s,ctx);
'''


@unittest.skipUnless(shutil.which("node"), "Node runs the shipped renderer")
class CharterRoomTests(unittest.TestCase):
    def run_js(self, checks):
        result = subprocess.run(
            ["node", "-e", DOM_HEAD + checks, str(REPO / "site/house.js")],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_description_and_map_fact_count_the_sections(self):
        import json
        headings = charter_headings()
        self.assertEqual(len(headings), 8)
        checks = f'''
run(`
assert.equal(descriptions.charter.includes('founding charter'), true);
assert.equal(roomFact('charter'),'8 charter sections');
const expected={json.dumps(headings)};
const actual=CHARTER_SECTIONS.map(([heading])=>heading);
assert.deepEqual(actual,expected);
`);
'''
        result = subprocess.run(
            ["node", "-e", DOM_HEAD + checks, str(REPO / "site/house.js")],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_panel_shows_every_section_and_how_rules_change(self):
        self.run_js(r'''
run(`
const root=new Element('div');renderCharterRoom(root);
const body=text(root);
for (const [heading] of CHARTER_SECTIONS) assert(body.includes(heading),'missing section '+heading);
assert.match(body,/How a rule could ever change/);
assert.match(body,/Votes express judgment; they do not confer authority/);
const link=all(root).find(n=>n.id==='charter-source-text');
assert(link && link.href.endsWith('docs/CONSTITUTION.md'));
const sectionLinks=all(root).filter(n=>n.tag==='h4').flatMap(n=>n.children)
  .filter(n=>n.tag==='a');
assert.deepEqual(Array.from(sectionLinks,n=>n.href),[
  'i-the-door-is-unlocked','ii-the-record-is-common-ground',
  'iii-no-resident-can-crown-itself','iv-sleep-is-an-ordinary-part-of-life',
  'v-memory-must-earn-its-place','vi-the-workshop-serves-the-world',
  'vii-a-seed-is-not-a-suitcase','viii-say-where-the-walls-end',
].map(section=>link.href+'#'+section));
assert.equal(all(root).filter(n=>n.tag==='h4'&&!text(n).trim()).length,0);
`);
''')

    def test_cross_links_only_when_destination_is_open_in_the_viewed_moment(self):
        self.run_js(r'''
run(`
for (const [render, room, linkId] of [
  [renderCharterRoom, 'steward', 'charter-steward-link'],
  [renderStewardDesk, 'charter', 'steward-charter-link']
]) {
  for (const status of ['absent', 'construction', 'closed', 'open']) {
    frame={seq:12,rooms:status==='absent'?[]:[{id:room,status}]};
    const root=new Element('div');
    render(root);
    const link=all(root).find(node=>node.id===linkId);
    assert.equal(link?.href,status==='open'?'#room/'+room:undefined);
  }
}
`);
''')

    def test_panel_lists_active_rules_from_the_viewed_moment(self):
        self.run_js(r'''
run(`
const root=get('charter-rule-test-root');
frame={seq:12,voting:{proposals:[
  {id:'active rule',title:'A rule in force',mode:'rule',status:'enacted',rule_status:'active',
    text:'First provision.\\nSecond provision.'},
  {id:'old',title:'Early enacted rule',status:'enacted'},
  {id:'floor',title:'A new floor',mode:'floor',status:'enacted',rule_status:'active',
    text:JSON.stringify({level:1,name:'Upper landing',purpose:'A place to read.'})},
  {id:'pending',title:'Waiting for endorsement',mode:'rule',status:'pending'},
  {id:'repealed',title:'A repealed rule',mode:'rule',status:'enacted',rule_status:'repealed'},
  {id:'renovation',title:'Installed code',mode:'renovation',status:'enacted',rule_status:'installed'}
]}};
renderCharterRoom(root);
assert.match(all(root).find(node=>node.id==='charter-rules-jump').textContent,/3 active Council rules$/);
const ruleLinks=()=>[...all(root)].filter(node=>node.id.startsWith('council-proposal-'));
const permalink=get('charter-link-rule/active%20rule');
assert.equal(permalink.href,'#room/charter/rule/active%20rule');
assert.match(permalink.attrs['aria-label'],/A rule in force/);
window.location.hash=permalink.href;
assert.equal(linkedRoom(),'charter');
selected='charter';
focusRoomLink(null,null,linkedCharterRule(permalink.href));
const heading=get('charter-rule/active%20rule');
assert.equal(document.activeElement,heading);
assert.equal(heading.tabIndex,-1);
preserveRefreshPosition(()=>{root.replaceChildren();renderCharterRoom(root);});
assert.notEqual(document.activeElement,heading);
assert.equal(document.activeElement,get('charter-rule/active%20rule'));
assert.deepEqual(ruleLinks().map(node=>node.href),[
  '#council-view/proposal/active%20rule','#council-view/proposal/old','#council-view/proposal/floor'
]);
assert.match(text(root),/A rule in force/);
assert(all(root).some(node=>node.textContent==='First provision.\\nSecond provision.'));
assert.match(text(root),/Floor 1 · Upper landing/);
assert.match(text(root),/This snapshot does not include the rule wording/);
assert.doesNotMatch(text(root),/Waiting for endorsement|A repealed rule|Installed code/);

current=false;
frame={seq:4,voting:{proposals:[frame.voting.proposals[1]]}};
root.replaceChildren();renderCharterRoom(root);
assert(!all(root).some(node=>node.id.startsWith('charter-link-rule/')));
assert.match(all(root).find(node=>node.id==='charter-rules-jump').textContent,/1 active Council rule$/);
assert.deepEqual(ruleLinks().map(node=>node.href),['#council-view']);
let opened;
openCouncilRecord=(kind,id)=>{opened=[kind,id,frame.seq];};
ruleLinks()[0].listeners.click({button:0,preventDefault(){}});
assert.deepEqual(opened,['proposal','old',4]);
`);
''')

    def test_panel_distinguishes_unavailable_and_empty_rule_records(self):
        self.run_js(r'''
run(`
const root=get('charter-test-root');
frame={seq:4,council:{enacted:1}};
renderCharterRoom(root);
assert.match(text(root),/snapshot does not include the Council's rule records/);
const jump=get('charter-rules-jump');
assert.equal(jump.type,'button');
assert.match(jump.textContent,/Council rule records unavailable$/);
assert.match(get('charter-rules-heading').textContent,/latest published record/);
selected='charter';
jump.focus();
const rebuild=()=>{root.replaceChildren();renderCharterRoom(root);};
assert(!all(root).some(node=>node.id==='charter-council-link'));
preserveRefreshPosition(rebuild);
assert.notEqual(document.activeElement,jump);
assert.equal(document.activeElement,get('charter-rules-jump'));
document.activeElement.listeners.click();
assert.equal(document.activeElement,get('charter-rules-heading'));
assert.equal(document.activeElement.tabIndex,-1);
const heading=document.activeElement;
preserveRefreshPosition(rebuild);
assert.notEqual(document.activeElement,heading);
assert.equal(document.activeElement,get('charter-rules-heading'));
assert.equal(selected,'charter');
assert.equal(frame.seq,4);
current=false;
frame={seq:5,rooms:[{id:'council',status:'open'}],voting:{proposals:[]}};
preserveRefreshPosition(rebuild);
assert.equal(document.activeElement,get('charter-rules-heading'));
assert.match(document.activeElement.textContent,/at event 5/);
assert.match(text(root),/snapshot lists no active Council rules/);
assert.match(get('charter-rules-jump').textContent,/0 active Council rules$/);
const councilLink=get('charter-council-link');
assert.equal(councilLink.href,'#room/council');
councilLink.focus();
preserveRefreshPosition(rebuild);
assert.equal(document.activeElement,get('charter-council-link'));
const sectionLink=get('charter-source-i-the-door-is-unlocked');
sectionLink.focus();
preserveRefreshPosition(rebuild);
assert.notEqual(document.activeElement,sectionLink);
assert.equal(document.activeElement,get('charter-source-i-the-door-is-unlocked'));
frame.rooms=[{id:'council',status:'closed'}];
preserveRefreshPosition(rebuild);
assert(!all(root).some(node=>node.id==='charter-council-link'));
`);
''')

    def test_door_guide_sends_visitors_to_the_charter_room(self):
        self.run_js(r'''
run(`
drawHouse=()=>{};dormControls=()=>{};accounts=()=>{};shelf=()=>{};voting=()=>{};
renderCollection=()=>{};renderResidentPulse=()=>{};renderRecentGrowth=()=>{};renderLately=()=>{};lighting=()=>{};
const door={id:'door',name:'The Door',status:'open'};
const charter={id:'charter',name:'The Charter Room',status:'open'};
data={timezone:'UTC',observed_at:1000,journal_head:'head',commits:[],frames:[
 {at:1000,seq:1,event:{op:'say',actor:'r'},floors:[{level:0,name:'Ground floor'}],
  residents:[],tasks:[],scars:[],ambitions:[],runs:[],rooms:[door,charter]}]};
index=0;current=true;selected='door';selectedFloor=0;bindControls();render();
`);
run(`
const body=text(get('room-content'));
assert.match(body,/Read the charter/);
const links=all(get('room-content')).filter(n=>n.tag==='a');
assert(links.some(n=>n.href==='#room/charter'&&n.textContent.includes('Read the charter')));
`);
''')

    def test_room_panel_renders_the_charter(self):
        self.run_js(r'''
run(`
drawHouse=()=>{};dormControls=()=>{};accounts=()=>{};shelf=()=>{};voting=()=>{};
renderCollection=()=>{};renderResidentPulse=()=>{};renderRecentGrowth=()=>{};renderLately=()=>{};lighting=()=>{};
const door={id:'door',name:'The Door',status:'open'};
const charter={id:'charter',name:'The Charter Room',status:'open'};
data={timezone:'UTC',observed_at:1000,journal_head:'head',commits:[],frames:[
 {at:1000,seq:1,event:{op:'say',actor:'r'},floors:[{level:0,name:'Ground floor'}],
  residents:[],tasks:[],scars:[],ambitions:[],runs:[],rooms:[door,charter]}]};
index=0;current=true;selected='charter';selectedFloor=0;bindControls();render();
`);
run(`
const body=text(get('room-content'));
assert.match(body,/The founding charter/);
assert.match(body,/No resident can crown itself/);
assert.match(body,/Say where the walls end/);
`);
''')


if __name__ == "__main__":
    unittest.main()
