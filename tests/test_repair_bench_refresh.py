"""Repair Bench keyboard readers retain their actual item across updates (R77)."""
import json
from pathlib import Path
import shutil
import unittest

from tests.house_page_stage import DEFAULT_HOUSE_JS, node_available, run_stage

ROOT = Path(__file__).resolve().parents[1]


def write_fixture(destination):
    """Write an offline component trial for the fixed channel's native viewer."""
    base = Path(destination)
    base.mkdir(parents=True, exist_ok=False)
    source = (ROOT / 'site/house.js').read_text()
    tail = 'refresh();\nsetInterval(watch,10000);\n'
    assert source.endswith(tail)
    (base / 'renderer.js').write_text(source[:-len(tail)])
    shutil.copyfile(ROOT / 'site/house.css', base / 'house.css')
    (base / 'visit.html').write_text('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Repair Bench keyboard trial</title><link rel="stylesheet" href="house.css"><body><main style="max-width:60rem;margin:auto;padding:20px"><h1>Controlled Repair Bench trial</h1><p>Actual renderer with a local sample; no public record or external requests.</p><button id="trial-refresh">Schedule room update</button><button id="trial-changed">Schedule record update</button><p id="trial-result" role="status">Ready</p><div id="trial-bench"></div></main><script src="renderer.js"></script><script src="trial.js"></script></body></html>''')
    (base / 'trial.js').write_text('''data={timezone:'UTC',frames:[]};frame={seq:100,at:1000,residents:[],rooms:[],tasks:[],scars:[]};current=true;selected='bench';
roomPanel=()=>{const root=document.getElementById('trial-bench');root.replaceChildren();renderRepairBench(root);};
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};render=roomPanel;roomPanel();
for(const [id,changed] of [['trial-refresh',false],['trial-changed',true]])document.getElementById(id).addEventListener('click',()=>setTimeout(()=>{refreshView(changed);const a=document.activeElement;document.getElementById('trial-result').textContent+=' | '+(changed?'record':'room')+' update: focus '+a.tagName+'#'+a.id+'; finished list open '+document.querySelector('.repair-done').open;},700));''')
    steps = [
        {'click': '.repair-done > summary'},
        {'click': '#trial-refresh'}, {'focus': '.repair-done > summary'}, {'wait': 1000},
        {'press': 'Space'}, {'press': 'Space'}, {'press': 'Tab'},
        {'click': '#trial-changed'}, {'focus': '#repair-doc-R2'}, {'wait': 1000},
        {'press': 'Shift+Tab'},
    ]
    (base / 'steps.json').write_text(json.dumps(steps))


@unittest.skipUnless(node_available(), 'Node executes the actual renderer')
class RepairBenchRefreshTests(unittest.TestCase):
    def run_renderer(self, checks, *, source=DEFAULT_HOUSE_JS):
        scenario = f'''
const root = mount('repair-bench-root');
ctx.root = root;
ctx.all = all;
ctx.get = id => document.getElementById(id);
ctx.assertUniqueIds = assertUniqueIds;
run(`
frame={{seq:100,at:1000,residents:[],rooms:[],tasks:[],scars:[]}};
data={{timezone:'UTC',frames:[frame]}};selected='bench';current=true;
roomPanel=()=>{{root.replaceChildren();renderRepairBench(root);}};render=roomPanel;
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{{}};
const rawRefreshView=refreshView;
refreshView=(...args)=>{{const out=rawRefreshView(...args);assertUniqueIds(document.body,'repair bench refresh');return out;}};
const finished=()=>all(root).find(n=>n.className==='repair-done');
const summary=()=>finished().children.find(n=>n.tag==='summary');
const linkFor=id=>all(root).find(n=>n.className==='repair-item'&&n.children[0].textContent.startsWith(id+' ')).children.find(n=>n.tag==='a');
`);
redraw('roomPanel()', {{ label: 'initial repair bench render' }});
run({json.dumps(checks)});
'''
        run_stage(scenario, source=source)

    def test_finished_heading_keeps_focus_and_closed_state_on_both_updates(self):
        self.run_renderer(r'''
for(const changed of [false,true]){
 finished().open=true;
 const old=summary();const oldDetails=finished();old.focus();refreshView(changed);
 assert(summary()!==old,'summary is replaced on refresh');
 assert.equal(old.isConnected,false,'replaced summary is detached');
 assert.equal(oldDetails.isConnected,false,'replaced finished list is detached');
 assert(document.activeElement===summary(),'finished-repair heading retains keyboard focus');
 assert.equal(finished().open,true,'finished list remains open');
 finished().open=false;summary().focus();refreshView(changed);
 assert.equal(finished().open,false,'closing remains deliberate');
 assert(document.activeElement===summary(),'closed finished-repair heading retains keyboard focus');
}
''')

    def test_document_link_keeps_same_repair_after_reordering_and_filtering(self):
        self.run_renderer(r'''
finished().open=true;finished().listeners.toggle();
for(const changed of [false,true]){
 const old=linkFor('R2');old.focus();REPAIR_BENCH.reverse();refreshView(changed);
 assert(linkFor('R2')!==old,'document link is replaced on refresh');
 assert.equal(old.isConnected,false,'replaced document link is detached');
 assert(document.activeElement===linkFor('R2'),'same document retains keyboard focus after reordering');
 assert.equal(finished().open,true);
 assert.match(linkFor('R2').href,/SITE_REPAIRS.md$/);
}
get('repair-status').value='done';get('repair-status').listeners.change();
assert.equal(finished(),undefined,'filtered results are expanded rows');
const filtered=linkFor('R2');filtered.focus();refreshView(true);
assert(document.activeElement===linkFor('R2'),'same link retains focus in filtered results');
assert.equal(get('repair-status').value,'done');
assertUniqueIds(root,'repair bench filtered ids');
''')

    def test_filter_and_clear_remember_the_live_finished_list_state(self):
        self.run_renderer(r'''
const search=get('repair-search'),clear=get('repair-clear'),status=get('repair-status');
for(const open of [true,false]){
 finished().open=open;
 search.value='R2';search.listeners.input();
 assert.equal(finished(),undefined);
 clear.listeners.click();
 assert.equal(finished().open,open,'clearing search restores the last disclosure state');
}
finished().open=true;
status.value='open';status.listeners.change();
assert.equal(finished(),undefined);
status.value='all';status.listeners.change();
assert.equal(finished().open,true,'changing status restores the last disclosure state');
''')
