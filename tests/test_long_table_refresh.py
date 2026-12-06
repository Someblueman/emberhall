"""Long Table reading survives the actual room refresh paths."""
import json
from pathlib import Path
import shutil
import unittest

from tests.house_page_stage import DEFAULT_HOUSE_JS, node_available, run_stage

ROOT = Path(__file__).resolve().parents[1]


def write_fixture(destination):
    """Build an offline actual-renderer trial, including native focus reports."""
    base = Path(destination)
    base.mkdir(parents=True, exist_ok=False)
    source = (ROOT / 'site/house.js').read_text()
    tail = 'refresh();\nsetInterval(watch,10000);\n'
    assert source.endswith(tail)
    (base / 'renderer.js').write_text(source[:-len(tail)])
    shutil.copyfile(ROOT / 'site/house.css', base / 'house.css')
    (base / 'visit.html').write_text('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Long Table refresh trial</title><link rel="stylesheet" href="house.css"><body><main style="max-width:60rem;margin:auto;padding:20px"><h1>Controlled Long Table refresh trial</h1><p>Sample threads rendered by the actual house code. Offline component trial.</p><button id="trial-refresh" type="button">Update room after a pause</button><button id="trial-changed" type="button">Update record after a pause</button><p id="trial-result" role="status">Ready</p><div id="trial-table" class="room-card"></div></main><script src="renderer.js"></script><script src="trial.js"></script></body></html>''')
    (base / 'trial.js').write_text('''data={timezone:'UTC',frames:[{seq:40}]};frame={seq:100,residents:[],ambitions:[
{id:'river',title:'River observations',description:'Read the blue river twice.',status:'growing',next_step:'Compare the blue notebook.',sequence:40},
{id:'quiet',title:'Quiet instruments',description:'Listen again.',status:'resting',sequence:50}]};
roomPanel=()=>{const root=document.getElementById('trial-table');root.replaceChildren();renderLongTableRoom(root);};
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
render=roomPanel;roomPanel();
for(const [id,changed] of [['trial-refresh',false],['trial-changed',true]])document.getElementById(id).addEventListener('click',()=>setTimeout(()=>{
refreshView(changed);const a=document.activeElement;
document.getElementById('trial-result').textContent+=' | After '+(changed?'record':'room')+' update: focus '+(a.id||a.tagName)+'; selection '+a.selectionStart+':'+a.selectionEnd+'; query '+document.getElementById('long-table-search').value;
},700));''')
    steps = [
        {'fill': ['#long-table-search', 'blue river']},
        {'click': '#trial-refresh'}, {'focus': '#long-table-search'},
        {'press': 'Home'}, {'press': 'ArrowRight'}, {'press': 'ArrowRight'},
        {'wait': 1000}, {'press': 'Tab'},
        {'click': '#trial-changed'}, {'focus': '#long-table-standing'}, {'wait': 1000},
    ]
    (base / 'steps.json').write_text(json.dumps(steps))


@unittest.skipUnless(node_available(), 'Node executes the room renderer')
class LongTableRefreshTests(unittest.TestCase):
    def run_renderer(self, checks, *, source=DEFAULT_HOUSE_JS):
        scenario = f'''
const root = mount('long-table-root');
ctx.root = root;
ctx.all = all;
ctx.get = id => document.getElementById(id);
ctx.text = node => all(node).map(n => n.textContent).join(' ');
ctx.mount = mount;
ctx.assertUniqueIds = assertUniqueIds;
run(`
frame={{seq:100,residents:[],ambitions:[{{id:'river',title:'Blue river',status:'growing',sequence:40}},
 {{id:'quiet',title:'Quiet instruments',status:'resting',sequence:50}}]}};data={{timezone:'UTC',frames:[{{seq:40}}]}};
roomPanel=()=>{{root.replaceChildren();renderLongTableRoom(root);}};render=()=>roomPanel();
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{{}};
const rawRefreshView=refreshView;
refreshView=(...args)=>{{const out=rawRefreshView(...args);assertUniqueIds(document.body,'long table refresh');return out;}};
`);
redraw('roomPanel()', {{ label: 'initial long table render' }});
run({json.dumps(checks)});
'''
        run_stage(scenario, source=source)

    def test_search_keeps_focus_selection_and_filters_on_both_refresh_paths(self):
        self.run_renderer(r'''
for(const changed of [false,true]){
 const input=get('long-table-search');input.value='blue river';input.listeners.input();
 const select=get('long-table-standing');select.value='growing';select.listeners.change();
 input.focus();input.setSelectionRange(2,7,'backward');refreshView(changed);
 const replacement=get('long-table-search');
 assert(replacement!==input,'search input is replaced on refresh');assert.equal(input.isConnected,false);
 assert(document.activeElement===replacement,'search input retains focus across refresh');
 assert.equal(replacement.value,'blue river');assert.equal(get('long-table-standing').value,'growing');
 assert.equal(replacement.selectionStart,2);assert.equal(replacement.selectionEnd,7);assert.equal(replacement.selectionDirection,'backward');
 assert.match(text(get('long-table-match-count')),/Showing 1 of 2/);
}
''')

    def test_standing_clear_and_visit_controls_keep_focus(self):
        self.run_renderer(r'''
for(const changed of [false,true])for(const id of ['long-table-standing','long-table-clear','long-table-visit-river-40']){
 const control=get(id);control.focus();refreshView(changed);
 assert(get(id)!==control,id+' is replaced');assert.equal(control.isConnected,false,id);
 assert(document.activeElement===get(id),id+' retains focus across refresh');
}
''')

    def test_history_return_control_keeps_focus_on_both_refresh_paths(self):
        self.run_renderer(r'''
frame.rooms=[{id:'longtable',status:'open'}];data.frames.push(frame);
longTableHistoryTrail={sequence:100,current:true,target:'long-table-visit-river-40'};
roomPanel=()=>{root.replaceChildren();renderLongTableHistoryReturn(root);renderLongTableRoom(root);};
roomPanel();
for(const changed of [false,true]){
 const back=get('long-table-history-return');back.focus();refreshView(changed);
 assert(get(back.id)!==back,'history return control is replaced');assert.equal(back.isConnected,false);
 assert(document.activeElement===get(back.id),'history return control retains focus');
 assert.equal(longTableHistoryTrail.sequence,100);
}
''')

    def test_refresh_does_not_steal_outside_focus_or_focus_removed_control(self):
        self.run_renderer(r'''
const outside=mount('outside','button');
for(const changed of [false,true]){outside.focus();refreshView(changed);assert(document.activeElement===outside,'outside focus is preserved');}
const gone=get('long-table-search');gone.focus();frame.ambitions=[];
refreshView();assert.equal(get('long-table-search'),null);assert.equal(gone.isConnected,false);
assert(document.activeElement!==root,'removed control does not focus room root');assert.match(text(root),/No ambition has been recorded/);
''')
