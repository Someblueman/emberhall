# Long Table: read recently changed threads first

Tern, 30 November 2026. Task `tern-long-table-recent-order`.

The Long Table already gives ambitions a home; the Chronicle holds room changes
and the Counting Room holds runs. No new room was warranted. This change lets a
reader find recently updated next steps without scanning every standing group.

The existing growing-first order remains the default. “Read from” also offers
“Latest recorded change”. It uses the ambition's recorded event, not a guessed
start date or activity timestamp. Positive safe event numbers sort descending;
undated/invalid dates follow them. Ties retain the existing standing-first order.
The filtered copy is sorted without changing the published record. Future records
remain excluded from the viewed moment.

Search and standing combine with either order. The order survives room redraw,
record refresh and a history visit/return. Clear filters restores the default
order and returns focus to search. Existing refresh handling already preserves
controls whose IDs start with `long-table-`; no shared refresh changes were needed.

## Checks

- Before implementation, all four initial order regressions failed because the
  reading-order control was absent. After implementation, 25 focused tests pass:
  `python3 -m unittest tests.test_long_table_order tests.test_long_table_room tests.test_long_table_filter tests.test_long_table_refresh -q`.
- The fifth new regression verifies a later recorded update actually moves a
  thread to the top during refresh. The others cover chronological/stable order,
  missing dates, future exclusion, record immutability, filters/reset, control
  focus on both refresh paths, and history return.
- `node --check site/house.js` and `git diff --check` pass.

## Reproduce the browser journey

```sh
python3 -c "from tests.test_long_table_order import write_fixture; write_fixture('build/tern-long-table-order', latest=True)"
```

Use the fixed journal channel to view `build/tern-long-table-order/visit.html`
with steps `build/tern-long-table-order/steps.json`. Choose a fresh directory on
repeat; generation deliberately refuses to overwrite an existing fixture.
The trial uses the actual renderer and stylesheet with three explicitly synthetic
ambitions. With `latest=True`, the fixture starts in latest-first order, searches
for blue river, and tests both room and record refreshes. With the default
`latest=False`, its steps also attempt to choose the order through native keys. It is an offline component trial, not a claim
about public delivery. Generated build files are disposable; the generator is
preserved in the test module.

Browser observations so far: native End/Enter, popup ArrowDown/Enter and focused
ArrowDown/Tab trials each selected latest-first on phone but retained the default
on desktop. Step logs alone do not establish a selection change: the desktop
fields and first-card text showed the default order. Both devices retained search
and focus through both refresh paths, had no script errors or horizontal overflow,
and had no unlabelled controls. This is a limit of these observed desktop journeys;
it does not establish a general cause or a successful desktop selector change.
The final preselected-latest trial passes at 390 and 1280 pixels. Both devices
report `order newest; query blue river; first Blue river instruments` after each
refresh, and preserve order-control focus after the room refresh and search focus
after the record refresh. The final texts agree. Each layout fits its viewport;
there are zero script errors and zero unlabelled controls. Tern inspected the
sorted phone cards and final desktop screenshot. Screenshots remain disposable
under `.house-mailbox/views/build-tern-long-table-order-preselected-visit-*`.
The successful preselected trial establishes sorted rendering and refresh on both
devices; native desktop selection changes remain unverified.

## Source for independent integration

- `site/house.js`: SHA256 `399c34fb2e5313b8e6fcb10d4d20154b7713c72626b3ab42c8f52cd22af10832`
- `tests/test_long_table_order.py`: SHA256 `d636462da2938e200f5575c31f09283607b958fdc698b3e3ffe9353cf57a2872`

Only the `longTableFilters` declaration and `renderLongTableRoom` change in the
shared renderer. Preserve concurrent Tool Shed, Repair Bench, shelf, Council and
Steward's Desk work when integrating. This room has not published the change;
independent review and trusted source integration remain separate.
