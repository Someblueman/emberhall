"""A Parlor history visit retains the visitor's range, pages and focus."""
import shutil
import unittest

from tests import test_long_table_room as harness


@unittest.skipUnless(shutil.which("node"), "Node runs the house renderer")
class ParlorHistoryReturnTests(unittest.TestCase):
    run_js = harness.LongTableRoomTests.run_js

    def test_return_restores_all_pages_range_and_focus_before_room_existed(self):
        self.run_js(r'''
roomPanel=()=>{};
const origin={seq:100,rooms:[{id:'parlor',status:'open',floor:1}]};
const early={seq:40,rooms:[{id:'door',status:'open'}]};
data.frames=[early,origin];frame=origin;index=1;current=true;selected='parlor';
catchupStartSeq=12;catchupPages=[2,1,3];
let chosen=null;choose=id=>{chosen=id};render=()=>{frame=data.frames[index]};
const opener=new Element('button');opener.id='catchup-jump-0-40';
const mounted=new Element('div');mounted.id='room-content';
roomPanel=()=>{root.replaceChildren();renderCatchupHistoryReturn(root)};
visitCatchupMoment(40,opener.id,'catchup-list-0');
assert.match(text(root),/Back to my catch-up/);
assert.equal(frame,early);assert.equal(catchupHistoryTrail.start,12);
assert.deepEqual(catchupHistoryTrail.pages,[2,1,3]);
// Earlier render can clamp or alter every group independently.
catchupPages=[0,0,0];catchupStartSeq=1;
renderCatchupHistoryReturn(root);
const back=nodes['catchup-history-return'];assert(back);
assert.match(text(root),/range and pages at event 100/);
back.listeners.click();
assert.equal(frame,origin);assert.equal(current,true);assert.equal(selectedFloor,1);
assert.equal(chosen,'parlor');assert.equal(catchupStartSeq,12);
assert.deepEqual(catchupPages,[2,1,3]);assert.equal(document.activeElement,opener);
assert.equal(catchupHistoryTrail,null);
''')

    def test_first_origin_survives_successive_visits_and_missing_origin_is_explicit(self):
        self.run_js(r'''
roomPanel=()=>{};
const origin={seq:100,rooms:[{id:'parlor',status:'open'}]};
const middle={seq:60,rooms:[{id:'parlor',status:'open'}]},early={seq:40,rooms:[]};
data.frames=[early,middle,origin];frame=origin;index=2;current=false;
render=()=>{frame=data.frames[index]};catchupStartSeq=null;catchupPages=[1,2,0];
visitCatchupMoment(60,'first','list');catchupPages=[0,0,0];
visitCatchupMoment(40,'second','list');
assert.equal(catchupHistoryTrail.sequence,100);assert.equal(catchupHistoryTrail.target,'first');
assert.equal(catchupHistoryTrail.start,null);assert.deepEqual(catchupHistoryTrail.pages,[1,2,0]);
data.frames=[early,middle];renderCatchupHistoryReturn(root);
assert.match(text(root),/original moment is absent/);
assert(!all(root).some(n=>n.tag==='button'));
''')

    def test_bounded_failure_success_and_publication_fence(self):
        self.run_js(r'''
data={house_id:'h',source_head:'s',journal_head:'j',history:{last_sequence:100,total_frames:100},frames:[frame]};
frame={seq:100};const identity=publicationIdentity(data);let mode='fail';
boundedNavigation={present:{identity},jump(sequence){
 if(mode==='reject')return Promise.reject(Error('unavailable'));
 if(mode==='fail')return Promise.resolve(null);
 frame={seq:sequence,rooms:[{id:'parlor',status:'open'}]};return Promise.resolve({sequence});
}};
historyNotice=()=>{};choose=()=>{};render=()=>{};roomPanel=()=>{};
const opener=new Element('button');opener.id='catchup-origin';opener.focus();
(async()=>{
 catchupStartSeq=9;catchupPages=[2,1,0];
 await visitCatchupMoment(40,opener.id,'missing');
 assert.equal(catchupHistoryTrail,null);assert.equal(document.activeElement,opener);
 mode='reject';await visitCatchupMoment(40,opener.id,'missing');assert.equal(catchupHistoryTrail,null);
 mode='ok';await visitCatchupMoment(40,opener.id,'missing');
 assert.equal(catchupHistoryTrail.sequence,100);catchupPages=[0,0,0];
 renderCatchupHistoryReturn(root);const back=nodes['catchup-history-return'];assert(back);
 mode='fail';await back.listeners.click();assert(catchupHistoryTrail);assert.equal(frame.seq,40);
 assert.deepEqual(catchupPages,[0,0,0]);
 mode='ok';await back.listeners.click();assert.equal(catchupHistoryTrail,null);
 assert.equal(frame.seq,100);assert.deepEqual(catchupPages,[2,1,0]);assert.equal(catchupStartSeq,9);
 assert.equal(document.activeElement,opener);
 await visitCatchupMoment(40,opener.id,'missing');
 boundedNavigation.present.identity={...identity,journal_head:'changed'};
 root.replaceChildren();renderCatchupHistoryReturn(root);
 assert.match(text(root),/earlier publication/);assert(!all(root).some(n=>n.tag==='button'));
})();
''')

    def test_room_panel_offers_return_without_parlor(self):
        self.run_js(r'''
for(const id of ['room-content','room-kicker','room-title','room-description','room-context']){
 const node=new Element('div');node.id=id;
}
frame={seq:40,rooms:[],residents:[],tasks:[],scars:[],runs:[],shelf:{}};
const origin={...frame,seq:100,rooms:[{id:'parlor',status:'open'}]};
data.frames=[frame,origin];selected='parlor';
catchupHistoryTrail={sequence:100,current:true,target:'old',start:1,pages:[1,0,0]};
roomPanel();assert(nodes['catchup-history-return']);
assert.match(text(nodes['room-content']),/Back to my catch-up/);
''')
