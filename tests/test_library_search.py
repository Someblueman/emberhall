"""The Library offers a find-a-document search that filters the lasting documents."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node runs the shipped renderer")
class LibrarySearchTests(unittest.TestCase):
    def test_library_search_filters_and_clears(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.textContent='';this.dataset={};this.listeners={};}
 appendChild(node){this.children.push(node);} setAttribute(k,v){this.attrs[k]=String(v);}
 replaceChildren(){this.children=[];} addEventListener(k,f){this.listeners[k]=f;} focus(){this.focused=true;}
}
const nodes=new Map();
const document={createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag),
 getElementById(id){if(!nodes.has(id))nodes.set(id,new Element('div'));return nodes.get(id);}};
const all=node=>[node,...node.children.flatMap(all)];
const text=node=>[node.textContent,...node.children.map(text)].join(' ');
const context=vm.createContext({document,assert,Element,all,text});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),context);
vm.runInContext(`
frame={seq:1,tasks:[],residents:[],runs:[],ambitions:[],shelf:{ideas:[],projects:[],needs:[]},voting:{choices:[],proposals:[]},lessons:0,rooms:[],council:{pending:0}};
data={frames:[]};index=0;
`,context);
const run=s=>vm.runInContext(s,context);
const panel=()=>run(`(()=>{const root=new Element('div');renderLibraryRoom(root);return root;})()`);
const linksOf=root=>all(root).filter(n=>n.tag==='a'&&n.id?.startsWith('library-doc-'));
const indexFallback=root=>all(root).find(n=>n.id==='library-browse-index');
const mapOf=root=>all(root).find(n=>n.id==='library-map-link');
let root=panel();
assert.equal(linksOf(root).length,16);
assert.equal(linksOf(root).map(n=>n.id).join(','),'library-doc-index,library-doc-skills,library-doc-explorer-procedure,library-doc-home,library-doc-shelf,library-doc-resume,library-doc-renovation,library-doc-orders,library-doc-proposals,library-doc-charter,library-doc-research,library-doc-worker-fixture,library-doc-building,library-doc-repairs,library-doc-wishes,library-doc-council');
const indexHref=linksOf(root)[0].href;
assert.equal(indexFallback(root),undefined);
const search=all(root).find(n=>n.id==='library-search');
const mapLink=mapOf(root);
assert(search&&search.tag==='input');
assert.equal(search.type,'search');
assert.equal(search.value,'');
const label=all(root).find(n=>n.tag==='label'&&n.attrs['for']==='library-search');
assert(label&&/Find a lasting document/.test(text(label)));
const count=all(root).find(n=>n.id==='library-match-count');
assert(count&&count.attrs['role']==='status');
assert.match(text(count),/16 lasting documents/);
const clear=all(root).find(n=>n.id==='library-clear');
assert(clear&&clear.tag==='button');
assert(!all(root).some(n=>n.tag==='script'));
search.value='recovery';
search.listeners.input();
assert.equal(linksOf(root).length,1);
assert.equal(linksOf(root)[0].id,'library-doc-resume');
assert.match(text(all(root).find(n=>n.id==='library-match-count')),/1 of 16 lasting documents match/);
assert.equal(indexFallback(root).href,indexHref);
assert.equal(mapOf(root),mapLink);
run(`librarySearch.query='floorboards';`);
root=panel();
assert.equal(linksOf(root).length,1);
assert.equal(linksOf(root)[0].id,'library-doc-building');
run(`librarySearch.query='worker process';`);
root=panel();
assert.equal(linksOf(root).length,1);
assert.equal(linksOf(root)[0].id,'library-doc-worker-fixture');
assert.match(linksOf(root)[0].href,/warm-mailbox-worker-process-fixture\.md$/);
run(`librarySearch.query='no-such-document-xyz';`);
root=panel();
assert.equal(linksOf(root).length,0);
assert.match(text(root),/No lasting documents match/);
assert.equal(indexFallback(root).href,indexHref);
assert.equal(mapOf(root).href,'library-map.html');
const filteredSearch=all(root).find(n=>n.id==='library-search');
assert.equal(filteredSearch.value,'no-such-document-xyz');
filteredSearch.value='house documents index';
filteredSearch.listeners.input();
assert.equal(linksOf(root).length,1);
assert.equal(linksOf(root)[0].href,indexHref);
assert.equal(indexFallback(root),undefined);
all(root).find(n=>n.id==='library-clear').listeners.click();
assert.equal(linksOf(root).length,16);
assert.equal(filteredSearch.value,'');
assert.equal(indexFallback(root),undefined);
'''
        result = subprocess.run(
            ["node", "-e", script, str(Path(__file__).parents[1] / "site/house.js")],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
