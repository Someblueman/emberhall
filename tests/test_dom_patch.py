"""Keyed DomPatch keeps open rows, focus and typing across a refresh.

Executes the real site/dom-patch.js in Node against a minimal DOM
and checks the five patch-the-page-in-place behaviors.
"""
from pathlib import Path
import shutil
import subprocess
import unittest


SOURCE = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("node"), "Node executes the real patcher")
class DomPatchTests(unittest.TestCase):
    def test_reorder_open_caret_and_handlers_survive(self):
        path = SOURCE / "site" / "dom-patch.js"
        self.assertTrue(path.exists(), "site/dom-patch.js must exist")
        script = r'''
const assert = require('node:assert/strict');
const patchPath = process.argv[process.argv.length - 1];
const patcher = require(require('node:path').resolve(patchPath));

class Element {
  constructor(tag, doc) {
    this.tagName = String(tag).toUpperCase();
    this.nodeName = this.tagName;
    this.nodeType = 1;
    this.ownerDocument = doc;
    this.childNodes = [];
    this.parentNode = null;
    this.attributes = {};
    this.listeners = {};
    this.id = '';
    this.open = false;
    this.value = '';
    this.selectionStart = 0;
    this.selectionEnd = 0;
    this.textContent = '';
    this._text = '';
  }
  getAttribute(k) {
    return Object.prototype.hasOwnProperty.call(this.attributes, k) ? this.attributes[k] : null;
  }
  setAttribute(k, v) {
    this.attributes[k] = String(v);
    if (k === 'id') this.id = String(v);
  }
  removeAttribute(k) {
    delete this.attributes[k];
    if (k === 'id') this.id = '';
  }
  contains(node) {
    if (node === this) return true;
    return this.childNodes.some(c => c.contains ? c.contains(node) : c === node);
  }
  appendChild(n) { return this.insertBefore(n, null); }
  insertBefore(n, ref) {
    if (n.parentNode) {
      const i = n.parentNode.childNodes.indexOf(n);
      if (i >= 0) n.parentNode.childNodes.splice(i, 1);
    }
    if (ref) {
      const i = this.childNodes.indexOf(ref);
      assert(i >= 0, 'insertBefore ref must be a child');
      this.childNodes.splice(i, 0, n);
    } else {
      this.childNodes.push(n);
    }
    n.parentNode = this;
    n.ownerDocument = this.ownerDocument;
    return n;
  }
  removeChild(n) {
    const i = this.childNodes.indexOf(n);
    assert(i >= 0, 'removeChild must be a child');
    this.childNodes.splice(i, 1);
    n.parentNode = null;
    return n;
  }
  addEventListener(type, fn) {
    (this.listeners[type] ||= []).push(fn);
  }
  dispatch(type, ev) {
    for (const fn of (this.listeners[type] || []).slice()) fn.call(this, ev || { type });
  }
  focus() {
    if (this.ownerDocument) this.ownerDocument.activeElement = this;
  }
  blur() {
    if (this.ownerDocument && this.ownerDocument.activeElement === this) this.ownerDocument.activeElement = null;
  }
  setSelectionRange(s, e) {
    this.selectionStart = s;
    this.selectionEnd = e;
  }
}
function makeDocument() {
  const doc = {
    activeElement: null,
    createElement(tag) { return new Element(tag, doc); },
  };
  return doc;
}
function key(parent, keys) {
  return parent.childNodes.map(n => n.getAttribute('data-key'));
}

// 1. Reorder keeps node identity and focus.
{
  const doc = makeDocument();
  const parent = doc.createElement('div');
  function card(k) {
    const e = doc.createElement('div');
    e.setAttribute('data-key', k);
    e.textContent = k;
    return e;
  }
  const liveA = card('a'), liveB = card('b'), liveC = card('c');
  parent.appendChild(liveA); parent.appendChild(liveB); parent.appendChild(liveC);
  liveB.focus();
  const nextC = card('c'), nextA = card('a'), nextB = card('b');
  const out = patcher.patchChildren(parent, [nextC, nextA, nextB], doc);
  assert.deepEqual(key(parent), ['c', 'a', 'b']);
  assert.equal(parent.childNodes[0], liveC, 'reorder must reuse nodes');
  assert.equal(parent.childNodes[1], liveA);
  assert.equal(parent.childNodes[2], liveB);
  assert.equal(doc.activeElement, liveB, 'focus must survive reorder');
  assert.equal(out.length, 3);
}

// 2. Open details stays open when a closed template arrives.
{
  const doc = makeDocument();
  const parent = doc.createElement('div');
  const live = doc.createElement('details');
  live.setAttribute('data-key', 'd1');
  live.open = true;
  live.setAttribute('class', 'old');
  live.setAttribute('data-stale', 'yes');
  const summary = doc.createElement('summary');
  summary.textContent = 'Letter';
  live.appendChild(summary);
  parent.appendChild(live);
  const fresh = doc.createElement('details');
  fresh.setAttribute('data-key', 'd1');
  fresh.open = false;
  fresh.setAttribute('class', 'new');
  live.getAttributeNames = fresh.getAttributeNames = function() { return Object.keys(this.attributes); };
  const freshSummary = doc.createElement('summary');
  freshSummary.textContent = 'Letter';
  fresh.appendChild(freshSummary);
  patcher.patchChildren(parent, [fresh], doc);
  assert.equal(parent.childNodes[0], live, 'details node must be reused');
  assert.equal(live.open, true, 'live open must win over a closed template');
  assert.equal(live.childNodes[0], summary, 'first child must be reused');
  assert.equal(live.getAttribute('class'), 'new');
  assert.equal(live.getAttribute('data-stale'), null);
}

// 3. Mid-string caret and live value survive a stale template value.
{
  const doc = makeDocument();
  const parent = doc.createElement('div');
  const live = doc.createElement('input');
  live.setAttribute('data-key', 'q');
  live.value = 'hello world';
  parent.appendChild(live);
  live.focus();
  live.setSelectionRange(5, 5);
  const fresh = doc.createElement('input');
  fresh.setAttribute('data-key', 'q');
  fresh.value = 'HELLO WORLD';
  patcher.patchChildren(parent, [fresh], doc);
  assert.equal(parent.childNodes[0], live);
  assert.equal(live.value, 'hello world', 'focused value must not be clobbered');
  assert.equal(live.selectionStart, 5);
  assert.equal(live.selectionEnd, 5);
  assert.equal(doc.activeElement, live);
}

// 4. Handler replacement fires the new handler exactly once, no stale closure.
{
  const doc = makeDocument();
  const node = doc.createElement('button');
  let oldCalls = 0, newCalls = 0;
  patcher.bind(node, 'click', () => { oldCalls++; });
  node.dispatch('click');
  assert.equal(oldCalls, 1);
  patcher.bind(node, 'click', () => { newCalls++; });
  node.dispatch('click');
  assert.equal(oldCalls, 1, 'stale handler must not fire again');
  assert.equal(newCalls, 1);
  assert.equal((node.listeners.click || []).length, 1, 'exactly one real listener');
}

// 5. Removing a sibling does not detach the focused node that remains.
{
  const doc = makeDocument();
  const parent = doc.createElement('div');
  function row(k) {
    const e = doc.createElement('div');
    e.setAttribute('data-key', k);
    return e;
  }
  const liveX = row('x'), liveY = row('y');
  parent.appendChild(liveX); parent.appendChild(liveY);
  liveY.focus();
  patcher.patchChildren(parent, [row('y')], doc);
  assert.deepEqual(key(parent), ['y']);
  assert.equal(parent.childNodes[0], liveY);
  assert.equal(liveY.parentNode, parent);
  assert.equal(doc.activeElement, liveY);
  assert.equal(liveX.parentNode, null);
}

// Deliberate navigation: a different key set changes the view.
{
  const doc = makeDocument();
  const parent = doc.createElement('div');
  function row(k) {
    const e = doc.createElement('div');
    e.setAttribute('data-key', k);
    return e;
  }
  parent.appendChild(row('a')); parent.appendChild(row('b'));
  patcher.patchChildren(parent, [row('d'), row('e')], doc);
  assert.deepEqual(key(parent), ['d', 'e']);
}

console.log('dom-patch ok');
'''
        result = subprocess.run(
            ["node", "-e", script, str(path)],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("dom-patch ok", result.stdout)
