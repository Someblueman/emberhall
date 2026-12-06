'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const DEFAULT_TAIL = 'refresh();\nsetInterval(watch,10000);\n';
const BOOLEAN_ATTRS = new Set(['open', 'hidden', 'disabled', 'checked']);
const BUBBLING_EVENTS = new Set(['click', 'input', 'change', 'keydown', 'keyup', 'submit']);

function toDataAttr(prop) {
  return 'data-' + String(prop).replace(/[A-Z]/g, ch => '-' + ch.toLowerCase());
}

function fromDataAttr(attr) {
  return attr.slice(5).replace(/-([a-z])/g, (_, ch) => ch.toUpperCase());
}

function splitTopLevel(text, delimiterChar) {
  const parts = [];
  let cur = '';
  let bracket = 0;
  let paren = 0;
  let quote = null;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quote) {
      cur += ch;
      if (ch === quote && text[i - 1] !== '\\') quote = null;
      continue;
    }
    if (ch === '"' || ch === "'") {
      quote = ch;
      cur += ch;
    } else if (ch === '[') {
      bracket++;
      cur += ch;
    } else if (ch === ']') {
      bracket = Math.max(0, bracket - 1);
      cur += ch;
    } else if (ch === '(') {
      paren++;
      cur += ch;
    } else if (ch === ')') {
      paren = Math.max(0, paren - 1);
      cur += ch;
    } else if (ch === delimiterChar && bracket === 0 && paren === 0) {
      parts.push(cur);
      cur = '';
    } else {
      cur += ch;
    }
  }
  parts.push(cur);
  return parts;
}

function parseCombinators(selector) {
  const tokens = [];
  let cur = '';
  let bracket = 0;
  let paren = 0;
  let quote = null;
  const s = selector.trim();
  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    if (quote) {
      cur += ch;
      if (ch === quote && s[i - 1] !== '\\') quote = null;
      continue;
    }
    if (ch === '"' || ch === "'") {
      quote = ch;
      cur += ch;
    } else if (ch === '[') {
      bracket++;
      cur += ch;
    } else if (ch === ']') {
      bracket = Math.max(0, bracket - 1);
      cur += ch;
    } else if (ch === '(') {
      paren++;
      cur += ch;
    } else if (ch === ')') {
      paren = Math.max(0, paren - 1);
      cur += ch;
    } else if (bracket === 0 && paren === 0 && (ch === '>' || /\s/.test(ch))) {
      if (cur) {
        tokens.push({ kind: 'compound', value: cur });
        cur = '';
      }
      if (ch === '>') {
        if (tokens.length && tokens[tokens.length - 1].kind === 'combinator') {
          tokens[tokens.length - 1].value = '>';
        } else {
          tokens.push({ kind: 'combinator', value: '>' });
        }
      } else if (tokens.length && tokens[tokens.length - 1].kind !== 'combinator') {
        tokens.push({ kind: 'combinator', value: ' ' });
      }
    } else {
      cur += ch;
    }
  }
  if (cur) tokens.push({ kind: 'compound', value: cur });
  if (tokens.length && tokens[tokens.length - 1].kind === 'combinator') tokens.pop();
  return tokens;
}

function matchesCompound(node, compound) {
  if (!node || node.nodeType !== 1) return false;
  let rest = compound.trim();
  if (!rest) return false;
  let i = 0;
  while (i < rest.length) {
    const ch = rest[i];
    if (ch === '*') {
      i++;
    } else if (ch === '#') {
      const m = rest.slice(i + 1).match(/^[A-Za-z0-9_-]+/);
      if (!m || node.id !== m[0]) return false;
      i += 1 + m[0].length;
    } else if (ch === '.') {
      const m = rest.slice(i + 1).match(/^[A-Za-z0-9_-]+/);
      if (!m || !node.classList.contains(m[0])) return false;
      i += 1 + m[0].length;
    } else if (ch === '[') {
      const close = rest.indexOf(']', i + 1);
      if (close === -1) return false;
      const body = rest.slice(i + 1, close).trim();
      const eq = body.indexOf('=');
      if (eq === -1) {
        if (!node.hasAttribute(body)) return false;
      } else {
        const attrName = body.slice(0, eq).trim();
        let expected = body.slice(eq + 1).trim();
        if (
          (expected.startsWith('"') && expected.endsWith('"')) ||
          (expected.startsWith("'") && expected.endsWith("'"))
        ) {
          expected = expected.slice(1, -1);
        }
        if (node.getAttribute(attrName) !== expected) return false;
      }
      i = close + 1;
    } else if (rest.startsWith(':not(', i)) {
      let depth = 0;
      let j = i + 4;
      for (; j < rest.length; j++) {
        if (rest[j] === '(') depth++;
        else if (rest[j] === ')') {
          depth--;
          if (depth === 0) break;
        }
      }
      if (depth !== 0) return false;
      const inner = rest.slice(i + 5, j);
      if (matchesSelector(node, inner)) return false;
      i = j + 1;
    } else {
      const m = rest.slice(i).match(/^[A-Za-z][A-Za-z0-9-]*/);
      if (!m) return false;
      if (node.tag !== m[0].toLowerCase()) return false;
      i += m[0].length;
    }
  }
  return true;
}

