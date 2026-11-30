"""Opened 'All N' project work lists stay open when the page rebuilds (R76)."""

from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node executes the actual renderer")
class ProjectWorkRefreshTests(unittest.TestCase):
    def test_open_work_list_survives_redraw_per_project(self):
        source = Path(__file__).parents[1] / "site/house.js"
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.listeners = {}; this.dataset = {}; this.style = {}; this.attributes = {}; this.className = ''; this.id = ''; this.open = false; this.value = ''; }
  appendChild(node) { this.children.push(node); return node; }
  replaceChildren(...nodes) { this.children = nodes; }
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
  const last = sel.split(/\s+/).filter(Boolean).pop();
  if (!last || !last.startsWith('.')) return false;
  return node.className.split(/\s+/).includes(last.slice(1));
}
const all = n => [n, ...n.children.flatMap(all)];
const document = {
  querySelectorAll: () => [], body: new Element('body'), activeElement: null,
  createElement: tag => new Element(tag),
  getElementById: () => null,
};
const ctx = vm.createContext({ assert, document, fetch: () => new Promise(() => {}), AbortSignal, structuredClone, console, window: { location: { hash: '' }, addEventListener() {} } });
const source = fs.readFileSync(process.argv[1], 'utf8'), tail = 'refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));
vm.runInContext(source.slice(0, -tail.length), ctx);
const run = s => vm.runInContext(s, ctx);
run(`frame={seq:10,at:200000,work:[{id:'w0'}]};`);
const items = Array.from({length: 6}, (_, i) => ({plain: `Piece ${i}`, owner: 'a', at: 1000 + i, check: i === 5}));
const name = () => 'Alice';
const find = (host) => all(host).filter(n => n.tag === 'details' && n.className.split(/\s+/).includes('project-work-more'));
// Pass the render arguments through context globals the renderer can read.
function draw(key, list = items) {
  const host = new Element('div');
  ctx.__items = list; ctx.__host = host; ctx.__name = name; ctx.__key = key;
  run(`renderRecentWork(__items, __host, __name, 'Finished in the last 24 hours', '', __key);`);
  return host;
}
const openAndToggle = (node) => { node.open = true; node.listeners.toggle && node.listeners.toggle(); };

let host = draw('project:proj-1');
let more = find(host)[0];
assert(more, 'All-N disclosure built for six pieces');
const summary = all(more).find(n => n.tag === 'summary');
assert(summary && summary.id.startsWith('shelf-'), `summary carries a shelf- focus id (got ${summary && summary.id})`);
openAndToggle(more);
host = draw('project:proj-1');
assert(find(host)[0].open === true, 'opened list stays open after redraw');
const other = draw('other');
assert(find(other)[0].open === false, 'a different list is not opened by the first');
const again = find(host)[0]; again.open = false; again.listeners.toggle && again.listeners.toggle();
host = draw('project:proj-1');
assert(find(host)[0].open === false, 'closed list stays closed after redraw');
const short = draw('project:proj-2', items.slice(0, 4));
assert(find(short).length === 0, 'four or fewer pieces build no disclosure');
'''
        self.assertEqual(subprocess.run(["node", "-e", script, str(source)], capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
