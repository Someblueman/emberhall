"""Geometry reads must not be separated by SVG mutations."""
from pathlib import Path
import shutil
import subprocess
import unittest


def write_measurement_fixture(destination, renderer_source, residents=15):
    """Freeze a synthetic legacy fixture and native steps for before/after review."""
    import json
    from tests.test_name_tag_layout import write_fixture
    destination = Path(destination)
    write_fixture(destination, residents=residents)
    renderer = destination.with_suffix('.js')
    renderer.write_bytes(Path(renderer_source).read_bytes())
    page = destination.read_text().replace('../site/house.js', renderer.name)
    # This fixture supplies legacy history, not sealed bounded companions.
    page = page.replace('globalThis.EmberhallBoundedHistoryEnabled=true',
                        'globalThis.EmberhallBoundedHistoryEnabled=false')
    probe = r'''
<section style="padding:16px;max-width:65ch;overflow-wrap:anywhere"><button id="drawing-sample">Measure three drawing redraws</button><pre id="drawing-metrics" style="white-space:pre-wrap">Waiting for a sample.</pre></section>
<script>
window.addEventListener('load',()=>{
 let dirty=true,reads=0,groups=0,probeWrites=0;
 const append=Node.prototype.appendChild,remove=Element.prototype.remove,length=SVGTextContentElement.prototype.getComputedTextLength;
 Node.prototype.appendChild=function(n){if(n.tagName==='text'&&n.getAttribute('visibility')==='hidden'){dirty=true;probeWrites++;}return append.call(this,n);};
 Element.prototype.remove=function(){if(this.tagName==='text'&&this.getAttribute('visibility')==='hidden')dirty=true;return remove.call(this);};
 SVGTextContentElement.prototype.getComputedTextLength=function(){reads++;if(dirty){groups++;dirty=false;}return length.call(this);};
 document.getElementById('drawing-sample').onclick=()=>{
  const samples=[];
  for(let n=0;n<3;n++){
   reads=0;groups=0;probeWrites=0;dirty=true;
   const start=performance.now();drawHouse();const ms=performance.now()-start;
   const svg=document.getElementById('house'),rects=[...svg.querySelectorAll('.life-tag rect')];
   const boxes=rects.map(r=>r.getBBox()),labels=[...svg.querySelectorAll('.room-label,.room-fact')].map(r=>r.getBBox());
   const hit=(a,b)=>a.x<b.x+b.width&&a.x+a.width>b.x&&a.y<b.y+b.height&&a.y+a.height>b.y;
   samples.push({ms,reads,groups,probeWrites,tags:boxes.length,intersections:boxes.reduce((n,a,i)=>n+boxes.slice(0,i).filter(b=>hit(a,b)).length,0),roomIntersections:boxes.reduce((n,a)=>n+labels.filter(b=>hit(a,b)).length,0),boxes:boxes.map(b=>[b.x,b.y,b.width,b.height])});
  }
  document.getElementById('drawing-metrics').textContent=JSON.stringify({selected:document.querySelector('#room-nav [aria-pressed="true"]')?.dataset.room||null,samples});
 };
});
</script>'''
    destination.write_text(page.replace('</body>', probe + '</body>'))
    steps = destination.with_suffix('.steps.json')
    steps.write_text(json.dumps([
        {'click': '#drawing-sample'}, {'click': '#room-link-workshop'},
        {'click': '#drawing-sample'}, {'click': '#back-to-rooms'},
        {'focus': '#room-link-workshop'}, {'press': 'Enter'},
        {'click': '#room-overview'}]))
    return steps


@unittest.skipUnless(shutil.which('node'), 'Node executes actual renderer')
class DrawingTextMeasurementTests(unittest.TestCase):
    def test_batch_preserves_metrics_and_cleans_up_failed_reads(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));const ctx=vm.createContext({assert,document:{}});
vm.runInContext(source.slice(0,-tail.length),ctx);
vm.runInContext(`
const specs=[{text:'wide name',className:'life-name',fallback:13},
 {text:'work',className:'life-work',fallback:11},
 {text:'room',className:'room-label',fallback:21},
 {text:'fact',className:'room-fact',fallback:13}];
assert.deepEqual(drawingTextWidths({},specs),[117,44,84,52]);
const original=JSON.stringify(specs),events=[];let count=0,fail=false;
el=(tag,attrs,parent,text)=>{
 const i=count++;events.push('write');
 return {getComputedTextLength(){events.push('read');if(fail&&i===1)throw Error('geometry unavailable');return [151,0,NaN,Infinity][i];},
 remove(){events.push('remove');}};
};
const map={ownerDocument:{createElementNS(){}}};
assert.deepEqual(drawingTextWidths(map,specs),[151,44,84,52]);
assert.deepEqual(events,['write','write','write','write','read','read','read','read','remove','remove','remove','remove']);
assert.equal(JSON.stringify(specs),original);
// Same text shares a probe only with its own class. Invalid geometry still
// uses each caller's fallback, including two different fallbacks for one key.
events.length=0;count=0;
const repeated=[specs[0],{...specs[0]},specs[1],{...specs[1],fallback:7},
 {text:specs[0].text,className:'room-label',fallback:2},specs[3],{...specs[3],fallback:3}];
assert.deepEqual(drawingTextWidths(map,repeated),[151,151,44,28,18,52,12]);
assert.deepEqual(events,['write','write','write','write','read','read','read','read','remove','remove','remove','remove']);
// The next call remeasures rather than retaining stale font geometry.
events.length=0;count=0;
assert.deepEqual(drawingTextWidths(map,[specs[0],specs[0]]),[151,151]);
assert.deepEqual(events,['write','read','remove']);

events.length=0;count=0;fail=true;
assert.throws(()=>drawingTextWidths(map,specs),/geometry unavailable/);
assert.equal(events.filter(e=>e==='remove').length,4,'failed reads leave no hidden SVG probes');
events.length=0;count=0;
assert.deepEqual(drawingTextWidths(map,[]),[]);assert.equal(events.length,0);
// Differential repeated inputs: geometry depends on lettering, never its
// position in the batch. Compare every output with independent measurements.
const realMeasure=spec=>spec.text==='zero'?0:spec.text==='bad'?NaN:
 [...spec.text].reduce((n,c)=>n+c.codePointAt(0),0)*(spec.className==='life-name'?1.2:.7);
let writes=0,reads=0,cleans=0;
el=(tag,attrs,parent,text)=>{writes++;return {
 getComputedTextLength(){reads++;return realMeasure({text,className:attrs.class});},
 remove(){cleans++;}};};
for(let trial=0;trial<30;trial++){
 const rows=Array.from({length:60},(_,i)=>({text:['zero','bad','shared','λ文字','name'+(i%7)][(i+trial)%5],
 className:i%3?'life-name':'life-work',fallback:7+i%4}));
 const expected=rows.map(spec=>{const w=realMeasure(spec);return Number.isFinite(w)&&w>0?w:spec.text.length*spec.fallback;});
 writes=0;reads=0;cleans=0;
 assert.deepEqual(drawingTextWidths(map,rows),expected);
 const unique=new Set(rows.map(s=>JSON.stringify([s.className,s.text]))).size;
 assert.equal(writes,unique);assert.equal(reads,unique);assert.equal(cleans,unique);
 assert(unique<rows.length);
}
`,ctx);
'''
        result = subprocess.run([shutil.which('node'), '-e', script,
                                 str(Path(__file__).resolve().parents[1] / 'site/house.js')],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
