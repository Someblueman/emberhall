"""The Gallery exhibits real, rerunnable native work and preserves its limits."""
import json
import shutil
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKS = {'three-reaction-no-cycle': 'check.py',
         'shared-noise-reduction-library': 'run_all_demos.py'}


class Exhibit(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.pres = []
        self.links = []
        self.tags = []
        self.current = None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        attrs = dict(attrs)
        if tag == 'pre':
            self.current = ''
        if tag == 'a':
            self.links.append(attrs['href'])

    def handle_data(self, text):
        if self.current is not None:
            self.current += text

    def handle_endtag(self, tag):
        if tag == 'pre':
            self.pres.append(self.current)
            self.current = None


class NativeExhibitTests(unittest.TestCase):
    def test_exhibits_display_the_exact_recorded_output_and_root_command(self):
        for slug, script in WORKS.items():
            with self.subTest(slug=slug):
                folder = ROOT / 'projects' / slug
                source = (folder / 'exhibit.html').read_text()
                page = Exhibit(source)
                self.assertLess(source.index('aria-label="Command to run"'), source.index('class="status"'))
                self.assertLess(source.index('class="output-excerpt"'), source.index('class="status"'))
                self.assertEqual(page.pres[0], f'python3 projects/{slug}/{script}')
                self.assertEqual(page.pres[1], (folder / 'recorded-run.txt').read_text())
                self.assertIn('recorded-run.txt', page.links)
                self.assertIn('../../index.html#gallery-view', page.links)
                self.assertNotIn('script', page.tags)
                self.assertNotIn('iframe', page.tags)
                self.assertIn('h1', page.tags)
                self.assertIn('main', page.tags)

    def test_recordings_match_stable_output_from_real_native_programs(self):
        def stable(text):
            return [line for line in text.splitlines() if not line.startswith('events bench')]
        for slug, script in WORKS.items():
            with self.subTest(slug=slug):
                run = subprocess.run([sys.executable, str(ROOT / 'projects' / slug / script)],
                                     cwd=ROOT, text=True, capture_output=True, timeout=30)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(stable(run.stdout), stable((ROOT / 'projects' / slug / 'recorded-run.txt').read_text()))

    def test_catalog_admits_both_exhibits_using_installed_schema(self):
        catalog = json.loads((ROOT / 'site/projects.json').read_text())
        for slug in WORKS:
            with self.subTest(slug=slug):
                entry = next(p for p in catalog['projects'] if p['id'] == slug)
                self.assertEqual(set(entry), {'id', 'title', 'summary', 'category', 'action', 'href', 'files'})
                self.assertEqual(entry['action'], 'Open')
                self.assertEqual(entry['href'], f'projects/{slug}/exhibit.html')
                self.assertIn(entry['href'], entry['files'])
                self.assertIn(f'projects/{slug}/recorded-run.txt', entry['files'])
                self.assertEqual(len(entry['files']), len(set(entry['files'])))
                for path in entry['files']:
                    self.assertTrue((ROOT / path).is_file(), path)

    def test_limits_are_visible_before_the_recording(self):
        proof = (ROOT / 'projects/three-reaction-no-cycle/exhibit.html').read_text()
        library = (ROOT / 'projects/shared-noise-reduction-library/exhibit.html').read_text()
        self.assertLess(proof.index('independent mathematical review still awaited'), proof.index('Recorded exact algebra output'))
        self.assertIn('passing this program is not itself the entire proof', proof)
        self.assertLess(library.index('First-order uncertainty propagation'), library.index('Recorded covariance library output'))
        self.assertIn('will vary on another machine', library)


@unittest.skipUnless(shutil.which('node'), 'Node executes the actual Gallery renderer')
class NativeGalleryRendererTests(unittest.TestCase):
    def test_both_native_exhibits_are_working_creations_not_archive_guides(self):
        script = r"""
const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.textContent='';}
 appendChild(n){this.children.push(n);} replaceChildren(){this.children=[];}
 setAttribute(k,v){this[k]=v;} addEventListener(){}
}
const root=new Element('div');
const document={getElementById:()=>root,querySelector:()=>root,createElement:t=>new Element(t)};
const all=n=>[n,...n.children.flatMap(all)];
const manifest=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const ctx=vm.createContext({document,URL,root,all,assert,manifest});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail)); vm.runInContext(source.slice(0,-tail.length),ctx);
vm.runInContext(`
catalog=manifest.projects; current=true;
frame={shelf:{projects:manifest.projects.map(p=>({idea:p.id,status:'done'}))}};
renderCollection();
for(const id of ['three-reaction-no-cycle','shared-noise-reduction-library']) {
 const entry=catalog.find(p=>p.id===id);
 assert.equal(collectionUrl(entry),entry.href);
 const link=all(root).find(n=>n.tag==='a'&&n.href===entry.href);
 assert(link,'Real exhibit must survive collection filtering');
 assert.equal(link.textContent,'Open '+entry.title+' →');
}
`,ctx);
"""
        run = subprocess.run(['node', '-e', script, str(ROOT / 'site/house.js'),
                              str(ROOT / 'site/projects.json')], text=True, capture_output=True, timeout=15)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
