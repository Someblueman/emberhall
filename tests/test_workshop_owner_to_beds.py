"""Follow a Workshop owner into the resident directory at the same moment."""
import shutil
import unittest

from tests.test_workshop_ui import RendererMixin


@unittest.skipUnless(shutil.which("node"), "Node executes the actual renderer")
class WorkshopOwnerToBedsTests(RendererMixin, unittest.TestCase):
    def test_opens_exact_owner_and_keeps_the_history_moment(self):
        self.run_renderer(r'''
draw([{id:'draft',title:'Draft the plan',status:'claimed',owner:'z-owner',until:2000}]);
const moment=frame;
moment.rooms.push({id:'bedroom',name:'The Beds',status:'open'});
const resident=(id,name)=>({id,name,agent:'codex',room:'workshop'});
moment.residents=[...Array.from({length:6},(_,i)=>resident('r'+i,'Earlier '+i)),
  resident('a-other','Willow'),resident('z-owner','Willow')];
data.frames=[moment,{...moment,seq:11,residents:[]}];
drawHouse=()=>{};dormControls=()=>{};
bedsState={query:'unrelated',agent:'muse',presence:'asleep',room:'room:bedroom',page:0,open:'a-other'};
workshopState.selectedId='draft';roomPanel();
$('workshop-owner-in-beds').click();
assert.equal(selected,'bedroom');
assert.equal(frame,moment);assert.equal(current,false);
assert.equal(bedsState.page,1);
assert.equal($('beds-person-a-other').open,false);
assert.equal($('beds-person-z-owner').open,true);
assert.equal(document.activeElement.id,'beds-name-z-owner');
assert(document.activeElement.scrolled);
''')

    def test_omits_action_without_a_recorded_destination(self):
        self.run_renderer(r'''
draw([{id:'draft',title:'Draft the plan',status:'claimed',owner:'reader',until:2000}]);
workshopState.selectedId='draft';
const beds={id:'bedroom',name:'The Beds',status:'closed'};
frame.rooms.push(beds);
frame.residents.push({id:'reader',name:'Willow',agent:'codex',room:'workshop'});
roomPanel();assert.equal($('workshop-owner-in-beds'),null);
beds.status='open';frame.residents=[];
roomPanel();assert.equal($('workshop-owner-in-beds'),null);
''')