function matchesSelector(node, selector) {
  if (!node || node.nodeType !== 1 || !selector) return false;
  const parts = splitTopLevel(String(selector), ',').map(s => s.trim()).filter(Boolean);
  return parts.some(part => {
    const tokens = parseCombinators(part);
    if (!tokens.length) return false;
    let idx = tokens.length - 1;
    if (!matchesCompound(node, tokens[idx].value)) return false;
    let cur = node;
    idx--;
    while (idx >= 0) {
      const comb = tokens[idx].value;
      const target = tokens[idx - 1].value;
      idx -= 2;
      if (comb === '>') {
        cur = cur.parentNode;
        if (!cur || !matchesCompound(cur, target)) return false;
      } else {
        cur = cur.parentNode;
        while (cur && !matchesCompound(cur, target)) cur = cur.parentNode;
        if (!cur) return false;
      }
    }
    return true;
  });
}

class TextNode {
  constructor(text, ownerDocument = null) {
    this.nodeType = 3;
    this.nodeName = '#text';
    this.nodeValue = String(text);
    this.ownerDocument = ownerDocument;
    this.parentNode = null;
  }

  get textContent() {
    return this.nodeValue;
  }

  set textContent(value) {
    this.nodeValue = value == null ? '' : String(value);
  }

  get parentElement() {
    return this.parentNode && this.parentNode.nodeType === 1 ? this.parentNode : null;
  }

  get parent() {
    return this.parentNode;
  }

  get isConnected() {
    let cur = this.parentNode;
    while (cur) {
      if (cur._isRoot) return true;
      cur = cur.parentNode;
    }
    return false;
  }

  remove() {
    if (this.parentNode) this.parentNode.removeChild(this);
  }
}

class Element {
  constructor(tag, ownerDocument = null) {
    this.nodeType = 1;
    this.tag = String(tag).toLowerCase();
    this.tagName = String(tag).toUpperCase();
    this.nodeName = this.tagName;
    this.ownerDocument = ownerDocument;
    this.parentNode = null;
    this._isRoot = false;
    this._childNodes = [];
    this.attributes = Object.create(null);
    this.attrs = this.attributes;
    this.style = {};
    this.value = '';
    this.selectionStart = 0;
    this.selectionEnd = 0;
    this.selectionDirection = 'none';
    this.focusOptions = undefined;
    this.scrolled = false;
    this.scrollOptions = undefined;
    this._listeners = new Map();

    const el = this;
    this.dataset = new Proxy(Object.create(null), {
      get(_, prop) {
        if (typeof prop !== 'string') return undefined;
        return el.attributes[toDataAttr(prop)];
      },
      set(_, prop, val) {
        if (typeof prop === 'string') {
          el.attributes[toDataAttr(prop)] = String(val);
        }
        return true;
      },
      deleteProperty(_, prop) {
        if (typeof prop === 'string') delete el.attributes[toDataAttr(prop)];
        return true;
      },
      has(_, prop) {
        return typeof prop === 'string' && Object.prototype.hasOwnProperty.call(el.attributes, toDataAttr(prop));
      },
      ownKeys() {
        return Object.keys(el.attributes)
          .filter(k => k.startsWith('data-'))
          .map(fromDataAttr);
      },
      getOwnPropertyDescriptor(_, prop) {
        if (typeof prop !== 'string') return undefined;
        const key = toDataAttr(prop);
        if (!Object.prototype.hasOwnProperty.call(el.attributes, key)) return undefined;
        return { configurable: true, enumerable: true, value: el.attributes[key], writable: true };
      },
    });

    this.listeners = new Proxy(Object.create(null), {
      get(_, prop) {
        if (typeof prop !== 'string') return undefined;
        const list = el._listeners.get(prop);
        if (!list || list.length === 0) return undefined;
        return event => el.dispatchEvent(event && typeof event === 'object' ? { type: prop, ...event } : prop);
      },
      has(_, prop) {
        const list = el._listeners.get(prop);
        return Boolean(list && list.length > 0);
      },
      ownKeys() {
        return [...el._listeners.keys()].filter(k => (el._listeners.get(k) || []).length > 0);
      },
    });
  }

