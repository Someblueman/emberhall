"""The independent guard survives a renderer that never initializes."""
from pathlib import Path
import re
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("node"), "Node exercises the isolated guard")
class RendererFailureTests(unittest.TestCase):
    def test_failure_routes_and_successful_content(self):
        page = (ROOT / "site/index.html").read_text()
        guard = re.search(r'<script id="renderer-failure-guard">(.*?)</script>', page, re.S)[1]
        script = r'''
const vm=require('node:vm'),assert=require('node:assert/strict');
const source=process.argv[1];
function setup({mounted=true,drawn=false,recovery=false,focused=false}={}) {
 const events={},classes=new Set(),reloadButton={};let focus=0,reloaded;
 const renderer={src:'https://example.invalid/house.js?v=1'};
 let scrolled=0;
 const refuge={hidden:true,focus(){focus++;},scrollIntoView(){scrolled++;}};
 const skip={href:'#house-view'};
 const document={
  getElementById(id){return ({'house-renderer':renderer,
   'renderer-failure':mounted?refuge:null,'renderer-reload':reloadButton,
   'record-load':{hidden:!recovery},'skip-content':skip})[id];},
  querySelector(){return drawn?{}:null;},
  activeElement:{closest(){return focused?{}:null;}},
  body:{classList:{add(c){classes.add(c);}}},
  addEventListener(k,fn,capture){events[k]=fn;if(k==='click')assert.equal(capture,true);}
 };
 const location={
  href:'https://example.invalid/emberhall/?edition=latest#room/gallery',
  reload(){reloaded=this.href;}
 };
 const window={location,addEventListener(k,fn,capture){assert.equal(capture,true);events[k]=fn;}};
 vm.runInNewContext(source,{document,window});
 return {events,renderer,refuge,classes,skip,reloadButton,
  focus:()=>focus,reloaded:()=>reloaded,mount(){mounted=true;},
  skipClick(target=skip){
   let prevented=false, stopped=false;
   events.click?.({target,preventDefault(){prevented=true;},stopImmediatePropagation(){stopped=true;}});
   return {prevented,stopped,scrolled};
  }};
}
// A resource error can precede the body; settlement waits for parsed markup.
let x=setup({mounted:false});x.events.error({target:x.renderer});
assert.equal(x.refuge.hidden,true);x.mount();x.events.DOMContentLoaded();
assert.equal(x.refuge.hidden,false);assert(x.classes.has('renderer-unavailable'));
assert.equal(x.skip.href,'#renderer-failure');assert.equal(x.focus(),0);
// The renderer may already have installed its own handler that targets a now-hidden view.
assert.deepEqual(x.skipClick({}),{prevented:false,stopped:false,scrolled:0});
assert.deepEqual(x.skipClick(),{prevented:true,stopped:true,scrolled:1});
assert.equal(x.focus(),1);
assert.equal(x.reloadButton.href,'https://example.invalid/emberhall/?edition=latest#room/gallery');
x.reloadButton.onclick({ctrlKey:true,preventDefault(){assert.fail('modified activation was intercepted');}});
assert.equal(x.reloaded(),undefined);
let prevented=false;
x.reloadButton.onclick({preventDefault(){prevented=true;}});
assert(prevented);
assert.equal(x.reloaded(),'https://example.invalid/emberhall/?edition=latest#room/gallery');
// Syntax/runtime errors name the script URL rather than a script element.
x=setup({focused:true});x.events.error({filename:x.renderer.src});
assert.equal(x.refuge.hidden,false);assert.equal(x.focus(),1);
// No failure, and unrelated asset failures, do not hide the normal page.
x=setup();x.events.DOMContentLoaded();
x.events.error({target:{},filename:'https://example.invalid/other.js'});
assert.equal(x.refuge.hidden,true);assert.equal(x.classes.size,0);
// A later renderer error may explain itself without erasing useful content.
for(const options of [{drawn:true},{recovery:true}]) {
 x=setup(options);x.events.error({filename:x.renderer.src});
 assert.equal(x.refuge.hidden,false);assert.equal(x.classes.size,0);
 assert.equal(x.skip.href,'#house-view');
 assert.deepEqual(x.skipClick(),{prevented:false,stopped:false,scrolled:0});
}
'''
        subprocess.run([shutil.which("node"), "-e", script, guard], check=True,
                       capture_output=True, text=True)
