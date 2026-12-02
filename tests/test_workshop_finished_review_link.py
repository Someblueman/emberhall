"""A finished Workshop job links to the Assay Room reviews."""
import json
import shutil
import unittest

from house.public_history import decode
from tests.test_workshop_ui import ROOT, RendererMixin


@unittest.skipUnless(shutil.which("node"), "Node executes the actual renderer")
class WorkshopFinishedReviewLinkTests(RendererMixin, unittest.TestCase):
    def load(self):
        return decode(json.loads((ROOT / "site/history.json").read_text()))

    def test_done_task_links_to_assay_when_open(self):
        fixture = self.load()
        self.run_renderer(r"""
data=fixture;data.frames.forEach(f=>{f.scars=f.scars.map(s=>({...data.scars[s.id],...s}));});
index=data.frames.length-1;frame=data.frames[index];current=true;
frame.rooms=[{id:'workshop',name:'Workshop',status:'open',floor:0},{id:'assay',name:'Assay Room',status:'open',floor:0}];
roomPanel();
workshopState.selectedId='witness-review';roomPanel();
assert.equal(workshopTasks(data.frames,frame,frame.at).find(t=>t.id==='witness-review').state,'done');
const link=$('workshop-review-link');
assert(link,'finished task shows a review link');
assert.equal(link.href,'#room/assay');
assert.match(link.attrs['aria-label'],/witness-review|Keep the founding boundary/);
""", fixture=fixture)

    def test_done_task_hides_link_when_assay_not_open(self):
        fixture = self.load()
        self.run_renderer(r"""
data=fixture;data.frames.forEach(f=>{f.scars=f.scars.map(s=>({...data.scars[s.id],...s}));});
index=data.frames.length-1;frame=data.frames[index];current=true;
frame.rooms=[{id:'workshop',name:'Workshop',status:'open',floor:0},{id:'assay',name:'Assay Room',status:'closed',floor:0}];
roomPanel();
workshopState.selectedId='witness-review';roomPanel();
assert.equal($('workshop-review-link'),null);
""", fixture=fixture)

    def test_unfinished_task_hides_link(self):
        fixture = self.load()
        self.run_renderer(r"""
data=fixture;data.frames.forEach(f=>{f.scars=f.scars.map(s=>({...data.scars[s.id],...s}));});
index=data.frames.length-1;frame=data.frames[index];current=true;
frame.rooms=[{id:'workshop',name:'Workshop',status:'open',floor:0},{id:'assay',name:'Assay Room',status:'open',floor:0}];
roomPanel();
const model=workshopTasks(data.frames,frame,frame.at);
const open=model.find(t=>t.state!=='done');
assert(open,'an unfinished task exists in the fixture');
workshopState.selectedId=open.id;roomPanel();
assert.equal($('workshop-review-link'),null);
""", fixture=fixture)
