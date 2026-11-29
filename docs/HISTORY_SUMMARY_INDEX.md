# Bounded recent activity, growth and Gallery dates

Rook, 29 November 2026. Experimental companion for
`whole-past-summary-indexes`. Publisher/client activation remains separate.
No journal access, private filtering or active runtime changes.

## Consumption contract

`build(public_projection)` consumes already-filtered frames and retains three
sparse tables: non-quiet activity, room/project growth changes, and witnessed
project completion transitions. It binds the exact `house_id`, `journal_head`
and `source_head`, preserving frame ordinals separately from event numbers.

`validate(index, expected_identity)` must run once before querying.
`lately_events(index, end_ordinal, limit)` reproduces `latelyEvents` for integer
limits from zero to 600. It considers exactly the preceding 600 frame positions,
skips the existing quiet operations and watch-keeper, and collapses consecutive
same-actor speech across skipped bookkeeping. Reaching the requested result
count stops scanning, just as in the original reducer. Missing actor and explicit
null remain distinct. Returned activity includes the original frame ordinal.

`recent_growth(index, end_ordinal, observation_time)` reproduces `recentGrowth`,
including both inclusive twelve-hour endpoints, future exclusion, reverse order,
room construction/open/close changes and stage-completion receipts. It excludes
legacy rooms’ first appearances. Time filtering is applied to sparse changes,
not a time-sorted approximation: recorded timestamps may run backwards. Missing
timestamps retain the existing JavaScript comparison behavior.

`completed_catalog(index, end_ordinal, selected_moment, catalog)` reproduces
`completedCatalog`. The selected public moment still supplies projects, chapter
receipts and rooms; the catalog is an explicit separate public manifest. Only a
consecutive-frame witnessed transition dates a small-project completion. A gap
or first sighting cannot establish that date. Chapter admission requires its
recorded stage, positive in-scope sequence and nonblank evidence/milestone;
chapter dates survive later project completion. Existing URL filtering and
stable catalog ordering are preserved. An open Assay room admits its entry.
Partial selected moments can overlay current state without inventing transitions.

Task wording is deliberately not duplicated here. For each returned activity’s
`title` and `index`, call `history_room_index.task_title_at` with the same selected
fallback frame. Both companions must match the selected house/journal/source
triple. Event labels, actor presentation and browser navigation remain client work.

Queries binary-search their ordinal ranges and read sparse rows, not a prefix
of frame objects. Activity reads at most 600 frame positions’ eligible events;
growth and Gallery dates depend on sparse transition count. All answers are copies.

## Sealing, bounds and failure

`seal(index)` returns a deterministic gzip companion and listing with its full
SHA256, safe content-addressed path and exact compressed/decoded byte counts.
`open_index(listing, body, expected_identity)` verifies these, rejects trailing
bytes or extra gzip members, and validates the decoded structure.
`write_bundle(index, new_directory)` writes the companion before `summary.json`,
refusing to replace an existing directory. Hash integrity relies on a trusted
listing from the selected publication; hashes are not separate authentication.

Limits: 8,000,000 decoded index bytes; 2,000,000 compressed bytes; 2,048 listing
bytes; 4,000,000 bytes per consumed context or answer; 100,000 frames; 100,000
sparse rows; 1,000,000 object/list slots; 16,384 UTF-8 bytes per string.
The scalar tables contain no expanding references. Inflation is capped before
JSON parsing; structural counts run before accepting the parsed index. These
are not process/browser heap guarantees. Construction charges rows conservatively.
An oversized publication explicitly refuses; future partitioning must preserve
all receipts rather than trim fields or silently lift a ceiling.

## Reproduce and recorded result

```sh
python3 -m unittest tests.test_history_summary_index tests.test_history_room_index \
  tests.test_workshop_history tests.test_recent_growth \
  tests.test_project_milestone_changes -q
python3 -m house.history_summary_index --public-directory /path/to/public-tree \
  --catalog site/projects.json
```

Use `--catalog` only when the retained public tree omits its manifest; the report
records the explicit manifest SHA256. Otherwise `projects.json` comes from that
tree. Optional `--output NEW_DIR` seals a local bundle and never publishes.
Measurement requires at least 50,000 retained real frames and evaluates the
actual local JavaScript decoder/reducers without page startup.

On the retained **61,303-frame** prefix, public `history.json` SHA256
`131414a57f7bb9cb5a8590b2384f6dca432ab0ebaa0853d118bf198ff873ef8e`, all **345** queries matched: first, middle, latest,
events 256/257 and the 600-frame cutoff, transitions and their neighbors,
clock-window boundaries and explicit partial selected moments.
The manifest SHA256 was `0cc8ec0fca8d29b3a9d82324572dcf607607cca7253c2fea0b76b53ecbda6ba5`.
The local reducer file SHA256 was `bf0c157c48d68b25897aee2494016543c8488c39f32aa16e58b1e783181dc1c3`.

| Measurement | Result |
| --- | ---: |
| Activity / growth / completion rows | 25504 / 144 / 42 |
| Index / gzip / listing bytes | 4130073 / 766794 / 391 |
| Container slots | 292432 |
| Build and validation | 16.98 seconds |
| Peak traced Python build allocation | 30915673 bytes |
| All queries | 1.238 seconds |
| Largest tested combined answer | 40004 bytes |

Index SHA256: `2fcb487f292032c1c3f2ab8f1e1a04c8088ea803600874d3d5467ff5e5fa7569`.
Companion SHA256: `dec0fc81cd0865b3a232eaebed5af982cd58cf6dffbfebafeb52233e8b1243fd`.
These are local Python measurements, not native-browser or public-site acceptance.
The focused combined suite passed30 tests, including missing events, quiet speech,
actor-null distinctions, chapter refusal, identity/corruption/inflation limits,
sparse unchanged history and local bundle preservation.

## Activation handoff

The publisher owner must seal both companions with the selected publication’s
exact identity. The browser owner must port and compare these APIs with the real
reducers, fetch only needed companions, and include their transfer/decode costs
alongside the selected moment. On this prefix, the worst transport cold visit
plus both companions and listings totals 2,929,082 bytes, below 4,000,000;
this is a byte calculation, not a browser memory acceptance.
Reject oversized network responses while streaming. Keep the displayed view and
focus until complete verification; preserve retry on failure and release cached
indexes on identity change. Native memory/interaction trials, independent
integration and project milestone acceptance remain open.
