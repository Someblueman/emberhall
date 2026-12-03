"""An open Desk letter survives the actual refresh path without changing frames."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from tests.test_gallery_room import HARNESS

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


@unittest.skipUnless(shutil.which('node'), 'Node executes the Desk renderer')
class StewardDeskRefreshTests(unittest.TestCase):
    def test_letters_refresh_close_and_selected_frame(self):
        checks = r'''
data={timezone:'UTC'};
const need={id:'ask / one',status:'open',for:'The instrument',plain:'An instrument for the workshop.',
 ask:'Please provide the instrument.',author:'mica'};
frame={residents:[],shelf:{needs:[need,{...need,id:'answered',status:'granted',note:'It is ready.'}]}};
const original=JSON.stringify(frame);
root.querySelectorAll=selector=>all(root).filter(node=>node.tag===selector);
roomPanel=()=>{clearCountingContents(root);renderStewardDesk(root);};
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
render=()=>roomPanel();
const rows=cls=>all(root).filter(n=>n.className===cls);
const summary=row=>row.children.find(n=>n.tag==='summary');
const toggle=(row,open)=>{row.open=open;row.listeners.toggle?.();};
roomPanel();
const pending=rows('steward-order')[0];
pending.open=true;
summary(pending).focus();
refreshView();
assert.equal(rows('steward-order')[0].open,true,'The open state survives before toggle fires');
assert.equal(document.activeElement,summary(rows('steward-order')[0]));
rows('steward-order')[0].open=false;
refreshView(true);
assert.equal(rows('steward-order')[0].open,false,'The closed state survives before toggle fires');
toggle(rows('steward-order')[0],true);
toggle(rows('steward-ask')[0],true);
toggle(rows('steward-answered')[0],true);
toggle(rows('steward-ask')[1],true);
summary(rows('steward-ask')[0]).focus();
refreshView();
assert.equal(rows('steward-order')[0].open,true,'Reading an order must survive refresh');
assert.equal(rows('steward-ask')[0].open,true,'Reading an ask must survive refresh');
assert.equal(rows('steward-answered')[0].open,true,'The answered letters must stay visible');
assert.equal(rows('steward-ask')[1].open,true);
assert.equal(document.activeElement,summary(rows('steward-ask')[0]),'The replaced summary keeps focus');
assert.equal(JSON.stringify(frame),original);
refreshView(true);assert.equal(rows('steward-ask')[0].open,true);
assert.equal(document.activeElement,summary(rows('steward-ask')[0]));
for(const changed of [false,true]) {
  for(const file of ['STEWARD_ORDERS.md','WISHES.md']) {
    const href='https://github.com/Someblueman/emberhall/blob/main/docs/'+file;
    const sourceLink=()=>all(root).find(node=>node.tag==='a'&&node.href===href);
    const before=sourceLink();
    before.focus();
    refreshView(changed);
    assert.notEqual(sourceLink(),before,'The redraw replaced the old link');
    assert.equal(document.activeElement,sourceLink(),'Focus returns to the same source');
    assert.equal(JSON.stringify(frame),original);
  }
}
toggle(rows('steward-ask')[0],false);refreshView();assert.equal(rows('steward-ask')[0].open,false);
// A queued toggle from a detached old letter cannot undo newer reading state.
const detached=pending;detached.isConnected=false;detached.open=false;
detached.listeners.toggle();refreshView();assert.equal(rows('steward-order')[0].open,true);
// Reordering asks keeps the state attached to identity, not list position.
frame.shelf.needs.reverse();refreshView();
assert.equal(rows('steward-ask').find(row=>summary(row).id==='steward-ask-answered').open,true);
assert.equal(rows('steward-ask').find(row=>summary(row).id==='steward-ask-ask%20%2F%20one').open,false);
// Historical content comes exclusively from the selected frame.
frame.shelf.needs=[];refreshView();assert.equal(rows('steward-ask').length,0);
assert(!text(root).includes('It is ready.'));
frame.shelf.needs=[need];refreshView();assert.equal(rows('steward-ask')[0].open,false);
'''
        result = subprocess.run(
            ['node', '-e', HARNESS + '\nvm.runInContext(' + repr(checks) + ',ctx);',
             str(ROOT / 'site/house.js'), str(ROOT / 'site/projects.json')],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
