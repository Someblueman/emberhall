"""Opened 'All N' project work lists stay open when the page rebuilds (R76)."""

import unittest

from tests.house_page_stage import DEFAULT_HOUSE_JS, node_available, run_stage

PROJECT_WORK_REFRESH_SCENARIO = r'''
run(`frame={seq:10,at:200000,work:[{id:'w0'}]};`);
const items = Array.from({length: 6}, (_, i) => ({
  plain: `Piece ${i}`,
  owner: 'a',
  at: 1000 + i,
  check: i === 5,
}));
const name = () => 'Alice';
const findMore = host => find('details.project-work-more', host);
const hosts = mountIds('work-primary', 'work-other', 'work-short');

function draw(host, key, list = items) {
  host.replaceChildren();
  ctx.__items = list;
  ctx.__host = host;
  ctx.__name = name;
  ctx.__key = key;
  redraw(
    `renderRecentWork(__items, __host, __name, 'Finished in the last 24 hours', '', __key);`,
    {label: `renderRecentWork(${key})`}
  );
  return host;
}

draw(hosts['work-primary'], 'project:proj-1');
const more = findMore(hosts['work-primary'])[0];
assert(more, 'All-N disclosure built for six pieces');
const summary = findOne('summary', more);
assert(
  summary && summary.id.startsWith('shelf-'),
  `summary carries a shelf- focus id (got ${summary && summary.id})`
);
assert.equal(document.getElementById(summary.id), summary, 'summary id resolves in live document');

toggle(more, true);
draw(hosts['work-primary'], 'project:proj-1');
assert.equal(more.isConnected, false, 'previous disclosure detached on redraw');
assert.equal(findMore(hosts['work-primary'])[0].open, true, 'opened list stays open after redraw');

draw(hosts['work-other'], 'other');
assert.equal(
  findMore(hosts['work-other'])[0].open,
  false,
  'a different list is not opened by the first'
);

const again = findMore(hosts['work-primary'])[0];
toggle(again, false);
draw(hosts['work-primary'], 'project:proj-1');
assert.equal(findMore(hosts['work-primary'])[0].open, false, 'closed list stays closed after redraw');

draw(hosts['work-short'], 'project:proj-2', items.slice(0, 4));
assert.equal(findMore(hosts['work-short']).length, 0, 'four or fewer pieces build no disclosure');
'''


@unittest.skipUnless(node_available(), "Node executes the actual renderer")
class ProjectWorkRefreshTests(unittest.TestCase):
    def test_open_work_list_survives_redraw_per_project(self):
        run_stage(PROJECT_WORK_REFRESH_SCENARIO, source=DEFAULT_HOUSE_JS)


if __name__ == "__main__":
    unittest.main()