  get parentElement() {
    return this.parentNode && this.parentNode.nodeType === 1 ? this.parentNode : null;
  }

  get parent() {
    return this.parentNode;
  }

  get isConnected() {
    let cur = this;
    while (cur) {
      if (cur._isRoot) return true;
      cur = cur.parentNode;
    }
    return false;
  }

  get childNodes() {
    return this._childNodes;
  }

  get children() {
    return this._childNodes.filter(n => n.nodeType === 1);
  }

  get firstChild() {
    return this._childNodes[0] || null;
  }

  get lastChild() {
    return this._childNodes[this._childNodes.length - 1] || null;
  }

  get firstElementChild() {
    return this._childNodes.find(n => n.nodeType === 1) || null;
  }

  get nextSibling() {
    if (!this.parentNode) return null;
    const list = this.parentNode._childNodes;
    const idx = list.indexOf(this);
    return idx >= 0 && idx + 1 < list.length ? list[idx + 1] : null;
  }

  get previousSibling() {
    if (!this.parentNode) return null;
    const list = this.parentNode._childNodes;
    const idx = list.indexOf(this);
    return idx > 0 ? list[idx - 1] : null;
  }

  get id() {
    return this.attributes.id || '';
  }

  set id(val) {
    const s = val == null ? '' : String(val);
    if (s) this.attributes.id = s;
    else delete this.attributes.id;
  }

  get className() {
    return this.attributes.class || '';
  }

  set className(val) {
    const s = val == null ? '' : String(val);
    if (s) this.attributes.class = s;
    else delete this.attributes.class;
  }

  get classList() {
    const el = this;
    const tokens = () => el.className.split(/\s+/).filter(Boolean);
    const write = set => {
      el.className = [...set].join(' ');
    };
    return {
      add(...classes) {
        const set = new Set(tokens());
        for (const cls of classes) if (cls) set.add(String(cls));
        write(set);
      },
      remove(...classes) {
        const set = new Set(tokens());
        for (const cls of classes) set.delete(String(cls));
        write(set);
      },
      toggle(cls, force) {
        const name = String(cls);
        const set = new Set(tokens());
        const shouldHave = force === undefined ? !set.has(name) : Boolean(force);
        if (shouldHave) set.add(name);
        else set.delete(name);
        write(set);
        return shouldHave;
      },
      contains(cls) {
        return tokens().includes(String(cls));
      },
    };
  }

  get open() {
    return Object.prototype.hasOwnProperty.call(this.attributes, 'open');
  }

  set open(val) {
    if (val) this.attributes.open = '';
    else delete this.attributes.open;
  }

  get hidden() {
    return Object.prototype.hasOwnProperty.call(this.attributes, 'hidden');
  }

  set hidden(val) {
    if (val) this.attributes.hidden = '';
    else delete this.attributes.hidden;
  }

  get disabled() {
    return Object.prototype.hasOwnProperty.call(this.attributes, 'disabled');
  }

  set disabled(val) {
    if (val) this.attributes.disabled = '';
    else delete this.attributes.disabled;
  }

  get checked() {
    return Object.prototype.hasOwnProperty.call(this.attributes, 'checked');
  }

  set checked(val) {
    if (val) this.attributes.checked = '';
    else delete this.attributes.checked;
  }

  get textContent() {
    return this._childNodes.map(n => n.textContent).join('');
  }

  set textContent(val) {
    for (const child of this._childNodes) child.parentNode = null;
    this._childNodes = [];
    const s = val == null ? '' : String(val);
    if (s !== '') {
      const text = new TextNode(s, this.ownerDocument);
      text.parentNode = this;
      this._childNodes.push(text);
    }
    this._reconcileFocus();
  }

  _reconcileFocus() {
    if (this.ownerDocument) this.ownerDocument._reconcileActiveElement();
  }

