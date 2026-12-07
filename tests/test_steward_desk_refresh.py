"""An open Desk letter survives the actual refresh path without changing frames."""
import json
from pathlib import Path
import unittest

from tests.house_page_stage import DEFAULT_HOUSE_JS, node_available, run_stage

ROOT = Path(__file__).resolve().parents[1]


def write_fixture(destination):
    """Prepare an isolated native Desk trial and steps in a disposable directory."""
    base = Path(destination)
    base.mkdir(parents=True, exist_ok=False)
    source=(ROOT / 'site/house.js').read_text(); tail='refresh();\nsetInterval(watch,10000);\n'
    assert source.endswith(tail)
    (base/'house.css').write_text((ROOT / 'site/house.css').read_text())
    (base/'renderer.js').write_text(source[:-len(tail)])
    (base/'visit.html').write_text('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Desk refresh trial</title><link rel="stylesheet" href="house.css"><body><main style="max-width:60rem;margin:auto;padding:20px"><h1>Controlled Desk refresh trial</h1><p>Sample letters rendered by the actual house code. This is an offline trial.</p><button id="trial-refresh" type="button">Update the room after a pause</button><p id="trial-result" role="status">Ready</p><div id="trial-desk" class="room-card"></div></main><script src="renderer.js"></script><script src="trial.js"></script></body></html>''')
    (base/'trial.js').write_text('''data={timezone:'UTC'};frame={residents:[],shelf:{needs:[
    {id:'instrument',status:'open',for:'Sample instrument',plain:'An instrument for the workshop.',ask:'Please provide an instrument for careful measurements.',author:'trial',unlocks:'Measurements another reader can repeat.'},
    {id:'answered',status:'granted',for:'Sample library',plain:'Access to a research library.',ask:'Please provide library access.',note:'Access is ready.',author:'trial'}]}};
    roomPanel=()=>{const root=document.getElementById('trial-desk');clearCountingContents(root);renderStewardDesk(root);};
    lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
    roomPanel();document.getElementById('trial-refresh').addEventListener('click',()=>setTimeout(()=>{
    refreshView();const root=document.getElementById('trial-desk');
    document.getElementById('trial-result').textContent='After refresh: '+root.querySelectorAll('details[open]').length+' open letters; focus: '+(document.activeElement.id||document.activeElement.tagName);
    },500));''')
    steps=[{'click':'.steward-order summary'},{'click':'.steward-ask summary'},{'click':'.steward-answered > summary'},{'click':'.steward-answered .steward-ask summary'},{'click':'#trial-refresh'},{'focus':'.steward-answered .steward-ask summary'},{'wait':900}]
    (base/'steps.json').write_text(json.dumps(steps))


