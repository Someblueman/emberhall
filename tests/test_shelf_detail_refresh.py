"""Open shelf entries stay open when the page rebuilds the shelf."""

from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node executes the actual renderer")
class ShelfDisclosuresRefreshTests(unittest.TestCase):
    def test_open_idea_needs_and_answered_group_survive_redraw(self):
        source = Path(__file__).parents[1] / "site/house.js"
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.listeners = {}; this.dataset = {}; this.style = {}; this.attributes = {}; this.className = ''; this.id = ''; this.open = false; this.value = ''; }
  appendChild(node) { this.children.push(node); return node; }
  replaceChildren(...nodes) {
    for (const child of this.children) for (const row of all(child)) row.isConnected = false;
    this.children = nodes;
  }
  setAttribute(k, v) { this.attributes[k] = String(v); if (k === 'id') this.id = String(v); if (k === 'class') this.className = String(v); }
  getAttribute(k) { return k in this.attributes ? this.attributes[k] : null; }
  addEventListener(k, fn) { this.listeners[k] = fn; }
  get classList() { const el = this; return {
    toggle: (cls, force) => { const s = new Set(el.className.split(/\s+/).filter(Boolean)); force ? s.add(cls) : s.delete(cls); el.className = [...s].join(' '); },
    contains: (cls) => el.className.split(/\s+/).includes(cls) }; }
  querySelectorAll(sel) {
    const parts = sel.split(',').map(s => s.trim()), out = [];
    const walk = (n) => { for (const c of n.children) { if (parts.some(p => matches(c, p))) out.push(c); walk(c); } };
    walk(this); return out;
  }
  focus() {}
}
function matches(node, sel) {
  if (sel === 'details[data-shelf-key]') return node.tag === 'details' && node.getAttribute('data-shelf-key') !== null;
  const last = sel.split(/\s+/).filter(Boolean).pop();
  if (!last || !last.startsWith('.')) return false;
  return node.className.split(/\s+/).includes(last.slice(1));
}
const all = n => [n, ...n.children.flatMap(all)];
const byId = {};
const mk = (id) => { const e = new Element('div'); e.id = id; byId[id] = e; return e; };
mk('shelf'); mk('finished');
const document = {
  querySelectorAll: () => [], body: new Element('body'), activeElement: null,
  createElement: tag => new Element(tag),
  getElementById: id => byId[id] || null,
};
const ctx = vm.createContext({ assert, document, fetch: () => new Promise(() => {}), AbortSignal, structuredClone, console, window: { location: { hash: '' }, addEventListener() {} } });
const source = fs.readFileSync(process.argv[1], 'utf8'), tail = 'refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));
vm.runInContext(source.slice(0, -tail.length), ctx);
const run = s => vm.runInContext(s, ctx);
run(`
renderChoiceProgress=()=>null;renderRecentWork=()=>{};renderOrderedMilestones=()=>{};renderWorthBrief=()=>{};
frame={seq:10,at:1000,rooms:[],residents:[{id:'a',name:'Alice'}],tasks:[],scars:[],ambitions:[],shelf:{
  enabled:true,
  ideas:[{id:'idea-1',status:'shelved',scale:'small',title:'A Test Idea',plain:'A plain description',losses:0,history:[],author:'a'}],
  projects:[{id:'proj-1',status:'done',slot:'house',title:'A Finished Project',plain:'Done thing',owner:'a',idea:null,closed_at:900}],
  needs:[{id:'need-1',status:'open',for_title:'The Shelf',for:'shelf',plain:'A plain ask',ask:'please do a thing',author:'a'},
         {id:'need-2',status:'answered',for_title:'The Shelf',for:'shelf',plain:'An old ask',ask:'done',author:'a',note:'Granted'}],
  voting:{choices:[]}, explorer:null, policy:null, research:null, asked_first:false}, voting:{choices:[]}};
`);
const box = byId.shelf;
const find = cls => all(box).filter(n => n.tag === 'details' && n.className.split(/\s+/).includes(cls));
const openAndToggle = (node) => { node.open = true; node.listeners.toggle && node.listeners.toggle(); };
run(`shelf();`);
const idea = find('shelf-idea')[0], need = find('shelf-need')[0], answered = find('shelf-needs-answered')[0];
assert(idea, 'idea disclosure built'); assert(need, 'need disclosure built'); assert(answered, 'answered group built');
openAndToggle(idea); openAndToggle(need); openAndToggle(answered);
run(`shelf();`);
assert(find('shelf-idea')[0].open === true, 'idea stays open');
assert(find('shelf-need')[0].open === true, 'need stays open');
assert(find('shelf-needs-answered')[0].open === true, 'answered group stays open');
assert(find('shelf-need')[1].open === false, 'unopened need stays closed');
const summaries = all(box).filter(n => n.tag === 'summary' && n.id.startsWith('shelf-'));
assert(summaries.length >= 3, `summaries carry stable ids (${summaries.length})`);
const again = find('shelf-idea')[0];
again.open = false;
run(`shelf();`);
const closed = find('shelf-idea')[0];
assert.equal(closed.open, false, 'close survives a redraw before toggle delivery');
closed.open = true;
run(`shelf();`);
assert.equal(find('shelf-idea')[0].open, true, 'open survives a redraw before toggle delivery');
closed.open = false;
closed.listeners.toggle();
assert.equal(run(`shelfOpen.has('idea:idea-1')`), true, 'a detached callback cannot overwrite state');
'''
        result = subprocess.run(["node", "-e", script, str(source)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()


def write_fixture(destination):
    """Reproduce the combined shelf/Council native trial with the real renderer."""
    import json
    from tests.test_council_live_paging import write_fixture as council_fixture
    council_fixture(destination)
    base = Path(destination)
    page = base / 'visit.html'
    page.write_text(page.read_text().replace(
        '<div id="room-content"></div>',
        '<div id="room-content"></div><div id="shelf-trial"></div>'))
    trial = base / 'trial.js'
    trial.write_text(trial.read_text() + '''
const drawCouncil=roomPanel;
roomPanel=()=>{drawCouncil();const box=document.getElementById('shelf-trial');
box.replaceChildren();renderNeeds({needs:[{id:'sample-ask',status:'open',
for_title:'Sample project',plain:'Keep this entry open while reading',
ask:'Sample words',author:'sample'}]},box,()=> 'Sample author');};
render=roomPanel;roomPanel();
''')
    steps = base / 'steps.json'
    steps.write_text(json.dumps(json.loads(steps.read_text()) + [
        {'click': '#shelf-need-sample-ask'}, {'click': '#trial-refresh'},
        {'focus': '#shelf-need-sample-ask'}, {'wait': 900},
        {'click': '#trial-unchanged'}, {'focus': '#shelf-need-sample-ask'},
        {'wait': 900}]))
