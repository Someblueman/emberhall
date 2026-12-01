"""Open Accounts detail rows survive the actual refresh rebuild (R71).

Accounts is rebuilt on every house update (renderAuxiliaryViews -> accounts,
and fillCraftOutcomes replaceChildren), but its craft and per-family detail
rows had no open-state memory and their summaries had no ids, so an opened
row folded shut and summary focus dropped to the page body.
"""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node executes the actual renderer")
class AccountsDisclosuresRefreshTests(unittest.TestCase):
    def test_open_rows_and_summary_focus_survive_refresh(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.textContent='';this.attrs={};this.style={};this.dataset={};this.listeners={};
    this.classList={toggle(){},add(){},contains:()=>false};}
  appendChild(n){this.children.push(n);return n;}
  replaceChildren(){this.children=[];}
  querySelectorAll(selector){
    return all(this).filter(n=>n.tag==='details'&&selector==='details');
  }
  setAttribute(k,v){this.attrs[k]=String(v);}
  addEventListener(type,handler){this.listeners[type]=handler;}
  focus(){document.activeElement=this;}
}
const nodes={},all=n=>[n,...n.children.flatMap(all)];
const find=id=>{for(const root of Object.values(nodes)){const hit=all(root).find(n=>n.id===id);if(hit)return hit;}return null;};
const document={activeElement:null,createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag),
  getElementById:id=>find(id)||(nodes[id]||(nodes[id]=new Element('div')))};
