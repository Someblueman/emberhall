"""The Proof Room lets a visitor find one result by name or words."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node runs the shipped renderer")
class ProofSearchTests(unittest.TestCase):
    def test_find_a_result_filters_counts_and_restores(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.textContent='';this.value='';this.listener={};this.disabled=false;this.open=false;this.parentNode=null;}
 appendChild(n){n.parentNode=this;this.children.push(n);return n;}
 append(...n){n.forEach(x=>this.appendChild(x));}
 replaceChildren(...n){this.children=[];n.forEach(x=>this.appendChild(x));}
 setAttribute(k,v){this.attrs[k]=String(v);} getAttribute(k){return this.attrs[k];}
 addEventListener(t,f){this.listener[t]=f;} querySelectorAll(){return[];}
 focus(){if(this.tag==='input'||this.tabIndex===-1)document.activeElement=this;}
 scrollIntoView(){} closest(){return null;} querySelector(){return null;}
}
const document={createElement:t=>new Element(t),createElementNS:(_,t)=>new Element(t),
 getElementById:()=>null,activeElement:null,body:new Element('body')};
const all=n=>[n,...(n.children||[]).flatMap(all)];
const text=n=>[n.textContent,...(n.children||[]).map(text)].join(' ');
const byId=(r,id)=>all(r).find(n=>(n.id&&n.id===id)||(n.attrs&&n.attrs.id===id))||null;
const rows=r=>all(r).filter(n=>n.tag==='details');
const context=vm.createContext({document,assert,Element,all,byId,rows,text});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),context);
vm.runInContext(`
frame={seq:1,tasks:[],residents:[],runs:[],ambitions:[],shelf:{ideas:[],projects:[],needs:[]},voting:{choices:[],proposals:[]},lessons:0,rooms:[{id:'proof',name:'The Proof Room',floor:0,status:'open'}],council:{pending:0}};
data={frames:[]};index=0;
globalThis.__content=new Element('div');renderProofRoom(__content);
`,context);
const run=s=>vm.runInContext(s,context);
run(`
const search=byId(__content,'proof-search');
const catalogue=byId(__content,'proof-catalogue');
const jump=byId(__content,'proof-go-to-results');
const back=byId(__content,'proof-back-to-search');
assert.ok(search);
assert.equal(search.tag,'input');
assert.equal(jump.attrs['aria-controls'],catalogue.id);
assert.equal(back.attrs['aria-controls'],search.id);
assert.equal(byId(__content,'proof-results').attrs.role,'status');
assert.equal(rows(__content).length,8);
assert.equal(byId(__content,'proof-results').textContent,'8 results to re-check.');
assert.equal(byId(__content,'proof-clear').disabled,true);
search.value='resonance';search.listener.input();
assert.equal(rows(__content).length,1);
assert.equal(byId(__content,'proof-results').textContent,'Showing 1 of 8 results.');
assert.equal(byId(__content,'proof-clear').disabled,false);
search.value='five marks';search.listener.input();
assert.equal(rows(__content).length,1);
assert.ok(byId(__content,'proof-result-five-marks'));
assert.equal(catalogue.attrs['aria-describedby'],'proof-results');
search.focus();
let prevented=false;
const enter=(isComposing=false,keyCode=0)=>search.listener.keydown({key:'Enter',isComposing,keyCode,preventDefault(){prevented=true;}});
enter(true);
enter(false,229);
assert.equal(document.activeElement,search);
assert.equal(prevented,false);
enter();
assert.equal(prevented,true);
assert.equal(document.activeElement,catalogue);
back.listener.click();
assert.equal(document.activeElement,search);
assert.equal(search.value,'five marks');
search.value='zzznomatchword';search.listener.input();
assert.equal(rows(__content).length,0);
assert.match(text(__content),/No result mentions those words/);
assert.equal(catalogue.attrs['aria-describedby'],'proof-results proof-no-matches');
jump.listener.click();
assert.equal(document.activeElement,catalogue);
search.value='';search.listener.input();
assert.equal(rows(__content).length,8);
assert.equal(catalogue.attrs['aria-describedby'],'proof-results');
search.value='isothermal';search.listener.input();
assert.equal(rows(__content).length,1);
assert.ok(byId(__content,'proof-result-isothermal-counterexample'));
search.value='three reaction periodic orbit';search.listener.input();
assert.equal(rows(__content).length,1);
assert.ok(byId(__content,'proof-result-three-reaction-no-cycle'));
search.value='';search.listener.input();
assert.equal(rows(__content).length,8);
`);
'''
        result = subprocess.run(
            ["node", "-e", script, "site/house.js"],
            capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
