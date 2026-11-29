"""A drawing refresh preserves a keyboard visitor's room control."""
from pathlib import Path
import shutil
import subprocess
import unittest
from tests.test_drawing_inputs import HARNESS

ROOT = Path(__file__).resolve().parents[1]
TRIAL = r'''
const body=new Element('body');document.activeElement=body;
Object.defineProperty(Element.prototype,'id',{get(){return this.attrs.id||'';}});
Element.prototype.contains=function(node){return flatten(this).includes(node);};
Element.prototype.querySelector=function(selector){return flatten(this).find(n=>`[id="${n.attrs.id}"]`===selector)||null;};
Element.prototype.focus=function(options){document.activeElement=this;this.focusOptions=options;};
const replace=Element.prototype.replaceChildren;
Element.prototype.replaceChildren=function(){if(this.contains(document.activeElement))document.activeElement=body;replace.call(this);};
run(`data={name:'Focus fixture',frames:[],scars:[]};current=false;
 frame={seq:1,at:1000,rooms:['door','workshop'].map(id=>({id,name:id})),
 residents:[],runs:[],scars:[],tasks:[],council:{pending:0},lessons:0};data.frames=[frame];drawHouse();`);
const room=()=>flatten(nodes.house).find(n=>n.attrs.id==='room-map-workshop');
const original=room();original.focus();run('drawHouse();');
assert.notEqual(room(),original,'drawing really replaces the control');
assert(document.activeElement===room(),'focus follows the replacement room');
assert.equal(document.activeElement.focusOptions.preventScroll,true);
// Repeat with changed snapshot contents rather than retaining a stale element.
run('frame={...frame,seq:2};drawHouse();');assert(document.activeElement===room());
const outside=new Element('input');outside.focus();run('drawHouse();');
assert(document.activeElement===outside,'outside controls retain focus');
room().focus();run("frame.rooms=frame.rooms.filter(r=>r.id!=='workshop');drawHouse();");
assert(document.activeElement===body,'a removed room does not select an unrelated room');
console.log('room focus survives replacement; outside and removed-room behavior preserved');
'''

@unittest.skipUnless(shutil.which('node'), 'Node executes actual drawing code')
class DrawingFocusTests(unittest.TestCase):
    def test_redraw_keeps_existing_room_focus_without_stealing_focus(self):
        result = subprocess.run(['node', '-e', HARNESS + TRIAL, str(ROOT/'site/house.js')],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
