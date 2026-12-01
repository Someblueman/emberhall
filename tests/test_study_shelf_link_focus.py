"""The Study's shelf link keeps its keyboard focus across live redraws."""
from pathlib import Path
import shutil
import subprocess
import unittest

from tests.test_gallery_room import HARNESS

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("node"), "Node executes the actual renderer")
class StudyShelfLinkFocusTests(unittest.TestCase):
    def test_both_redraw_paths_restore_focus_to_the_rebuilt_link(self):
        checks = r"""
frame={seq:8,at:100,rooms:[{id:'study',name:'Study',status:'open'}],
  runs:[],tasks:[],residents:[],scars:[]};
data={timezone:'UTC',frames:[frame]};selected='study';current=true;
for(const id of ['room-content','room-kicker','room-title','room-description'])
  nodes[id]=root.appendChild(new Element('div'));
reconcileRoomCreation=lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
render=()=>roomPanel();
roomPanel();
const shelfLink=()=>all(nodes['room-content']).find(node=>node.href==='#shelf-card');
for(const changed of [false,true]){
  const before=shelfLink();
  assert(before,'the Study links to the public shelf');
  before.focus();
  refreshView(changed);
  const after=shelfLink();
  assert(after);
  assert.notEqual(after,before,'redraw creates a new link');
  assert.equal(document.activeElement,after,'focus follows the rebuilt shelf link');
}
"""
        result = subprocess.run(
            ["node", "-e", HARNESS + "\nvm.runInContext(" + repr(checks) + ",ctx);",
             str(ROOT / "site/house.js"), str(ROOT / "site/projects.json")],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
