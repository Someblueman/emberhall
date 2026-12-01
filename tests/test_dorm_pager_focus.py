"""The Beds pager keeps keyboard focus when its available pages change."""

from pathlib import Path
import shutil
import subprocess
import unittest

from tests.test_drawing_inputs import HARNESS

ROOT = Path(__file__).resolve().parents[1]
TRIAL = r'''
const body=new Element('body');
const nav=new Element('nav');
body.appendChild(nav);
nav.setAttribute('id','room-nav');
document.activeElement=body;
document.getElementById=id=>flatten(body).find(node=>node.attrs.id===id)||null;
document.createElement=tag=>new Element(tag);
Element.prototype.before=function(node){body.children.unshift(node);};
Element.prototype.focus=function(){if(!this.disabled)document.activeElement=this;};
Object.defineProperty(Element.prototype,'id',{
 get(){return this.attrs.id||'';},
 set(value){this.setAttribute('id',value);}
});
Object.defineProperty(Element.prototype,'disabled',{
 get(){return this.isDisabled===true;},
 set(value){
  this.isDisabled=value;
  if(value&&document.activeElement===this)document.activeElement=body;
 }
});
run(`
 selected='bedroom';
 frame={rooms:[{id:'bedroom',floor:0}],residents:[]};
 const setBeds=count=>{
  frame={...frame,residents:Array.from({length:count},()=>({room:'bedroom',pose:'sleeping'}))};
 };
 drawHouse=()=>{dormPage=dormView(frame,dormPage).page;};
 roomPanel=()=>{};
 render=()=>{drawHouse();dormControls();};
 setBeds(13);render();
`);
const get=id=>document.getElementById(id);
const next=get('dorm-next'),previous=get('dorm-previous');
next.focus();
next.listeners.click();
assert.equal(document.activeElement,next,'enabled button keeps focus');
run('setBeds(12);refreshView(true);');
assert.equal(document.activeElement,previous,'a formerly available next page moves focus to Previous');
run('setBeds(6);refreshView(true);');
assert.equal(document.activeElement,get('dorm-pager'),'one-page pager keeps focus on its group');
assert.equal(get('dorm-pager').attrs.tabindex,'-1');
nav.focus();
run('setBeds(7);refreshView(true);');
assert.equal(document.activeElement,nav,'updates do not steal outside focus');
next.focus();
next.listeners.click();
assert.equal(document.activeElement,previous,'paging to the last page still moves focus');
previous.listeners.click();
assert.equal(document.activeElement,next,'paging to the first page still moves focus');
'''


@unittest.skipUnless(shutil.which('node'), 'Node executes the renderer')
class DormPagerFocusTests(unittest.TestCase):
    def test_focus_survives_refresh_that_disables_a_page_button(self):
        result = subprocess.run(
            ['node', '-e', HARNESS + TRIAL, str(ROOT / 'site/house.js')],
            capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
