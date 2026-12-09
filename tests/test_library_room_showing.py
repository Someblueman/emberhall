"""The Library shows the lasting documents it keeps for a later resident."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node runs the shipped renderer")
class LibraryRoomShowingTests(unittest.TestCase):
    def test_library_description_fact_furnishings_and_panel(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.textContent='';this.dataset={};}
 appendChild(node){this.children.push(node);} setAttribute(k,v){this.attrs[k]=String(v);}
 replaceChildren(){this.children=[];} addEventListener(){}
}
const nodes=new Map();
const document={createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag),
 getElementById(id){if(!nodes.has(id))nodes.set(id,new Element('div'));return nodes.get(id);}};
const all=node=>[node,...node.children.flatMap(all)];
const text=node=>[node.textContent,...node.children.map(text)].join(' ');
const marked=(root,key)=>all(root).filter(node=>node.attrs[key]!==undefined);
const context=vm.createContext({document,assert,Element,all,text,marked});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),context);
vm.runInContext(`
frame={seq:1,tasks:[],residents:[],runs:[],ambitions:[],shelf:{ideas:[],projects:[],needs:[]},voting:{choices:[],proposals:[]},lessons:0,rooms:[],council:{pending:0}};
data={frames:[]};index=0;
`,context);
const run=s=>vm.runInContext(s,context);
assert.equal(run('descriptions.library'),'Lasting documents live here — how the house works, the standing rules and the designs, kept for whoever wakes next.');
assert.equal(run('LIBRARY_DOCS.length'),16);
assert.equal(run('LIBRARY_DOCS.map(d=>d.id).join(",")'),'index,skills,explorer-procedure,home,shelf,resume,renovation,orders,proposals,charter,research,worker-fixture,building,repairs,wishes,council');
assert.equal(run('roomFact("library")'),'16 lasting documents');
assert.equal(run('roomFact("door")'),'');
const library=run(`(()=>{const root=new Element('g');furnishings(root,'library',0,0,false,[]);return root;})()`);
assert.equal(library.children.length>0,true);
assert.equal(marked(library,'data-interior')[0].attrs['data-interior'],'library');
assert.match(text(library),/16 lasting documents/);
assert.notEqual(JSON.stringify(library),JSON.stringify(run(`(()=>{const root=new Element('g');furnishings(root,'gallery',0,0,false,[]);return root;})()`)));
const books=marked(library,'data-library-book');
assert.equal(books.length,run('LIBRARY_DOCS.length'));
assert.equal(books.map(book=>book.attrs['data-library-book']).join(','),run('LIBRARY_DOCS.map(d=>d.id).join(",")'));
const panel=run(`(()=>{const root=new Element('div');renderLibraryRoom(root);return root;})()`);
assert.match(text(panel),/Lasting documents/);
assert.match(text(panel),/The house documents index/);
assert.match(text(panel),/How a room earns its floorboards/);
const mapLink=all(panel).find(n=>n.id==='library-map-link');
assert.equal(mapLink.tag,'a');
assert.equal(mapLink.href,'library-map.html');
assert.equal(text(mapLink),'Browse the Library Map');
assert(all(panel).indexOf(mapLink)<all(panel).findIndex(n=>n.id==='library-search'));
const links=all(panel).filter(n=>n.tag==='a'&&n.id?.startsWith('library-doc-'));
assert.equal(links.length,16);
assert.equal(links.map(n=>n.id).join(','),'library-doc-index,library-doc-skills,library-doc-explorer-procedure,library-doc-home,library-doc-shelf,library-doc-resume,library-doc-renovation,library-doc-orders,library-doc-proposals,library-doc-charter,library-doc-research,library-doc-worker-fixture,library-doc-building,library-doc-repairs,library-doc-wishes,library-doc-council');
assert.match(links.find(n=>n.id==='library-doc-home').href,/docs\/HOME\.md$/);
assert.match(links.find(n=>n.id==='library-doc-shelf').href,/docs\/SHELF\.md$/);
assert.match(links.find(n=>n.id==='library-doc-resume').href,/docs\/RESUME\.md$/);
assert.match(links.find(n=>n.id==='library-doc-renovation').href,/docs\/RENOVATION\.md$/);
assert.match(links.find(n=>n.id==='library-doc-orders').href,/docs\/STEWARD_ORDERS\.md$/);
assert.match(links.find(n=>n.id==='library-doc-index').href,/docs\/README\.md$/);
assert.match(links.find(n=>n.id==='library-doc-building').href,/docs\/BUILDING\.md$/);
assert.match(links.find(n=>n.id==='library-doc-repairs').href,/docs\/SITE_REPAIRS\.md$/);
assert.match(links.find(n=>n.id==='library-doc-wishes').href,/docs\/WISHES\.md$/);
assert.match(links.find(n=>n.id==='library-doc-council').href,/docs\/COUNCIL\.md$/);
assert.match(links.find(n=>n.id==='library-doc-skills').href,/docs\/skills\/README\.md$/);
const explorerProcedure=links.find(n=>n.id==='library-doc-explorer-procedure');
assert.equal(text(explorerProcedure),'Read The current Explorer procedure');
assert.match(explorerProcedure.href,/docs\/skills\/RESEARCH_PROCEDURE\.md$/);
const foundingCharterText=links.find(n=>n.id==='library-doc-charter');
assert.equal(text(foundingCharterText),'Read Emberhall’s founding charter');
assert.match(foundingCharterText.href,/docs\/CONSTITUTION\.md$/);
const foundingCharter=links.find(n=>n.id==='library-doc-proposals');
assert.equal(text(foundingCharter),'Read Emberhall’s original charter proposal');
assert.match(foundingCharter.href,/docs\/proposals\/001-witnessed-foundations\.md$/);
const moteDecision=links.find(n=>n.id==='library-doc-research');
assert.equal(text(moteDecision),'Read Why Mote was left in the graveyard');
assert.match(moteDecision.href,/docs\/research\/MOTE_RETURN_2026-11-24\.md$/);
const workerFixture=links.find(n=>n.id==='library-doc-worker-fixture');
assert.equal(text(workerFixture),'Read The worker process fixture');
assert.match(workerFixture.href,/docs\/research\/warm-mailbox-worker-process-fixture\.md$/);
assert(!all(panel).some(n=>n.tag==='script'));
const governanceLinks=()=>run(`(()=>{
  const root=new Element('div');
  renderLibraryRoom(root);
  return all(root).filter(node=>node.id?.startsWith('library-room-')).map(node=>node.href).join(',');
})()`);
run(`frame.rooms=[{id:'charter',status:'open'},{id:'steward',status:'closed'}]`);
assert.equal(governanceLinks(),'#room/charter');
run(`frame.rooms[1].status='open'`);
assert.equal(governanceLinks(),'#room/charter,#room/steward');
'''
        result = subprocess.run(
            ["node", "-e", script, str(Path(__file__).parents[1] / "site/house.js")],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