  _coerceNode(item) {
    if (item && (item.nodeType === 1 || item.nodeType === 3)) {
      if (!item.ownerDocument && this.ownerDocument) item.ownerDocument = this.ownerDocument;
      return item;
    }
    return new TextNode(item == null ? '' : String(item), this.ownerDocument);
  }

  _detachFromOldParent(node) {
    if (node.parentNode) {
      const siblings = node.parentNode._childNodes;
      const idx = siblings.indexOf(node);
      if (idx !== -1) siblings.splice(idx, 1);
      node.parentNode = null;
    }
  }

  appendChild(node) {
    const child = this._coerceNode(node);
    this._detachFromOldParent(child);
    child.parentNode = this;
    this._childNodes.push(child);
    return child;
  }

  insertBefore(node, referenceNode) {
    if (!referenceNode) return this.appendChild(node);
    const child = this._coerceNode(node);
    this._detachFromOldParent(child);
    const idx = this._childNodes.indexOf(referenceNode);
    if (idx === -1) throw new Error('Reference node is not a child of this element');
    child.parentNode = this;
    this._childNodes.splice(idx, 0, child);
    return child;
  }

  removeChild(node) {
    const idx = this._childNodes.indexOf(node);
    if (idx === -1) throw new Error('Node is not a child of this element');
    this._childNodes.splice(idx, 1);
    node.parentNode = null;
    this._reconcileFocus();
    return node;
  }

  replaceChildren(...nodes) {
    for (const old of this._childNodes) old.parentNode = null;
    this._childNodes = [];
    for (const item of nodes) {
      const child = this._coerceNode(item);
      this._detachFromOldParent(child);
      child.parentNode = this;
      this._childNodes.push(child);
    }
    this._reconcileFocus();
  }

  append(...nodes) {
    for (const item of nodes) this.appendChild(item);
  }

  remove() {
    if (this.parentNode) this.parentNode.removeChild(this);
  }

  contains(other) {
    let cur = other;
    while (cur) {
      if (cur === this) return true;
      cur = cur.parentNode;
    }
    return false;
  }

  setAttribute(name, value) {
    const key = String(name);
    const val = String(value);
    if (key === 'id') {
      this.id = val;
      return;
    }
    if (key === 'class') {
      this.className = val;
      return;
    }
    this.attributes[key] = val;
  }

  getAttribute(name) {
    const key = String(name);
    return Object.prototype.hasOwnProperty.call(this.attributes, key) ? this.attributes[key] : null;
  }

  hasAttribute(name) {
    return Object.prototype.hasOwnProperty.call(this.attributes, String(name));
  }

  removeAttribute(name) {
    const key = String(name);
    delete this.attributes[key];
  }

  addEventListener(type, fn) {
    if (typeof fn !== 'function') return;
    const key = String(type);
    if (!this._listeners.has(key)) this._listeners.set(key, []);
    const list = this._listeners.get(key);
    if (!list.includes(fn)) list.push(fn);
  }

  removeEventListener(type, fn) {
    const list = this._listeners.get(String(type));
    if (!list) return;
    const idx = list.indexOf(fn);
    if (idx !== -1) list.splice(idx, 1);
  }

  dispatchEvent(eventOrType) {
    const event =
      typeof eventOrType === 'string'
        ? { type: eventOrType }
        : { ...(eventOrType || {}) };
    event.type = String(event.type);
    const bubbles =
      'bubbles' in event ? Boolean(event.bubbles) : BUBBLING_EVENTS.has(event.type);
    event.bubbles = bubbles;
    if (!event.target) event.target = this;
    event.defaultPrevented = false;
    let stopped = false;
    if (!event.preventDefault) event.preventDefault = () => { event.defaultPrevented = true; };
    event.stopPropagation = () => { stopped = true; };
    let cur = this;
    while (cur && !stopped) {
      event.currentTarget = cur;
      const list = [...(cur._listeners.get(event.type) || [])];
      for (const fn of list) fn.call(cur, event);
      cur = bubbles ? cur.parentNode : null;
    }
    return !event.defaultPrevented;
  }

  click() {
    this.dispatchEvent('click');
  }

  focus(options) {
    this.focusOptions = options;
    if (this.ownerDocument && this.isConnected) {
      this.ownerDocument.activeElement = this;
    }
  }

  blur() {
    if (this.ownerDocument && this.ownerDocument.activeElement === this) {
      this.ownerDocument.activeElement = this.ownerDocument.body;
    }
  }

