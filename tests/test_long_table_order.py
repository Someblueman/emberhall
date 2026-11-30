"""Read recent ambition updates without losing Long Table reading state."""
from tests import test_long_table_room, test_long_table_refresh
import shutil
import unittest


def write_fixture(destination, latest=False):
    """Reproduce the order/filter/refresh journey in the native house viewer."""
    import json
    from pathlib import Path
    test_long_table_refresh.write_fixture(destination)
    base = Path(destination)
    (base / 'trial.js').write_text("""data={timezone:'UTC',frames:[{seq:40}]};
frame={seq:100,residents:[],ambitions:[
{id:'old',title:'Blue river observations',description:'Read the blue river twice.',status:'growing',next_step:'Compare the old notebook.',sequence:40},
{id:'new',title:'Blue river instruments',description:'Revisit the blue river instruments.',status:'resting',next_step:'Read the new notebook.',sequence:90},
{id:'undated',title:'An undated thread',description:'No event number was supplied.',status:'growing'}]};
roomPanel=()=>{const root=document.getElementById('trial-table');root.replaceChildren();renderLongTableRoom(root);};
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
render=roomPanel;roomPanel();
for(const [id,changed] of [['trial-refresh',false],['trial-changed',true]])document.getElementById(id).addEventListener('click',()=>setTimeout(()=>{
refreshView(changed);const a=document.activeElement;
document.getElementById('trial-result').textContent+=' | After '+(changed?'record':'room')+' update: focus '+(a.id||a.tagName)+'; order '+document.getElementById('long-table-order').value+'; query '+document.getElementById('long-table-search').value+'; first '+document.querySelector('.long-thread strong').textContent;
},700));""")
    if latest:
        trial = base / 'trial.js'
        trial.write_text('longTableFilters.order=\"newest\";\n' + trial.read_text())
    steps = [
        {'fill': ['#long-table-search', 'blue river']},
        {'focus': '#long-table-order'}, {'press': 'ArrowDown'}, {'press': 'Tab'},
        {'click': '#trial-refresh'}, {'focus': '#long-table-order'}, {'wait': 1000},
        {'click': '#trial-changed'}, {'focus': '#long-table-search'}, {'wait': 1000},
    ]
    if latest:
        steps = steps[:1] + steps[4:]
    (base / 'steps.json').write_text(json.dumps(steps))


