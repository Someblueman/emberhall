'use strict';
/* DomPatch: zero-dependency keyed DOM patcher.
 * Morphs a live subtree toward a freshly built template subtree,
 * reusing nodes by data-key (or id) so live <details>.open, focused
 * inputs and their carets survive a refresh. Runnable standalone in
 * Node and loadable directly with site/house.js and site/index.html.
 * See patch-the-page-in-place brief: no publisher asset needed; a
 * later slice may inline this file or load it as a room script.
 */
(function (global) {
  var handlersByNode = typeof WeakMap !== 'undefined' ? new WeakMap() : null;
  var fallbackHandlers = [];

  function ownerDoc(node) {
    var doc = node && node.ownerDocument;
    if (doc) return doc;
    if (global && global.document) return global.document;
    return null;
  }

  function activeElement(doc) {
    return doc ? doc.activeElement : (global && global.document ? global.document.activeElement : null);
  }

  function nodeTag(node) {
    return (node && (node.tagName || node.nodeName) || '').toUpperCase();
  }

  function isText(node) {
    return !!node && (node.nodeType === 3 || node.nodeName === '#text');
  }

  function getNodeKey(node) {
    if (!node || isText(node)) return null;
    var key = null;
    if (node.getAttribute) {
      key = node.getAttribute('data-key');
      if (key !== null && key !== undefined && key !== '') return String(key);
      key = node.getAttribute('id');
      if (key !== null && key !== undefined && key !== '') return String(key);
    }
    if (node.id !== undefined && node.id !== null && node.id !== '') return String(node.id);
    return null;
  }

  function handlersFor(node) {
    if (handlersByNode) {
      var existing = handlersByNode.get(node);
      if (!existing) {
        existing = {};
        handlersByNode.set(node, existing);
      }
      return existing;
    }
    for (var i = 0; i < fallbackHandlers.length; i++) {
      if (fallbackHandlers[i].node === node) return fallbackHandlers[i].handlers;
    }
    var created = {};
    fallbackHandlers.push({ node: node, handlers: created });
    return created;
  }

  /* Single-slot binding: one real listener per (node, type), latest
   * handler wins, so reused nodes never fire stale closures and never
   * accumulate duplicate listeners. */
  function bind(node, type, handler) {
    var bag = handlersFor(node);
    bag[type] = typeof handler === 'function' ? handler : null;
    if (bag[type + ':attached']) return bag[type + ':attached'];
    var attached = true;
    bag[type + ':attached'] = attached;
    function dispatch(event) {
      var current = bag[type];
      if (typeof current === 'function') current.call(node, event);
    }
    if (node.addEventListener) node.addEventListener(type, dispatch);
    return dispatch;
  }

  /* Unkeyed children pair up in order among same-tag siblings. */
  function patchAttributes(live, next, doc) {
    var tag = nodeTag(live);
    var isFocused = activeElement(doc) === live || activeElement(ownerDoc(live)) === live;
    var isEditable = tag === 'INPUT' || tag === 'TEXTAREA';
    var savedValue = live.value;
    var savedSel = null;
    if (isEditable && isFocused) {
      savedSel = {
        start: typeof live.selectionStart === 'number' ? live.selectionStart : null,
        end: typeof live.selectionEnd === 'number' ? live.selectionEnd : null,
        direction: live.selectionDirection
      };
    }
    if (live.attributes && next.attributes) {
      var liveNames = live.getAttributeNames ? live.getAttributeNames() : Object.keys(live.attributes);
      var nextNames = next.getAttributeNames ? next.getAttributeNames() : Object.keys(next.attributes);
      for (var i = 0; i < liveNames.length; i++) {
        var name = liveNames[i];
        if (tag === 'DETAILS' && name === 'open') continue;
        if (!nextNames.includes(name)) {
          if (live.removeAttribute) live.removeAttribute(name);
          else delete live.attributes[name];
        }
      }
      for (var j = 0; j < nextNames.length; j++) {
        var n = nextNames[j];
        if (tag === 'DETAILS' && n === 'open') continue;
        var value = next.getAttributeNames ? next.getAttribute(n) : next.attributes[n];
        if (live.getAttributeNames && live.getAttribute(n) === value) continue;
        if (live.setAttribute) live.setAttribute(n, value);
        else live.attributes[n] = String(value);
      }
    }
    /* Mirror plain properties a template may set on a fresh node. */
    if (isEditable && !isFocused) {
      if (next.value !== undefined) live.value = next.value;
    }
    if (tag === 'DETAILS') {
      /* Live open wins: a template built closed must not close a card
       * the visitor has open (morphdom warning in the brief). A
       * deliberate change must go through bind or direct property. */
      if (next.open !== undefined && next.__domPatchOpen === true) {
        live.open = !!next.open;
      }
      return;
    }
    if (isEditable && isFocused) {
      live.value = savedValue;
      if (savedSel && savedSel.start !== null && live.setSelectionRange) {
        live.setSelectionRange(savedSel.start, savedSel.end, savedSel.direction);
      } else if (savedSel && savedSel.start !== null && live.selectionStart !== undefined) {
        live.selectionStart = savedSel.start;
        live.selectionEnd = savedSel.end;
      }
    }
  }

  function patchText(live, next) {
    if (live.textContent !== next.textContent) live.textContent = next.textContent;
  }

  function patchElement(live, next, doc) {
    if (!live || !next) return live;
    if (isText(live) && isText(next)) {
      patchText(live, next);
      return live;
    }
    if (nodeTag(live) !== nodeTag(next)) {
      /* Tag change cannot reuse in place; caller (patchChildren)
       * replaces the node. Return live unchanged here. */
      return live;
    }
    patchAttributes(live, next, doc);
    if (next.childNodes && live.childNodes) {
      patchChildren(live, next.childNodes, doc || ownerDoc(live));
    }
    return live;
  }

  function moveNode(parent, node, before) {
    var doc = ownerDoc(parent);
    var active = activeElement(doc);
    var containsFocus = !!(active && (active === node || node.contains && node.contains(active)));
    if (node.parentNode === parent && typeof parent.moveBefore === 'function') {
      try {
        parent.moveBefore(node, before || null);
        return;
      } catch (e) { /* fall through to insertBefore */ }
    }
    var start = containsFocus ? active.selectionStart : null;
    var end = containsFocus ? active.selectionEnd : null;
    var direction = containsFocus ? active.selectionDirection : undefined;
    if (parent.insertBefore) {
      parent.insertBefore(node, before || null);
    } else if (parent.appendChild) {
      parent.appendChild(node);
    }
    /* insertBefore would blur in a real browser; restore focus and
     * caret on the same node so reordered lists stay put. */
    if (containsFocus && active && active.focus) {
      active.focus({ preventScroll: true });
      if (typeof start === 'number' && active.setSelectionRange) {
        active.setSelectionRange(start, end, direction);
      } else if (typeof start === 'number' && active.selectionStart !== undefined) {
        active.selectionStart = start;
        active.selectionEnd = end;
      }
    }
  }

  function patchChildren(parent, nextChildren, doc) {
    var next = nextChildren ? Array.prototype.slice.call(nextChildren) : [];
    var existing = parent.childNodes ? Array.prototype.slice.call(parent.childNodes) : (parent.children ? Array.prototype.slice.call(parent.children) : []);
    var used = {};
    var byKey = {};
    var i, k;
    for (i = 0; i < existing.length; i++) {
      k = getNodeKey(existing[i]);
      if (k !== null && !byKey[k]) byKey[k] = existing[i];
    }
    var desired = [];
    for (i = 0; i < next.length; i++) {
      var nextNode = next[i];
      var key = getNodeKey(nextNode);
      var reuse = null;
      if (key !== null && byKey[key] && !used[Object.keys(used).length] && existing.indexOf(byKey[key]) !== -1) {
        var candidate = byKey[key];
        var alreadyUsed = false;
        for (var u in used) if (used[u] === candidate) { alreadyUsed = true; break; }
        if (!alreadyUsed && nodeTag(candidate) === nodeTag(nextNode)) reuse = candidate;
      }
      if (!reuse && key === null) {
        // Unkeyed siblings pair in order, including the first child.
        for (var m = 0; m < existing.length; m++) {
          var e = existing[m];
          var seen = false;
          for (var slot in used) if (used[slot] === e) { seen = true; break; }
          if (!seen && getNodeKey(e) === null && nodeTag(e) === nodeTag(nextNode)) {
            reuse = e;
            break;
          }
        }
      }
      if (reuse) {
        used['slot' + i] = reuse;
        patchElement(reuse, nextNode, doc || ownerDoc(parent));
        desired.push(reuse);
      } else {
        desired.push(nextNode);
      }
    }
    /* Remove live nodes that did not survive. */
    for (i = 0; i < existing.length; i++) {
      var old = existing[i];
      var kept = false;
      for (var n = 0; n < desired.length; n++) if (desired[n] === old) { kept = true; break; }
      if (!kept && old.parentNode === parent && parent.removeChild) {
        /* Never detach the focused node itself when it survives
         * elsewhere; survivors are already in desired, so removals
         * only touch nodes leaving the tree. */
        parent.removeChild(old);
      }
    }
    /* Place desired nodes in order without blurring focus. */
    for (i = 0; i < desired.length; i++) {
      var want = desired[i];
      var ref = parent.childNodes && parent.childNodes[i] ? parent.childNodes[i] : null;
      if (want !== ref) moveNode(parent, want, ref);
    }
    return desired;
  }

  function patch(live, next, doc) {
    return patchElement(live, next, doc);
  }

  var api = {
    getNodeKey: getNodeKey,
    patchChildren: patchChildren,
    patchElement: patchElement,
    patchAttributes: patchAttributes,
    patch: patch,
    bind: bind
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (global) {
    global.DomPatch = api;
  }
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this));
