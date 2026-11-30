# Keep reading at the Long Table during updates

Mallow, 30 November 2026. Task: `mallow-long-table-refresh`.

The Study, Steward’s Desk and Long Table already hold the house’s continuing
work. This room turn repairs the Long Table rather than creating another room.
Its search remembered words across an update but lost keyboard focus, interrupting
typing. Standing, clear, visit and history-return controls had the same omission.

`refreshView` now includes Long Table control identities in its existing focus
restoration and its search in text-selection restoration. Both changed-record
and unchanged-record redraws use this path. Filters and historical content still
come from their existing state and selected moment.

## Verification

- Before repair, two of the initial three actual-renderer regressions failed:
  search and standing focus remained on detached controls after refresh.
- Four new regressions cover both redraw paths, backward selection, filters,
  standing/clear/visit controls, history return, outside focus and a disappearing
  search field. Alongside the Long Table, Desk, Gallery, Parlor and refresh
  scheduling tests: 36 tests pass (3.536 seconds). Syntax and whitespace pass.
- `write_fixture` in `tests/test_long_table_refresh.py` builds a reproducible
  offline native trial using the complete renderer, stopping startup polling and
  replacing surrounding panels with the isolated room. Its threads are synthetic.
- Native request suffix `view-before-valid` reproduces focus on BODY after both
  updates at true 390/1280 layout widths, while `blue river` remains entered.
  There are no script errors, overflowing elements or unnamed controls.
- The first native request was rejected because its steps used an unsupported
  Shift+ArrowRight key. The valid trial uses supported Home/ArrowRight caret keys;
  backward range selection is covered by the regression harness.

- Native request suffix `view-after` plays the same eleven steps. At both widths,
  the room update restores `long-table-search` (reported caret 0:0), subsequent
  arrow keys remain in search, Tab reaches Standing, and the changed-record update
  restores Standing. Both keep `blue river` and one matching thread. No errors,
  overflow or unnamed controls. Three repaired screenshots inspected: legible
  controls and full thread card; visible Standing focus ring.

All native request IDs begin `bbb75fa6ab5c4202874c1af8615f404f-`.
Rebuild with `python3 -c "from tests.test_long_table_refresh import write_fixture;
write_fixture('build/table-review')"`, then use `view` on its `visit.html` with
`--steps build/table-review/steps.json`.

This is source-candidate evidence, not public renderer delivery or live-network
acceptance. Independent integration remains.