const text=n=>[n.textContent,...n.children.map(text)].join(' ');
const context=vm.createContext({assert,document,nodes,text,all});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),context);
vm.runInContext(`
const run={agent:'codex',outcome:'success',model:'m-one',sequence:5,usage:{},
  finished_tasks:[{task:'one',sequence:6}],
  assignment:{lane:'work',reason:'balanced'}};
frame={seq:8,at:100,runs:[run],budgets:[],shelf:{projects:[]}};
const receivingRow={family:'codex',area:'source review',eligible_offers:2,receiver_finished:1,
  offers:3,unique_eligible_tasks:2,receiver_claimed:1,claimed_elsewhere:1,first_pass:1,
  reviewed_receiver_runs:1,finished_without_review:0,quota:0,open:0,closed_without_launch:0,
  unclaimed:0,readiness_changed:0,claimant_unknown:0,generation_unrecorded:0,examples:[]};
const claimsRow={family:'codex',area:'source review',eligible_claims:2,eligible_finishes:1,
  dispatches:0,finishes:1,claims:2,quota_claims:0,open_run_claims:0,unattributed_claims:0,
  first_pass:1,reviewed_runs:1,no_review_receipt:0,quota_runs:0,open_runs:0,examples:{}};
data={source_head:'s',journal_head:'h',timezone:'Europe/London',frames:[frame],
  craft:{through:8,first:1,rows:[claimsRow],unmatched_finishes:0,unmatched_reviews:0,
    receiving:{distinct_eligible_tasks:2,rows:[receivingRow],excluded_reserved:0,unconfirmed:0}}};
current=true;
lighting=drawHouse=roomPanel=renderViewContext=renderRecentGrowth=renderLately=()=>{};
const realRenderAuxiliaryViews=renderAuxiliaryViews;
renderAuxiliaryViews=()=>accounts();
render=()=>renderAuxiliaryViews();
const budgetsBox=()=>nodes['budgets'];
const bySummary=(needle)=>all(budgetsBox()).find(n=>n.tag==='details'&&text(n.children.find(c=>c.tag==='summary')||n).includes(needle));
const receiving=()=>bySummary('eligible offers finished by the receiver');
const claims=()=>bySummary('eligible claims finished');
const recent=()=>bySummary('Recent work and routing');
const models=()=>bySummary('model in use');
const summaryOf=d=>d.children.find(n=>n.tag==='summary');
accounts();
assert(receiving()&&claims()&&recent()&&models(),'all four Accounts disclosures render');
for(const d of [receiving,claims,recent,models])
  assert(summaryOf(d()).id?.startsWith('counting-'),'summary carries a counting- id for focus restore');
receiving().open=true; // Browser has not delivered the queued toggle event yet.
recent().open=true;recent().listeners.toggle();
summaryOf(receiving()).focus();
refreshView(false);
assert.equal(receiving().open,true,'pending open on receiving row survives refresh');
assert.equal(recent().open,true,'recent-work row stays open after refresh');
assert.equal(claims().open,false,'claims row stays closed');
assert.equal(models().open,false,'models row stays closed');
assert.equal(document.activeElement,summaryOf(receiving()),'receiving summary keeps focus');
summaryOf(recent()).focus();
refreshView(true);
assert.equal(recent().open,true,'recent-work row stays open after record refresh');
assert.equal(receiving().open,true,'receiving row stays open after record refresh');
assert.equal(document.activeElement,summaryOf(recent()),'recent-work summary keeps focus');
receiving().open=false; // Pending close before toggle fires.
refreshView(true);
assert.equal(receiving().open,false,'pending close on receiving row survives refresh');
assert.equal(recent().open,true,'recent-work row unaffected by receiving closing');
claims().open=true; // Pending open before craft-only panel update.
fillCraftOutcomes(all(budgetsBox()).find(n=>n.className==='craft-outcomes counting-panel'));
assert.equal(claims().open,true,'pending open survives craft-only panel rebuild');
claims().open=false; // Pending close before craft-only panel update.
fillCraftOutcomes(all(budgetsBox()).find(n=>n.className==='craft-outcomes counting-panel'));
assert.equal(claims().open,false,'pending close survives craft-only panel rebuild');
// A stale untouched copy in another panel (e.g. hidden Counting/Archive room) must not clobber a toggled row.
const hiddenRoom=document.createElement('div');
renderCraftOutcomes(hiddenRoom);
const hiddenReceiving=all(hiddenRoom).find(n=>n.tag==='details'&&text(summaryOf(n)||n).includes('eligible offers finished by the receiver'));
assert.equal(hiddenReceiving.open,false,'hidden copy starts closed');
receiving().open=true;receiving().listeners.toggle();
clearCountingContents(hiddenRoom);
accounts();
assert.equal(receiving().open,true,'untouched hidden copy does not wipe open state in Accounts');
// Pending open in a room panel itself (before toggle fires) survives clearCountingContents.
renderCraftOutcomes(hiddenRoom);
const roomClaims=all(hiddenRoom).find(n=>n.tag==='details'&&text(summaryOf(n)||n).includes('eligible claims finished'));
roomClaims.open=true;
clearCountingContents(hiddenRoom);
accounts();
assert.equal(claims().open,true,'pending open in room panel survives clearCountingContents');
// Leaving accounts-view via renderAuxiliaryViews preserves a pending close before toggle fires.
const views=[{id:'house-view',hidden:false},{id:'accounts-view',hidden:true}];
document.querySelector=sel=>sel==='.page-view:not([hidden])'?views.find(v=>!v.hidden):null;
document.querySelectorAll=()=>[];
models().open=true; // Pending open before leaving accounts-view.
realRenderAuxiliaryViews();
assert.equal(budgetsBox().children.length,0,'leaving accounts-view clears budgets');
views[0].hidden=true;views[1].hidden=false;
realRenderAuxiliaryViews();
assert.equal(models().open,true,'pending open survives leaving and returning to accounts-view');
`,context);
'''
        result = subprocess.run(
            ['node', '-e', script, str(Path(__file__).parents[1] / 'site/house.js')],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_minimal_element_without_dataset_or_query_selector(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
  constructor(){this.children=[];this.textContent='';}
  appendChild(node){this.children.push(node);return node;}
  replaceChildren(){this.children=[];}
}
const box=new Element(),document={getElementById:()=>box,createElement:()=>new Element()};
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));
const ctx=vm.createContext({document,assert});
vm.runInContext(source.slice(0,-tail.length),ctx);
vm.runInContext(`
frame={budgets:[],runs:[
  {agent:'codex',sequence:10,outcome:'success',model:'m-one',usage:{},
   assignment:{lane:'work',reason:'balanced'},finished_tasks:[{task:'t1',sequence:11}]}
]};
accounts();
accounts();
`,ctx);
assert.equal(box.children.length,4,'accounts renders cleanly with minimal Element stubs');
'''
        result = subprocess.run(
            ['node', '-e', script, str(Path(__file__).parents[1] / 'site/house.js')],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class AccountsDisclosuresSourceTests(unittest.TestCase):
    def test_helper_and_bench_entry_present(self):
        js = (Path(__file__).parents[1] / 'site/house.js').read_text()
        for needle in ('function countingDisclosure(parent,cls,key)',
                       'const countingOpen=new Set()', '{id:"R71"',
                       'receiving:', 'claims:', 'account:', ':recent', ':models'):
            self.assertTrue(needle in js, f'missing {needle!r}')


if __name__ == '__main__':
    unittest.main()