@unittest.skipUnless(node_available(), 'Node executes the Desk renderer')
class StewardDeskRefreshTests(unittest.TestCase):
    def run_renderer(self, checks, *, source=DEFAULT_HOUSE_JS):
        scenario = f'''
const root = mount('steward-desk-root');
ctx.root = root;
run(`
data={{timezone:'UTC'}};
const need={{id:'ask / one',status:'open',for:'The instrument',plain:'An instrument for the workshop.',
 ask:'Please provide the instrument.',author:'mica'}};
frame={{residents:[],shelf:{{needs:[need,{{...need,id:'answered',status:'granted',note:'It is ready.'}}]}}}};
roomPanel=()=>{{clearCountingContents(root);renderStewardDesk(root);}};
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{{}};
render=()=>roomPanel();
`);
const text = node => all(node).map(n => n.textContent).join(' ');
const rows = cls => all(root).filter(n => n.className === cls);
const summary = row => row.children.find(n => n.tag === 'summary');
redraw('roomPanel()', {{ label: 'initial desk render' }});
{checks}
'''
        run_stage(scenario, source=source)

    def test_letters_refresh_close_and_selected_frame(self):
        self.run_renderer(r'''
const original = run('JSON.stringify(frame)');
const [latest, pending] = rows('steward-order');
assert.equal(latest.open, true, 'The latest order is readable on entry');
assert.equal(pending.open, false, 'Older orders start folded');
toggle(pending, true, { deliver: false });
focus(summary(pending));
redraw('refreshView()', { label: 'desk pending open refresh' });
assert.equal(rows('steward-order')[1].open, true, 'The open state survives before toggle fires');
assert(document.activeElement === summary(rows('steward-order')[1]), 'The order summary keeps focus');
assert.equal(pending.isConnected, false, 'replaced order disclosure is detached');

toggle(rows('steward-order')[0], false, { deliver: false });
redraw('refreshView(true)', { label: 'desk pending close refresh' });
assert.equal(rows('steward-order')[0].open, false, 'The closed state survives before toggle fires');
run('clearCountingContents(root);');
redraw('roomPanel()', { label: 'desk return after closing latest order' });
assert.equal(rows('steward-order')[0].open, false, 'Returning keeps the latest order folded');

toggle(rows('steward-order')[0], true);
toggle(rows('steward-ask')[0], true);
toggle(rows('steward-answered')[0], true);
toggle(rows('steward-ask')[1], true);
focus(summary(rows('steward-ask')[0]));
redraw('refreshView()', { label: 'desk open letters refresh' });
assert.equal(rows('steward-order')[0].open, true, 'Reading an order must survive refresh');
assert.equal(rows('steward-ask')[0].open, true, 'Reading an ask must survive refresh');
assert.equal(rows('steward-answered')[0].open, true, 'The answered letters must stay visible');
assert.equal(rows('steward-ask')[1].open, true);
assert(document.activeElement === summary(rows('steward-ask')[0]), 'The replaced summary keeps focus');
assert.equal(run('JSON.stringify(frame)'), original);

redraw('refreshView(true)', { label: 'desk changed refresh' });
assert.equal(rows('steward-ask')[0].open, true);
assert(document.activeElement === summary(rows('steward-ask')[0]), 'The replaced summary keeps focus after changed refresh');

for (const changed of [false, true]) {
  for (const file of ['STEWARD_ORDERS.md', 'WISHES.md']) {
    const href = 'https://github.com/Someblueman/emberhall/blob/main/docs/' + file;
    const sourceLink = () => all(root).find(node => node.tag === 'a' && node.href === href);
    const before = sourceLink();
    focus(before);
    redraw(`refreshView(${changed})`, { label: `desk source link ${file} (${changed})` });
    assert(sourceLink() !== before, 'The redraw replaced the old link');
    assert.equal(before.isConnected, false, 'replaced source link is detached');
    assert(document.activeElement === sourceLink(), 'Focus returns to the same source');
    assert.equal(run('JSON.stringify(frame)'), original);
  }
}

toggle(rows('steward-ask')[0], false);
redraw('refreshView()', { label: 'desk closed ask refresh' });
assert.equal(rows('steward-ask')[0].open, false);

// A queued toggle from a detached old letter cannot undo newer reading state.
assert.equal(latest.isConnected, false, 'detached old order stays disconnected');
toggle(latest, false);
redraw('refreshView()', { label: 'desk detached toggle guard' });
assert.equal(rows('steward-order')[0].open, true);
// Even after leaving the room, a late detached toggle must not clear remembered state.
run('clearCountingContents(root);');
toggle(latest, false);
redraw('renderStewardDesk(root)', { label: 'desk return after detached toggle' });
assert.equal(rows('steward-order')[0].open, true, 'late detached toggle after leaving Desk cannot close remembered order');

// Reordering asks keeps the state attached to identity, not list position.
run('frame.shelf.needs.reverse();');
redraw('refreshView()', { label: 'desk reversed asks refresh' });
assert.equal(rows('steward-ask').find(row => summary(row).id === 'steward-ask-answered').open, true);
assert.equal(rows('steward-ask').find(row => summary(row).id === 'steward-ask-ask%20%2F%20one').open, false);

// Historical content comes exclusively from the selected frame.
run('frame.shelf.needs = [];');
redraw('refreshView()', { label: 'desk empty needs refresh' });
assert.equal(rows('steward-ask').length, 0);
assert(!text(root).includes('It is ready.'));
run('frame.shelf.needs = [need];');
redraw('refreshView()', { label: 'desk restored need refresh' });
assert.equal(rows('steward-ask')[0].open, false);
''')

    def test_order_search_survives_refresh_without_changing_letters(self):
        self.run_renderer(r'''
const visible = () => rows('steward-order').filter(row => !row.hidden);
const search = () => document.getElementById('steward-order-search');
const status = () => all(root).find(node => node.getAttribute('role') === 'status').textContent;
function typeOrderQuery(value) {
    search().value = value;
    search().dispatchEvent('input');
}
const count = visible().length;
const currentLetter = summary(visible()[0]).textContent;
assert.equal(search().getAttribute('aria-controls'), 'steward-order-list');
toggle(visible()[0], false);
typeOrderQuery('  OPENCODE   allowance ');
assert.deepEqual(visible().map(row => summary(row).textContent), ['Models (30 November)']);
assert.equal(status(), `Showing 1 of ${count} standing orders.`);
assert.equal(rows('steward-ask').filter(row => !row.hidden).length, 2);
assert.equal(rows('steward-wish').filter(row => !row.hidden).length, 6);
search().focus();
search().setSelectionRange(2, 10, 'backward');
redraw('refreshView(true)', { label: 'desk search survives record refresh' });
assert.equal(document.activeElement, search());
assert.equal(search().value, '  OPENCODE   allowance ');
assert.deepEqual([search().selectionStart, search().selectionEnd, search().selectionDirection], [2, 10, 'backward']);
assert.equal(visible().length, 1);
typeOrderQuery('missing order topic');
assert.equal(visible().length, 0);
assert.equal(status(), 'No standing orders match your search.');
typeOrderQuery('');
assert.equal(visible().length, count);
assert.equal(status(), `Showing ${count} of ${count} standing orders.`);
assert.equal(summary(visible()[0]).textContent, currentLetter);
assert.equal(visible()[0].open, false);
''')
