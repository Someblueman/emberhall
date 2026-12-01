"""Council readers keep their place when a live record advances (R68)."""
import json
from pathlib import Path
import shutil
import unittest

from tests import test_council_room_links as council

SETUP = council.SETUP



def write_fixture(destination, renderer=None):
    """Build a controlled, network-free trial for the house native viewer."""
    root = Path(__file__).resolve().parents[1]
    base = Path(destination)
    base.mkdir(parents=True, exist_ok=False)
    source = Path(renderer or root / 'site/house.js').read_text()
    tail = 'refresh();\nsetInterval(watch,10000);\n'
    assert source.endswith(tail)
    (base / 'renderer.js').write_text(source[:-len(tail)])
    (base / 'house.css').write_text((root / 'site/house.css').read_text())
    (base / 'visit.html').write_text('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Council reading trial</title><link rel="stylesheet" href="house.css"><body><main style="max-width:60rem;margin:auto;padding:20px"><h1>Council proposal reading trial</h1><p>Controlled sample using the actual renderer.</p><button id="trial-refresh">Receive a new record</button><button id="trial-unchanged">Check the same record</button><p id="trial-result" role="status">Ready</p><div id="room-content"></div></main><script src="renderer.js"></script><script src="trial.js"></script></body></html>''')
    (base / 'trial.js').write_text('''data={timezone:'UTC'};current=true;selected='council';
const person={name:'Sample author',agent:'codex',id:'sample'};
frame={seq:10,at:1000,residents:[],voting:{choices:[],proposals:Array.from({length:12},(_,i)=>({id:'p'+i,title:'Proposal '+i,author:person,mode:'rule',status:'pending',stale:false,endorsements:[],text:'Sample words',reason:'Sample reason'}))}};
roomPanel=()=>{document.getElementById('room-content').replaceChildren();renderCouncilRoom(document.getElementById('room-content'));};render=roomPanel;
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};roomPanel();
function update(changed){setTimeout(()=>{if(changed)frame={...frame,seq:frame.seq+1};refreshView(changed);
document.getElementById('trial-result').textContent='Record '+frame.seq+'; focus: '+document.activeElement.id;},500);}
document.getElementById('trial-refresh').onclick=()=>update(true);
document.getElementById('trial-unchanged').onclick=()=>update(false);''')
    steps = [{'click':'#council-next'}, {'click':'#trial-refresh'},
             {'focus':'#council-proposal-p6'}, {'wait':900},
             {'click':'#trial-unchanged'}, {'focus':'#council-proposal-p6'}, {'wait':900}]
    (base / 'steps.json').write_text(json.dumps(steps))


@unittest.skipUnless(shutil.which('node'), 'Node executes the actual renderer')
class CouncilLivePagingTests(unittest.TestCase):
    run_renderer = council.CouncilRoomLinksTests.run_renderer

    def test_live_updates_keep_page_and_focus_both_refresh_paths(self):
        self.run_renderer(SETUP + r"""
// Real DOM lookup returns null for a removed link; the shared harness creates stubs.
const lookup=document.getElementById;
document.getElementById=id=>id.startsWith('council-proposal-')?byId(nodes['room-content'],id)||null:lookup(id);
current=true;
frame.voting.proposals=Array.from({length:12},(_,i)=>proposal('p'+i,'Proposal '+i));
draw();link('council-next').dispatch('click');
roomPanel=draw;render=draw;
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
link('council-proposal-p6').focus();
frame={...frame,seq:3};refreshView(true);
assert.match(text(nodes['room-content']),/6–10 of 12 active proposals/);
assert.equal(document.activeElement,link('council-proposal-p6'));
frame={...frame,seq:4};refreshView(false);
assert.match(text(nodes['room-content']),/6–10 of 12 active proposals/);
assert.equal(document.activeElement,link('council-proposal-p6'));
// Newly arriving proposals can move the focused record onto another page.
link('council-proposal-p2').focus();
frame.voting.proposals.push(proposal('new','New proposal'));
frame={...frame,seq:5};refreshView(true);
assert.match(text(nodes['room-content']),/11–13 of 13 active proposals/);
assert.equal(document.activeElement,link('council-proposal-p2'));
// If the focused proposal disappears, the list receives focus instead of body.
frame.voting.proposals=frame.voting.proposals.filter(p=>p.id!=='p2');
frame={...frame,seq:6};refreshView(true);
assert.equal(document.activeElement,link('council-active-proposals'));
assert.match(text(nodes['room-content']),/11–12 of 12 active proposals/);
""")

    def test_pager_focus_falls_back_when_proposal_pages_disappear(self):
        self.run_renderer(SETUP + r"""
const lookup=document.getElementById;
document.getElementById=id=>id.startsWith('council-')?link(id)||null:lookup(id);
current=true;
frame.voting.proposals=Array.from({length:12},(_,i)=>proposal('p'+i,'Proposal '+i));
draw();link('council-next').dispatch('click');
roomPanel=draw;render=draw;
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
link('council-next').focus();
frame={...frame,seq:3};refreshView(true);
assert.equal(document.activeElement,link('council-next'),'enabled pager keeps focus');
frame.voting.proposals=frame.voting.proposals.slice(0,6);
frame={...frame,seq:4};refreshView(true);
assert(link('council-next').disabled,'page two is now the last page');
assert.equal(document.activeElement,link('council-active-proposals'),'disabled pager falls back to the list');
link('council-previous').focus();
frame.voting.proposals=frame.voting.proposals.slice(0,5);
frame={...frame,seq:5};refreshView(true);
assert.equal(document.activeElement,link('council-active-proposals'),'hidden pager falls back to the list');

frame.voting.proposals.push(proposal('new','New proposal'));
draw();link('council-next').focus();
frame.voting.proposals=[];
frame={...frame,seq:6};refreshView(false);
assert.equal(document.activeElement,link('council-room-summary'),'empty list falls back to the summary');
assert.match(document.activeElement.textContent,/0 active proposals/);
""")

    def test_history_resets_and_live_records_do_not_leak_into_history(self):
        self.run_renderer(SETUP + r"""
current=true;
frame.voting.proposals=Array.from({length:12},(_,i)=>proposal('p'+i,'Proposal '+i));
draw();link('council-next').dispatch('click');
frame={...frame,seq:3};draw();
assert.match(text(nodes['room-content']),/6–10 of 12 active proposals/);
current=false;draw();
assert.match(text(nodes['room-content']),/1–5 of 12 active proposals/);
link('council-next').dispatch('click');frame={...frame,seq:1};draw();
assert.match(text(nodes['room-content']),/1–5 of 12 active proposals/);
link('council-next').dispatch('click');current=true;draw();
assert.match(text(nodes['room-content']),/1–5 of 12 active proposals/);
frame.voting.proposals=[];draw();assert.equal(councilRoomState.page,0);
assert(!link('council-active-proposals'));
""")


if __name__ == '__main__':
    unittest.main()
