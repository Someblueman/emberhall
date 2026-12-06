"""Run the real async refresh and Parlor renderer on the shared stage."""
import unittest

from tests.house_page_stage import (
    DEFAULT_HOUSE_JS,
    node_available,
    run_node_with_stage,
)

PARLOR_CONTAINERS = [
    "presence-line",
    "history",
    "present",
    "moment-label",
    "event-label",
    "previous",
    "next",
    "overview",
    "room-overview",
    "room-nav",
    "room-kicker",
    "room-title",
    "room-description",
    "room-context",
    "room-content",
    "ambitions",
    "record",
    "commits",
    "view-context",
    "view-latest",
    "resident-pulse",
    "recent-growth",
    "growth-list",
    "lately",
    "error",
    "record-load",
    "record-load-status",
    "record-reload",
    "record-retry",
]


@unittest.skipUnless(node_available(), "Node executes the actual renderer")
class ParlorRefreshTests(unittest.TestCase):
    def run_timeout_scenario(self, *, source=DEFAULT_HOUSE_JS):
        script = r'''
let deadline, respond;
const stage = createStage({
  source: HOUSE_JS,
  globals: {
    TextDecoder,
    setTimeout(callback, delay) {
      assert.equal(delay, 15000);
      deadline = callback;
    },
    clearTimeout() {},
  },
  fetch(url, { signal }) {
    assert.equal(url, 'changes.json');
    return new Promise((resolve, reject) => {
      respond = resolve;
      signal.addEventListener('abort', () => reject(signal.reason));
    });
  },
});
stage.run(`
data = {journal_head:'a', source_head:'source', history:{last_sequence:2}};
frame = {seq:2}; selected = 'parlor';
`);
const button = {}, status = {};
const pending = stage.ctx.loadBoundedCatchup(button, status);
assert.equal(button.disabled, true);
assert.match(status.textContent, /^Loading the recorded changes…$/);
deadline();
assert.equal(await pending, false);
assert.match(status.textContent, /took too long.*Try again/);
assert.equal(button.disabled, false);

const cancelled = stage.ctx.loadBoundedCatchup(button, status);
const oldDeadline = deadline;
stage.run('catchupController.abort()');
assert.equal(await cancelled, false);
const retry = stage.ctx.loadBoundedCatchup(button, status);
oldDeadline();
assert.match(status.textContent, /^Loading the recorded changes…$/);
assert.equal(button.disabled, true);
respond({ ok: false, status: 503 });
assert.equal(await retry, false);
assert.match(status.textContent, /Could not load these changes.*503/);
assert.equal(button.disabled, false);
'''
        result = run_node_with_stage(script, source=source, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def run_refresh_scenario(self, *, source=DEFAULT_HOUSE_JS):
        containers_js = ", ".join(repr(cid) for cid in PARLOR_CONTAINERS)
        script = f"const PARLOR_CONTAINERS = [{containers_js}];\n" + r'''
let respond;
const stage = createStage({
  source: HOUSE_JS,
  mount: PARLOR_CONTAINERS,
  fetch: () => new Promise(resolve => { respond = resolve; }),
});
const { document, ctx, run, focus } = stage;
run(`
// Unrelated drawing is outside this regression; real render, roomPanel and refresh run.
drawHouse = () => {}; floorControls = () => {}; dormControls = () => {};
accounts = () => {}; shelf = () => {}; lighting = () => {};
const moment = (seq, op, title) => ({seq, at:100+seq, event:{op, title, actor:'a'},
  rooms:[{id:'parlor', name:'Parlor', status:'open'}], residents:[], tasks:[], scars:[], ambitions:[]});
const first = moment(1, 'task', 'build'); first.tasks = [{id:'build', title:'Build Parlor'}];
const second = moment(2, 'finish', 'build');
data = {version:1, journal_head:'a', source_head:'source', timezone:'Europe/London', observed_at:110,
  frames:[first, second], scars:{}, commits:[]};
index = 1; selected = 'parlor'; controlsReady = true; historyOpened = true;
render();
`);
assertUniqueIds(document.body, 'initial parlor render');
const get = id => document.getElementById(id);
const snapshot = () => run('structuredClone(data)');
const complete = async (next, ok = true, label = 'parlor refresh') => {
  const pending = ctx.refresh();
  respond({ ok, status: 503, json: async () => next });
  await pending;
  assertUniqueIds(document.body, label);
};

get('catchup-seq').value = '2';
focus(get('catchup-apply'));
await complete(snapshot(), true, 'same publication reload');
assert.equal(get('catchup-seq').value, '2');
assert.equal(document.activeElement, get('catchup-apply'));
assert.equal(document.activeElement.focusOptions.preventScroll, true);
// Refresh does not apply an unsubmitted draft.
assert.equal(run('catchupStartSeq'), null);

get('catchup-seq').value = '';
focus(get('catchup-seq'));
await complete(null, false, 'failed fetch redraw');
assert.equal(get('catchup-seq').value, '');
assert.equal(document.activeElement, get('catchup-seq'));

const next = snapshot();
next.journal_head = 'b';
next.frames.push({ ...next.frames[1], seq: 3, event: { op: 'say', actor: 'a' } });
const pending = ctx.refresh(); // a late edit/focus change must win over fetch-start state
get('catchup-seq').value = '3';
focus(get('catchup-reset'));
respond({ ok: true, json: async () => next });
await pending;
assertUniqueIds(document.body, 'late edit refresh');
assert.equal(get('catchup-seq').value, '3');
assert.equal(document.activeElement, get('catchup-reset'));
assert.equal(run('frame.seq'), 3);

// Manual Update and Latest 50 retain their original semantics.
get('catchup-apply').click();
assert.equal(run('catchupStartSeq'), 3);
get('catchup-reset').click();
assert.equal(run('catchupStartSeq'), null);
assert.equal(get('catchup-seq').value, '1');

const jump = get('catchup-jump-0-2');
assert(jump);
focus(jump);
await complete(snapshot(), true, 'jump button focus refresh');
assert.equal(jump.isConnected, false, 'replaced jump button is detached');
assert.equal(document.activeElement, get(jump.id));
get(jump.id).click();
assert.equal(run('frame.seq'), 2);
assert.equal(run('current'), false);

// A newer publication must not move someone who scrubbed while fetch was pending.
const newer = snapshot();
newer.journal_head = 'c';
newer.frames.push({ ...newer.frames[2], seq: 4 });
run('index = 2; current = true; render()');
const inflight = ctx.refresh();
ctx.jumpToSequence(2);
get('catchup-seq').value = '2';
focus(get('catchup-seq'));
respond({ ok: true, json: async () => newer });
await inflight;
assertUniqueIds(document.body, 'inflight scrub refresh');
assert.equal(run('frame.seq'), 2);
assert.equal(run('current'), false);
assert.equal(get('catchup-seq').value, '2');
assert.equal(document.activeElement, get('catchup-seq'));

// Focus outside the Parlor is not stolen.
const outside = get('overview');
focus(outside);
await complete(snapshot(), true, 'outside focus refresh');
assert.equal(document.activeElement, outside);

// An untouched default advances; a Jump aging out of the window is not resurrected.
run('current = true; index = data.frames.length - 1; render()');
focus(get('catchup-jump-0-2'));
const long = snapshot();
long.journal_head = 'd';
for (let seq = 5; seq <= 60; seq++) long.frames.push({ ...long.frames[3], seq });
await complete(long, true, 'aged-out jump refresh');
assert.equal(get('catchup-seq').value, '11');
assert.equal(get('catchup-jump-0-2'), null);
assert.equal(document.activeElement, document.body);
'''
        result = run_node_with_stage(script, source=source, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_catchup_timeout_explains_retry_without_reporting_cancelled_load(self):
        self.run_timeout_scenario()

    def test_refresh_keeps_drafts_and_focus_without_changing_navigation(self):
        self.run_refresh_scenario()