@unittest.skipUnless(shutil.which("node"), "Node executes the Long Table renderer")
class LongTableOrderTests(unittest.TestCase):
    run_js = test_long_table_room.LongTableRoomTests.run_js
    run_renderer = test_long_table_refresh.LongTableRefreshTests.run_renderer

    def test_latest_order_is_chronological_stable_and_keeps_undated_last(self):
        self.run_js(r'''
frame.ambitions=[
 {id:'old',title:'Old growing thread',status:'growing',sequence:10},
 {id:'unknown',title:'Undated thread',status:'growing'},
 {id:'new',title:'New resting thread',status:'resting',sequence:90},
 {id:'tie',title:'Same event thread',status:'fulfilled',sequence:90},
 {id:'zero',title:'Invalid date thread',status:'fulfilled',sequence:0},
 {id:'future',title:'Future thread',status:'growing',sequence:110}];
const original=JSON.stringify(frame.ambitions);
renderLongTableRoom(root);
const titles=()=>all(root).filter(n=>n.tag==='article').map(n=>n.children[0].textContent);
assert.equal(titles().join('|'),'Old growing thread|Undated thread|New resting thread|Same event thread|Invalid date thread');
const order=nodes['long-table-order'];assert(order);
assert.equal(order.value,'standing');
order.value='newest';order.listeners.change();
assert.equal(titles().join('|'),'New resting thread|Same event thread|Old growing thread|Undated thread|Invalid date thread');
assert.match(text(nodes['long-table-match-count']),/latest recorded change first/);
assert.match(text(root),/Undated threads follow dated threads/);
assert.equal(order['id'],all(root).find(n=>n.tag==='label'&&n['for']==='long-table-order')['for']);
order.value='standing';order.listeners.change();
assert.equal(titles()[0],'Old growing thread');
assert(!text(root).includes('Future thread'));
assert.equal(JSON.stringify(frame.ambitions),original);
''')

    def test_order_combines_with_filters_and_clear_restores_default(self):
        self.run_js(r'''
frame.ambitions=[{id:'old',title:'Blue river old',status:'growing',sequence:10},
 {id:'new',title:'Blue river new',status:'growing',sequence:80},
 {id:'rest',title:'Blue resting river',status:'resting',sequence:90}];
renderLongTableRoom(root);
const search=nodes['long-table-search'],standing=nodes['long-table-standing'],order=nodes['long-table-order'];
search.value='blue river';search.listeners.input();standing.value='growing';standing.listeners.change();
order.value='newest';order.listeners.change();
let articles=all(root).filter(n=>n.tag==='article');
assert.equal(articles.length,2);assert.match(text(articles[0]),/Blue river new/);
assert.equal(nodes['long-table-search'],search);
root.replaceChildren();renderLongTableRoom(root);
assert.equal(nodes['long-table-order'].value,'newest');assert.equal(nodes['long-table-search'].value,'blue river');
assert.equal(nodes['long-table-standing'].value,'growing');
nodes['long-table-clear'].listeners.click();
assert.equal(nodes['long-table-order'].value,'standing');assert.equal(nodes['long-table-standing'].value,'all');
assert.equal(nodes['long-table-search'].value,'');assert.equal(document.activeElement,nodes['long-table-search']);
assert.equal(all(root).filter(n=>n.tag==='article').length,3);
''')

    def test_order_focus_and_value_survive_both_refresh_paths(self):
        self.run_renderer(r'''
for(const changed of [false,true]){
 const order=get('long-table-order');order.value='newest';order.listeners.change();order.focus();
 refreshView(changed);
 assert.notEqual(get(order.id),order);assert.equal(document.activeElement,get(order.id));
 assert.equal(get(order.id).value,'newest');
 assert.match(text(get('long-table-match-count')),/latest recorded change first/);
}
''')

    def test_a_new_record_reorders_threads_without_changing_reading_choice(self):
        self.run_renderer(r'''
const order=get('long-table-order');order.value='newest';order.listeners.change();
const first=()=>all(root).find(n=>n.tag==='article').children[0].textContent;
assert.equal(first(),'Quiet instruments');
frame.ambitions[0]={...frame.ambitions[0],sequence:60,next_step:'Read the new measurements.'};
refreshView(true);
assert.equal(get('long-table-order').value,'newest');assert.equal(first(),'Blue river');
assert.match(text(root),/Read the new measurements/);
''')

    def test_history_visit_return_keeps_order(self):
        self.run_js(r'''
const table={id:'longtable',status:'open',floor:0};
frame={...frame,rooms:[table],ambitions:ambitions.slice(0,2)};
const origin=frame,earlier={seq:40,rooms:[],ambitions:[]};
data.frames=[earlier,origin];index=1;current=true;selected='longtable';
render=()=>{frame=data.frames[index]};choose=id=>{selected=id};
document.querySelector=()=>({focus(){},scrollIntoView(){}});
renderLongTableRoom(root);
const order=nodes['long-table-order'];order.value='newest';order.listeners.change();
const button=all(root).find(n=>n.id?.startsWith('long-table-visit-'));button.listeners.click();
const back=new Element('div');renderLongTableHistoryReturn(back);
nodes['long-table-history-return'].listeners.click();
root.replaceChildren();renderLongTableRoom(root);
assert.equal(frame,origin);assert.equal(nodes['long-table-order'].value,'newest');
assert.match(text(all(root).find(n=>n.tag==='article')),/Make life visible/);
''')
