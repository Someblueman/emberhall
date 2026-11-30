"""The generated document works before any live application starts."""
from html.parser import HTMLParser
from urllib.parse import unquote
from pathlib import Path
import shutil
import tempfile
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('node'), 'Node runs the shared publication model')
class FirstPagePreviewTests(unittest.TestCase):
    def check(self, script):
        result = subprocess.run(['node', '-e', "const assert=require('node:assert/strict');const {render,scene,safeHref}=require('./scripts/first_page_preview');\n" + script], cwd=ROOT, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_layout_matches_independent_original_layout_on_every_floor(self):
        self.check(r'''
for(const count of [0,1,6,7,20,80]) {
 const frame={rooms:[{id:'bedroom',name:'Rest'},{id:'workshop',name:'A very long workshop name indeed'},{id:'upper',name:'Upstairs',floor:1}],residents:Array.from({length:count},(_,i)=>({id:'r'+i,room:i%3?'workshop':'bedroom',pose:i%7?'working':'unconfirmed'}))};
 const before=JSON.stringify(frame);
 for(const level of [0,1,2]) {
  const expected=[];let depth=0;const rooms=frame.rooms.filter(r=>(r.floor??0)===level);
  for(let i=0;i<rooms.length;i+=2) {
   const pair=rooms.slice(i,i+2).map(room=>{
    const members=frame.residents.filter(r=>r.room===room.id&&r.pose!=='unconfirmed');
    return {room,members,depth:room.id==='bedroom'?160:160+Math.max(0,Math.ceil(members.length/3)-2)*40};
   });
   pair.forEach((item,col)=>expected.push({...item,col,x:col*218,y:depth}));
   depth+=Math.max(...pair.map(item=>item.depth))+10;
  }
  const actual=scene(frame,level);
  assert.deepEqual(JSON.parse(JSON.stringify(actual.layouts)).map(({label,...rest})=>rest),expected);
  assert.equal(actual.totalDepth,Math.max(170,depth));
 }
 assert.equal(JSON.stringify(frame),before);
}
''')

    def test_native_document_contains_identity_all_people_work_and_safe_creations(self):
        self.check(r'''
const p={journal_head:'journal<&',source_head:'source',frames:[{seq:12,at:1000,rooms:[{id:'workshop',name:'Workshop'},{id:'bedroom',name:'Rest',status:'closed'}],residents:[{id:'person',name:'Sorrel <&"',room:'workshop',pose:'working',presence:'recorded awake'},{id:'ended',name:'Unconfirmed reader',room:'bedroom',pose:'unconfirmed',presence:'ended; no sleep event'}],shelf:{projects:[{status:'active',title:'The actual project',owner:'person',plain:'A useful publication',milestone:'One readable house'},{status:'done',title:'Finished project'}]},tasks:[{id:'task',title:'Internal title',plain:'Make the house readable',owner:'person',status:'claimed',until:900},{title:'Unclaimed work',status:'open'}]}]};
const catalog={projects:[{id:'film',category:'creation',title:'A real film',summary:'Watch it',href:'projects/film/index.html'},{category:'creation',title:'Bad',href:'javascript:alert(1)'},{category:'creation',title:'Traversal',href:'projects/../private.html'},{category:'creation',title:'Archived',display:'archive',href:'projects/archive/index.html'},{category:'reference',title:'Guide',href:'projects/guide/index.html'}]};
const before=JSON.stringify(p);const result=render(p,catalog);
assert.equal(result,render(p,catalog));assert.equal(JSON.stringify(p),before);
for(const text of ['Event 12','1970-01-01T00:16:40.000Z','journal&lt;&amp;','Sorrel &lt;&amp;&quot;','Unconfirmed reader','Make the house readable','lease expired','No holder recorded','The actual project','One readable house','Project held by <a href="#resident/person">Sorrel'])assert(result.includes(text),text);
assert(result.includes('href="#room/workshop"'));assert(result.includes('id="room/workshop"'));
assert(result.includes('href="projects/film/index.html"'));
assert(!result.includes('<script'));assert(!result.includes('javascript:'));assert(!result.includes('Traversal'));assert(!result.includes('>Archived<'));assert(!result.includes('>Guide<'));
assert(!result.includes('Internal title'));assert(!result.includes('Finished project'));
assert(!safeHref('https://example.com/x'));assert(!safeHref('projects/a/../../secret'));
''')

    def test_room_ids_and_record_text_cannot_become_markup(self):
        self.check(r'''
const p={journal_head:'x',source_head:'s',frames:[{seq:1,at:1000,rooms:[{id:'"><img src=x>',name:'<script>bad</script>',purpose:'<img onerror=bad>'}],residents:[],tasks:[]}]};
const result=render(p,{projects:[]});assert(!result.includes('<img'));assert(!result.includes('<script'));assert(result.includes('&lt;script&gt;'));assert(result.includes('href="#room/%22%3E%3Cimg%20src%3Dx%3E"'));assert(result.includes('id="room/&quot;&gt;&lt;img src=x&gt;"'));
assert.throws(()=>render({},{}),/decoded public frame/);
assert.throws(()=>render({...p,journal_head:null},{}),/identity/);
p.frames[0].rooms[0].floor='0" onload="bad';assert.throws(()=>render(p,{}),/floor/);
''')


class RetainedPreviewTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node regenerates the retained preview')
    def test_public_record_seed_reproduces_the_delivered_document(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'index.html'
            result = subprocess.run(['node', 'scripts/first_page_preview.js',
                                     'previews/first-page/record.json',
                                     'previews/first-page/catalog.json', str(output)],
                                    cwd=ROOT, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(output.read_bytes(), (ROOT / 'first-page-preview.html').read_bytes())

    def test_native_links_resolve_in_the_preview_publication_root(self):
        class Links(HTMLParser):
            def __init__(self):
                super().__init__()
                self.ids, self.links, self.scripts = set(), [], 0

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if "id" in attrs:
                    self.ids.add(attrs["id"])
                if tag == "a":
                    self.links.append(attrs["href"])
                if tag == "script":
                    self.scripts += 1

        page = ROOT / 'first-page-preview.html'
        parser = Links()
        parser.feed(page.read_text())
        self.assertEqual(parser.scripts, 0)
        self.assertIn('#room/hearth', parser.links)
        self.assertIn('projects/tessera-loom/index.html', parser.links)
        for href in parser.links:
            with self.subTest(href=href):
                if href.startswith('#'):
                    self.assertIn(unquote(href[1:]), parser.ids)
                else:
                    target = page.parent / href
                    if target.is_dir():
                        target /= 'index.html'
                    self.assertTrue(target.is_file(), target)
