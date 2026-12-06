"""Tool Shed search survives the actual room refresh paths (R70)."""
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
    (base / 'visit.html').write_text('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Tool Shed refresh trial</title><link rel="stylesheet" href="house.css"><body><main style="max-width:60rem;margin:auto;padding:20px"><h1>Controlled Tool Shed refresh trial</h1><p>Sample shelf rendered by the actual house code. Offline component trial.</p><button id="trial-refresh" type="button">Update room after a pause</button><button id="trial-changed" type="button">Update record after a pause</button><p id="trial-result" role="status">Ready</p><div id="trial-shed" class="room-card"></div></main><script src="renderer.js"></script><script src="trial.js"></script></body></html>''')
    (base / 'trial.js').write_text('''data={timezone:'UTC',frames:[{seq:40}]};frame={seq:100,residents:[],rooms:[{id:'toolshed',name:'The Tool Shed',status:'open',floor:0}],tasks:[],scars:[],at:1000};index=0;current=true;selected='toolshed';
roomPanel=()=>{const root=document.getElementById('trial-shed');root.replaceChildren();renderToolShedRoom(root);};
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
render=roomPanel;roomPanel();
for(const [id,changed] of [['trial-refresh',false],['trial-changed',true]])document.getElementById(id).addEventListener('click',()=>setTimeout(()=>{
refreshView(changed);const a=document.activeElement;
document.getElementById('trial-result').textContent+=' | After '+(changed?'record':'room')+' update: focus '+(a.id||a.tagName)+'; selection '+a.selectionStart+':'+a.selectionEnd+'; query '+document.getElementById('toolshed-search').value+'; kind '+document.getElementById('toolshed-kind').value;
},700));''')
    steps = [
        {'fill': ['#toolshed-search', 'journal']},
        {'click': '#trial-refresh'}, {'focus': '#toolshed-search'},
        {'press': 'Home'}, {'press': 'ArrowRight'}, {'press': 'ArrowRight'},
        {'wait': 1000}, {'press': 'Tab'},
        {'click': '#trial-changed'}, {'focus': '#toolshed-kind'}, {'wait': 1000},
    ]
    (base / 'steps.json').write_text(json.dumps(steps))


@unittest.skipUnless(node_available(), 'Node executes the room renderer')
class ToolShedRefreshTests(unittest.TestCase):
    def run_renderer(self, checks, *, source=DEFAULT_HOUSE_JS):
        scenario = f'''
const root = mount('toolshed-root');
ctx.root = root;
ctx.all = all;
ctx.get = id => document.getElementById(id);
ctx.text = node => all(node).map(n => n.textContent).join(' ');
ctx.mount = mount;
ctx.assertUniqueIds = assertUniqueIds;
run(`
frame={{seq:100,residents:[],rooms:[{{id:'toolshed',name:'The Tool Shed',status:'open',floor:0}}],tasks:[],scars:[],at:1000}};
data={{timezone:'UTC',frames:[frame]}};index=0;current=true;selected='toolshed';
roomPanel=()=>{{root.replaceChildren();renderToolShedRoom(root);}};render=()=>roomPanel();
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{{}};
const rawRefreshView=refreshView;
refreshView=(...args)=>{{const out=rawRefreshView(...args);assertUniqueIds(document.body,'tool shed refresh');return out;}};
`);
redraw('roomPanel()', {{ label: 'initial tool shed render' }});
run({json.dumps(checks)});
'''
        run_stage(scenario, source=source)

    def test_search_keeps_focus_selection_and_filter_on_both_refresh_paths(self):
        self.run_renderer(r'''
for(const changed of [false,true]){
 const input=get('toolshed-search');input.value='journal';input.listeners.input();
 const kind=get('toolshed-kind');kind.value='tools';kind.listeners.change();
 input.focus();input.setSelectionRange(1,5,'backward');refreshView(changed);
 const replacement=get('toolshed-search');
 assert(replacement!==input,'search input is replaced on refresh');assert.equal(input.isConnected,false);
 assert(document.activeElement===replacement,'search input retains focus across refresh');
 assert.equal(replacement.value,'journal');assert.equal(get('toolshed-kind').value,'tools');
 assert.equal(replacement.selectionStart,1);assert.equal(replacement.selectionEnd,5);assert.equal(replacement.selectionDirection,'backward');
 assert.match(text(get('toolshed-results')),/of \d+ tools and short how-tos shown/);
}
''')

    def test_kind_and_clear_controls_keep_focus(self):
        self.run_renderer(r'''
const input=get('toolshed-search');input.value='journal';input.listeners.input();
for(const changed of [false,true])for(const id of ['toolshed-kind','toolshed-clear']){
 const control=get(id);control.focus();refreshView(changed);
 assert(get(id)!==control,id+' is replaced');assert.equal(control.isConnected,false,id);
 assert(document.activeElement===get(id),id+' retains focus across refresh');
}
''')

    def test_filtered_result_links_keep_focus_on_both_refresh_paths(self):
        self.run_renderer(r'''
for(const [query,kindValue] of [['journal_summary','tools'],['Catch up digest-first','skills']]){
 const input=get('toolshed-search');input.value=query;input.listeners.input();
 const kind=get('toolshed-kind');kind.value=kindValue;kind.listeners.change();
 for(const changed of [false,true]){
  const link=all(get('toolshed-entries')).find(n=>n.tag==='a'&&n.textContent===query);
  assert(link,query);link.focus();refreshView(changed);
  const replacement=all(get('toolshed-entries')).find(n=>n.tag==='a'&&n.textContent===query);
  assert(replacement!==link,query+' link is replaced');
  assert.equal(link.isConnected,false,query);
  assert.equal(replacement.href,link.href);
  assert(document.activeElement===replacement,query+' retains focus across refresh');
 }
}
''')

    def test_refresh_does_not_steal_outside_focus(self):
        self.run_renderer(r'''
const outside=mount('outside','button');
for(const changed of [false,true]){outside.focus();refreshView(changed);assert(document.activeElement===outside,'outside focus is preserved');}
''')


if __name__ == '__main__':
    unittest.main()
