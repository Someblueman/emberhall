"""Exercise native disclosure state before its queued toggle is delivered."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node executes the room renderer")
class RememberedRefreshTests(unittest.TestCase):
    def test_redraw_preserves_pending_toggles_and_ignores_replaced_panels(self):
        script = r"""
const fs = require('node:fs'), vm = require('node:vm');
const assert = require('node:assert/strict');
class Element {
  constructor() {
    this.children = []; this.dataset = {}; this.style = {}; this.listeners = {};
  }
  appendChild(child) { this.children.push(child); }
  replaceChildren() { this.children = []; }
  setAttribute() {}
  addEventListener(name, callback) { this.listeners[name] = callback; }
}
const nodes = {};
const document = {
  createElement: () => new Element(),
  getElementById: id => nodes[id] ??= new Element()
};
const context = vm.createContext({assert, document, nodes});
const source = fs.readFileSync(process.argv[1], 'utf8');
const startup = 'refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(startup));
vm.runInContext(source.slice(0, -startup.length), context);
vm.runInContext(`
frame = {
  seq: 8, at: 100, rooms: [{id: 'door', name: 'Door'}],
  runs: [], tasks: [], scars: [],
  residents: [{id: 'old', name: 'Old One', room: 'door', pose: 'unconfirmed'}]
};
data = {timezone: 'Europe/London', frames: [frame]};
selected = 'door';
current = false;
const disclosure = () => nodes['room-content'].children.find(
  element => element.className === 'remembered-residents'
);
const people = element => element.children.filter(child => child.className === 'person');
roomPanel();
const first = disclosure();
assert.equal(people(first).length, 0, 'closed cards are lazy');
first.open = true;
roomPanel();
const second = disclosure();
assert.equal(second.open, true, 'redraw sees an open before its toggle event');
assert.equal(people(second).length, 1, 'the replacement builds the open cards');
second.open = false;
roomPanel();
assert.equal(disclosure().open, false, 'redraw sees a close before its toggle event');
assert.equal(people(disclosure()).length, 0);
first.listeners.toggle();
assert.equal(people(first).length, 0, 'a delayed event cannot build detached cards');
roomPanel();
assert.equal(disclosure().open, false);
`, context);
"""
        renderer = Path(__file__).resolve().parents[1] / "site/house.js"
        run = subprocess.run(
            ["node", "-e", script, str(renderer)], capture_output=True, text=True, timeout=15
        )
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