  setSelectionRange(start, end, direction = 'none') {
    this.selectionStart = start;
    this.selectionEnd = end;
    this.selectionDirection = direction;
  }

  scrollIntoView(options) {
    this.scrolled = true;
    this.scrollOptions = options;
  }

  close() {
    this.open = false;
  }

  showModal() {
    this.open = true;
  }

  matches(selector) {
    return matchesSelector(this, selector);
  }

  closest(selector) {
    let cur = this;
    while (cur) {
      if (cur.nodeType === 1 && cur.matches(selector)) return cur;
      cur = cur.parentNode;
    }
    return null;
  }

  querySelectorAll(selector) {
    const out = [];
    const walk = parent => {
      for (const child of parent._childNodes) {
        if (child.nodeType !== 1) continue;
        if (child.matches(selector)) out.push(child);
        walk(child);
      }
    };
    walk(this);
    return out;
  }

  querySelector(selector) {
    let found = null;
    const walk = parent => {
      for (const child of parent._childNodes) {
        if (found || child.nodeType !== 1) continue;
        if (child.matches(selector)) {
          found = child;
          return;
        }
        walk(child);
      }
    };
    walk(this);
    return found;
  }
}

function allElements(root) {
  const out = [];
  if (!root || root.nodeType !== 1) return out;
  const walk = node => {
    out.push(node);
    for (const child of node._childNodes) {
      if (child.nodeType === 1) walk(child);
    }
  };
  walk(root);
  return out;
}

function duplicateIds(root) {
  const seen = new Map();
  for (const node of allElements(root)) {
    if (!node.id) continue;
    if (!seen.has(node.id)) seen.set(node.id, []);
    seen.get(node.id).push(node.tag);
  }
  const duplicates = [];
  for (const [id, tags] of seen.entries()) {
    if (tags.length > 1) {
      duplicates.push({ id, count: tags.length, tags });
    }
  }
  duplicates.sort((a, b) => a.id.localeCompare(b.id));
  return duplicates;
}

function assertUniqueIds(root, label = '') {
  const duplicates = duplicateIds(root);
  if (duplicates.length === 0) return;
  const summary = duplicates
    .map(entry => `${entry.id} (x${entry.count}: ${entry.tags.join(', ')})`)
    .join('; ');
  const prefix = label ? `Duplicate element ids rendered (${label})` : 'Duplicate element ids rendered';
  assert.fail(`${prefix}: ${summary}`);
}

function createDocument() {
  const document = {
    body: null,
    documentElement: null,
    activeElement: null,
    createElement(tag) {
      return new Element(tag, document);
    },
    createElementNS(_ns, tag) {
      return new Element(tag, document);
    },
    createTextNode(text) {
      return new TextNode(text, document);
    },
    getElementById(id) {
      const target = String(id);
      if (!target) return null;
      for (const node of allElements(document.documentElement)) {
        if (node.id === target) return node;
      }
      return null;
    },
    querySelector(selector) {
      return document.body.querySelector(selector);
    },
    querySelectorAll(selector) {
      return document.body.querySelectorAll(selector);
    },
    _reconcileActiveElement() {
      if (document.activeElement && !document.activeElement.isConnected) {
        document.activeElement = document.body;
      }
    },
  };
  document.documentElement = new Element('html', document);
  document.documentElement._isRoot = true;
  document.body = new Element('body', document);
  document.documentElement.appendChild(document.body);
  document.activeElement = document.body;
  return document;
}

function loadHouseSource(sourcePath, { stripTail = true, tail = DEFAULT_TAIL } = {}) {
  const raw = fs.readFileSync(sourcePath, 'utf8');
  if (!stripTail) return raw;
  assert(
    raw.endsWith(tail),
    `Expected ${sourcePath} to end with startup tail ${JSON.stringify(tail)}`
  );
  return raw.slice(0, -tail.length);
}

