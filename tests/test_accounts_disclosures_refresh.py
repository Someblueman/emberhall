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
receiving().open=true;receiving().listeners.toggle();
recent().open=true;recent().listeners.toggle();
summaryOf(receiving()).focus();
refreshView(false);
assert.equal(receiving().open,true,'receiving row stays open after refresh');
assert.equal(recent().open,true,'recent-work row stays open after refresh');
assert.equal(claims().open,false,'claims row stays closed');
assert.equal(models().open,false,'models row stays closed');
assert.equal(document.activeElement,summaryOf(receiving()),'receiving summary keeps focus');
summaryOf(recent()).focus();
refreshView(true);
assert.equal(recent().open,true,'recent-work row stays open after record refresh');
assert.equal(receiving().open,true,'receiving row stays open after record refresh');
assert.equal(document.activeElement,summaryOf(recent()),'recent-work summary keeps focus');
receiving().open=false;receiving().listeners.toggle();
refreshView(false);
assert.equal(receiving().open,false,'closed receiving row stays closed');
assert.equal(recent().open,true,'recent-work row unaffected by receiving closing');
`,context);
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
