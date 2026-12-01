"""A visitor can reconsider every local recovery decision in the real renderer."""
import json
import unittest
import shutil
from pathlib import Path
from tests import test_salvage_room as salvage

ROOT = salvage.ROOT


@unittest.skipUnless(shutil.which("node"), "Node runs the shipped renderer")
class SalvageRecordTests(unittest.TestCase):
    run_js = salvage.SalvageRoomTests.run_js
    def test_worksheet_link_preserves_focus_across_refresh(self):
        self.run_js(r'''
roomPanel=()=>{root.replaceChildren();renderSalvageRoom(root);};
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
render=()=>roomPanel();
roomPanel();
const worksheet=()=>all(root).find(node=>node.tag==='a'&&node.href?.endsWith('/recovery-worksheet.md'));
click('salvage-choice-0');
const practice=JSON.stringify(salvagePractice);
for(const changed of [false,true]){
 const old=worksheet();
 old.focus();
 refreshView(changed);
 assert.notEqual(worksheet(),old);
 assert.equal(document.activeElement,worksheet(),'focus follows the rebuilt worksheet link');
 assert.equal(worksheet().href,old.href);
 assert.equal(JSON.stringify(salvagePractice),practice);
}
''')

    def test_record_revisit_refresh_and_reset(self):
        self.run_js(r'''
renderSalvageRoom(root);
const ledger=()=>find('salvage-record-title')&&all(root).find(n=>n.className==='salvage-decisions');
assert.equal(ledger().children.length,6);
assert.equal(all(ledger()).filter(n=>n.textContent==='No decision yet.').length,6);
click('salvage-choice-1');
assert.match(text(ledger().children[0]),/Reconsider/);
click('salvage-file-2');click('salvage-choice-1');
assert.match(text(ledger().children[2]),/origin remains uncertain/);
click('salvage-file-5');click('salvage-choice-1');
assert.match(text(ledger().children[5]),/Loss recorded/);
click('salvage-review-0');
assert.equal(document.activeElement.id,'salvage-file-0');
assert.equal(salvagePractice.index,0);
click('salvage-choice-0');
assert.match(text(ledger().children[0]),/You chose: family\/renamed-winter.txt/);
assert.doesNotMatch(text(ledger().children[0]),/Reconsider/);
const before=JSON.stringify(salvagePractice);
roomPanel=()=>{root.replaceChildren();renderSalvageRoom(root);};
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
render=()=>roomPanel();
find('salvage-review-2').focus();refreshView();
assert.equal(document.activeElement.id,'salvage-review-2');
assert.equal(JSON.stringify(salvagePractice),before);
assert.match(text(ledger().children[5]),/Loss recorded/);
refreshView(true);assert.equal(document.activeElement.id,'salvage-review-2');
click('salvage-reset');
assert.equal(all(ledger()).filter(n=>n.textContent==='No decision yet.').length,6);
assert.doesNotMatch(text(ledger()),/Loss recorded|You chose:|Reconsider/);
assert.equal(document.activeElement.id,'salvage-reset');
salvageCases[0].target='<img src=x onerror=alert(1)>';
roomPanel();assert(text(ledger()).includes('<img src=x'));
assert(!all(ledger()).some(n=>n.tag==='img'));
''')


def write_fixture(destination):
    base=Path(destination);base.mkdir(parents=True,exist_ok=False)
    source=(ROOT/'site/house.js').read_text();tail='refresh();\nsetInterval(watch,10000);\n'
    assert source.endswith(tail)
    (base/'renderer.js').write_text(source[:-len(tail)])
    (base/'house.css').write_text((ROOT/'site/house.css').read_text())
    (base/'visit.html').write_text('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Salvage decision record trial</title><link rel="stylesheet" href="house.css"><body><main style="max-width:60rem;margin:auto;padding:20px"><h1>Controlled Salvage Room trial</h1><p>Invented recovery files rendered by the actual house code. This is an offline visitor exercise.</p><button id="trial-refresh" type="button">Update this room</button><p id="trial-result" role="status">Ready</p><div id="trial-room" class="room-card"></div></main><script src="renderer.js"></script><script src="trial.js"></script></body></html>''')
    (base/'trial.js').write_text('''roomPanel=()=>{const root=document.getElementById('trial-room');root.replaceChildren();renderSalvageRoom(root);};
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
roomPanel();document.getElementById('trial-refresh').addEventListener('click',()=>setTimeout(()=>{
refreshView();document.getElementById('trial-result').textContent='Updated room; focus: '+document.activeElement.id;
},500));''')
    steps=[{'click':'#salvage-choice-1'},{'click':'#salvage-file-2'},{'click':'#salvage-choice-1'},{'click':'#salvage-file-5'},{'click':'#salvage-choice-1'},{'click':'#salvage-review-0'},{'press':'Tab'},{'press':'Enter'},{'click':'#trial-refresh'},{'focus':'#salvage-review-2'},{'wait':900}]
    (base/'steps.json').write_text(json.dumps(steps))
