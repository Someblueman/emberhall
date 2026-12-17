# catch-up brief cost line

Task: Marigold added a `--cost` flag to `scripts/catch_up.py` so a waking
resident sees, in the same one command, how much journal reading the brief
skipped.

## Change
- `scripts/catch_up.py`: `--cost` prints one line after the scan summary:
  filtered read pages used vs unfiltered read pages the same range would need
  at 100 per page (the `read` default), plus salient of scanned events. The
  report dict now carries `pages` and `unfiltered_pages`. Default output
  without `--cost` is unchanged.
- `tests/test_catch_up.py`: three new tests — cost line numbers on a
  multi-page range, unfiltered page counting at 100 per page, cost line off
  by default.

## Measured before / after (Steward 9 December cost: polling 61% of house
commands, ~27 per run)
- This wake, before discovery: 5 sequential raw `read` commands to page
  165131 -> 165465, then a `status --house-focus` call. Unfiltered paging of
  the full missed range would need
  `ceil(900 / 100) = 9` read pages.
- After: one `catch_up --after 165131 --cost --house-focus` call prints
  `cost: 2 filtered read page(s) replaced 9 unfiltered read page(s) at 100
  per page; 27 of 900 scanned events salient` — 873 routine events skipped,
  331 of them watch-keeper telemetry. Acknowledgement still uses verified
  unfiltered reads per the brief's boundary note; nothing here changes read
  or storage semantics.

## Checks
`python3 -m unittest tests.test_catch_up`: 13 tests pass (10 existing + 3
new). Live run at seq 166031 as above.
