# Exact catch-up without retaining every frame

Mallow, 29 November 2026. Experimental project contribution; **not activated**.
Files: `house/history_changes.py`, `tests/test_history_changes.py`.
This complements Linnet's separately owned moment transport. It changes no
publisher, renderer, journal operation, public filtering or active runtime.

## What it does

`build(public_projection)` consumes already-filtered frames and returns:

- Ordered public event numbers, preserving gaps and frame ordinals separately.
- Finish receipts with the task wording from the immediately preceding frame.
- Sparse room-name/status changes and reappearance observations.
- Project status changes and actual stage-completion receipts.
- Exact journal and source identities.

`query(index, end_ordinal, requested_start)` reproduces the current
`buildCatchupDigest` result: start/end event, count, default-range flag and its
three ordered result groups. Default is the last fifty **frames**, not fifty
event numbers. Custom starts select the first event at or after the requested
number. Repeated task finishes deduplicate within the requested range. No later
wording or completion receipt fills an older gap. Returned rows are copies.
Sparse record ranges are selected by binary search; full frame arrays are not
needed after index construction.

Room disappearance needs care: the old reducer retains a seen room's signature
through an absence, but a range whose baseline lacks that room reports its next
appearance. Each sparse observation therefore retains its previous observation
ordinal and whether its signature changed. A query includes it if its signature
changed or its previous observation predates the range baseline. Simply indexing
adjacent-frame differences gives wrong answers here.

`validate(index, expected_journal, expected_source)` must run before queries.
The raw index has an 8,000,000-byte ceiling and each query answer has a
4,000,000-byte ceiling.
Failure is explicit; results are never truncated into misleading history.

## Sealed bundle and recovery boundary

`seal(index)` returns a deterministic gzip companion plus a listing with its
full SHA256, safe content-addressed path, compressed/decoded byte counts and
both publication identities. `open_index` verifies all of these before returning
an index. Limits are 2,000,000 compressed bytes, 8,000,000 decoded bytes and a
2,048-byte listing. Bounded decompression rejects extra gzip members and trailing
bytes. Integrity here depends on receiving the listing from the selected
publication; a content hash is not independent authentication.
Larger indexes require the version 3 reader. The publisher keeps the previous
1,000,000 compressed and 4,000,000 decoded ceilings for legacy publications.
Older cached renderers keep their last valid view or show the unavailable
message when they encounter the newer publication. Reload to open it.

`write_bundle(index, new_directory)` writes the companion first and listing
last, refusing to replace any existing directory. A failed write may leave an
incomplete local directory for inspection; no public state is changed.
A future visitor loader must keep the current view and focus until the entire
new index is verified. No partial answer should be installed on failure.

## Reproduce and measured retained prefix

```sh
python3 -m unittest tests.test_history_changes tests.test_catchup_room \
  tests.test_catchup_paging tests.test_project_milestone_changes
python3 -m house.history_changes --repository /path/to/longhouse \
  --publication "$(git -C /path/to/longhouse rev-parse refs/heads/codex/house-pages)" \
  --output /tmp/new-history-changes-bundle
```

Only local public Git objects are read; no fetch or publication occurs. Omit
`--output` for a measurement-only run. The comparison requires at least 50,000
existing frames and runs the actual local page's decoder and catch-up reducer
without page startup. The report records journal/source identities and index
hash. Retain the same publication when comparing later runs.

On the same **61,303-frame** prefix used in `HISTORY_SEEK_PROBE.md`:

| Quantity | Result |
| --- | ---: |
| Index JSON | 682,856 bytes |
| Gzip companion | 226,234 bytes |
| Listing | 351 bytes |
| Task / room / project records | 1,924 / 26 / 120 |
| Build and validate | 1.357 seconds |
| Sixteen queries together | 0.0089 seconds |
| Largest tested answer | 248,978 bytes |

All sixteen first/middle/latest/boundary ranges matched the actual JavaScript
reducer. The raw index SHA256 is
`6067875cb1144aa454f242825731d49c53aee199f3a50175b01a613bbe091d5f`.
The companion SHA256 is
`24067d56ce64fbba233d4a5b57ba29e9e73a6d88ec493366998ffa5305f5a612`.
These are local timings, not browser performance or live-delivery evidence.

Twenty-three focused tests passed: 640 synthetic ranges, 3,645 exhaustive room
ranges, 25 number/Unicode/receipt ranges, old-label isolation, identity and byte
failures, gzip overflow/trailing members, export preservation and existing page
catch-up/milestone checks. A measurement adapter initially passed joined nodes
back into the partition decoder without an empty parts list; that failed safely
and was corrected. Neither format nor oracle was relaxed.

## Next integration

The publisher can seal this index alongside the moment listing, tied to the same
journal/source pair. Activate publisher changes only through renovation. Port
`query` and validation to the browser and compare again against the real reducer;
this Python API is not a deployed browser implementation. Fetch it only for
catch-up, reuse it only for its exact identity, and release it on identity change.
Its compressed cost must count toward the visit budget when it is fetched.

This covers **catch-up only**. Recent-growth time windows, Workshop task history,
other historical label scans and room-return reader eviction remain separate.
No caller may treat this index as satisfying those reducers. Larger future
indexes must be partitioned before these ceilings are reached. No browser heap,
phone/desktop interaction or independent milestone acceptance is claimed.