function createStage(options = {}) {
  const {
    source = path.resolve(__dirname, '..', 'site', 'house.js'),
    extraScripts = [],
    stripTail = true,
    tail = DEFAULT_TAIL,
    locationHash = '',
    fetch = () => new Promise(() => {}),
    globals = {},
    mount: initialMount = [],
  } = options;

  const document = createDocument();
  const windowListeners = new Map();
  const window = {
    location: {
      hash: locationHash,
      href: `http://localhost/${locationHash}`,
      pathname: '/',
      search: '',
    },
    history: {
      replaceState(_state, _title, url) {
        if (typeof url === 'string' && url.includes('#')) {
          window.location.hash = url.slice(url.indexOf('#'));
        }
      },
      pushState(_state, _title, url) {
        if (typeof url === 'string' && url.includes('#')) {
          window.location.hash = url.slice(url.indexOf('#'));
        }
      },
    },
    scrollY: 0,
    scrollTo(x, y) {
      if (x && typeof x === 'object' && typeof x.top === 'number') {
        window.scrollY = x.top;
      } else if (typeof y === 'number') {
        window.scrollY = y;
      }
    },
    addEventListener(type, fn) {
      if (typeof fn !== 'function') return;
      const key = String(type);
      if (!windowListeners.has(key)) windowListeners.set(key, []);
      const list = windowListeners.get(key);
      if (!list.includes(fn)) list.push(fn);
    },
    removeEventListener(type, fn) {
      const list = windowListeners.get(String(type));
      if (!list) return;
      const idx = list.indexOf(fn);
      if (idx !== -1) list.splice(idx, 1);
    },
    dispatchEvent(eventOrType) {
      const event = typeof eventOrType === 'string' ? { type: eventOrType } : { ...(eventOrType || {}) };
      const list = [...(windowListeners.get(String(event.type)) || [])];
      for (const fn of list) fn.call(window, event);
      return true;
    },
  };

  const ctx = vm.createContext({
    assert,
    document,
    window,
    location: window.location,
    history: window.history,
    fetch,
    AbortController,
    AbortSignal,
    URL,
    URLSearchParams,
    structuredClone,
    console,
    setTimeout,
    clearTimeout,
    setInterval: () => 0,
    clearInterval: () => {},
    ...globals,
  });

  for (const scriptPath of extraScripts) {
    const code = fs.readFileSync(scriptPath, 'utf8');
    vm.runInContext(code, ctx, { filename: scriptPath });
  }

  if (source) {
    const code = loadHouseSource(source, { stripTail, tail });
    vm.runInContext(code, ctx, { filename: source });
  }

  const run = code => vm.runInContext(code, ctx);

  function mount(id, tag = 'div', attrs = {}) {
    assert(id, 'mount(id) requires a non-empty id');
    assert.equal(
      document.getElementById(id),
      null,
      `mount(${JSON.stringify(id)}) failed: id already mounted`
    );
    const el = document.createElement(tag);
    el.id = id;
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    document.body.appendChild(el);
    return el;
  }

  function mountIds(...ids) {
    const out = Object.create(null);
    for (const id of ids) out[id] = mount(id);
    return out;
  }

  function toggle(details, open, { deliver = true } = {}) {
    assert(details && details.nodeType === 1, 'toggle() expects an Element');
    details.open = open === undefined ? !details.open : Boolean(open);
    if (deliver) details.dispatchEvent('toggle');
    return details;
  }

  function deliverToggle(details) {
    assert(details && details.nodeType === 1, 'deliverToggle() expects an Element');
    details.dispatchEvent('toggle');
    return details;
  }

  function focus(node, focusOptions) {
    assert(node && node.nodeType === 1, 'focus() expects an Element');
    node.focus(focusOptions);
    return node;
  }

  function redraw(fnOrCode, { checkIds = true, root = document.body, label = '' } = {}) {
    const result = typeof fnOrCode === 'function' ? fnOrCode() : run(fnOrCode);
    if (checkIds) assertUniqueIds(root, label);
    return result;
  }

  for (const id of initialMount) mount(id);

  return {
    assert,
    document,
    window,
    ctx,
    run,
    mount,
    mountIds,
    all: (root = document.body) => allElements(root),
    find: (selector, root = document.body) => root.querySelectorAll(selector),
    findOne: (selector, root = document.body) => root.querySelector(selector),
    duplicateIds: (root = document.body) => duplicateIds(root),
    assertUniqueIds: (root = document.body, label = '') => assertUniqueIds(root, label),
    toggle,
    deliverToggle,
    focus,
    redraw,
  };
}

module.exports = {
  BOOLEAN_ATTRS,
  DEFAULT_TAIL,
  Element,
  TextNode,
  allElements,
  assertUniqueIds,
  createDocument,
  createStage,
  duplicateIds,
  loadHouseSource,
  matchesSelector,
};
