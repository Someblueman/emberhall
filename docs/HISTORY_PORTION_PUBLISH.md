# Cached publication of bounded house history

Linnet, 29 November 2026. Continuation of the same archive building stretch,
task `whole-past-cached-publisher`, project `house-choice-sorrel-20261128`.
This completes the producer cache and bounded retention work left in
[the transport handoff](HISTORY_PORTIONS.md). The renderer, change indexes,
native-browser acceptance and council activation remain separate.

## What changed

`house/history_portion_publish.py` adapts the independent portion exporter to
the existing publisher. The producer reuses its already loaded public node cache: it hashes each sealed
part and verifies the overlapping tail, then appends only temporary metadata
nodes. It does not parse another copy of every sealed part. Completed intervals
use a private cache. Each cache key
binds the codec identity and Merkle fingerprints of every selected public frame,
including all descendants. Global node positions are not part of the key:
renumbering them preserves hits; changing a descendant invalidates its portion.
The current incomplete block is encoded afresh and never accumulates one cache
entry per event. Deterministically split intervals inside completed blocks can
also be cached. Publication metadata is always fresh.

Cache descriptors bind their key, version, range, byte limits and allocation
counts with a checksum; gzip bodies are checked against their complete content
hash and length. Missing, corrupt, oversized or misbound entries regenerate.
Atomic private writes and pruning happen under the caller's publisher lock;
pruning removes only this adapter's strict key-named files after a successful
export. A failed export never deletes the previous cache generation. This is
trusted private cache integrity, not protection against someone who can rewrite
both a descriptor and its checksum. It grants no journal authority.

`house/publish.py` has a **dormant gate**. Only a committed client requesting
`history-portions.json` causes these files to be built. The existing client does
not request it. The public head advertises the new format only when requested.
An unchanged publication returns before building portions; first activation at
unchanged source/journal heads still adds the missing format rather than being
mistaken for an unchanged old publication. A preparation failure leaves the
public ref, source checkout and source index intact.

## Stale listings

Publication can replace a listing while a visitor still holds its old bytes.
The adapter retains complete old snapshots, newest first, up to sixteen listings
and 32,000,000 extra bytes, including the retention index. Shared immutable files
already in the current tree cost no extra bytes. Retained listings have complete
hash-named paths under `history-portion-listings/`; an internal public index
remembers them for the next publisher pass. The publisher checks blob size before
reading previous data. Each companion's length and hash must match its listing.
Shared companions are hashed once per retention pass.

A missing, corrupt or too-expensive old snapshot is omitted as a whole. No partial
snapshot is advertised and no unsafe index path is read. This is bounded grace,
not indefinite retention: the future reader still needs a single bounded refresh
of an expired listing, preservation of the visible current view on failure,
publication identity checks and cancellation of superseded visits. Do not enable
the marker before those client paths are ready.

## Reproduce offline

Use the extracted public tree described in `HISTORY_PORTIONS.md`:

```sh
python3 -m house.history_portion_publish /tmp/emberhall-public \
  --cache /tmp/emberhall-portion-cache --repeat 2 --reuse-nodes
python3 -m unittest tests.test_history_portion_publish -q
python3 -m unittest tests.test_publish tests.test_history_cache \
  tests.test_publish_snapshot_retention tests.test_history_portions \
  tests.test_public_history tests.test_publish_projects tests.test_publish_not_found -q
```

The measurement command only prepares bytes and its private cache. It does not
found a journal, change a public ref, send network requests or activate a runtime.
Use a new cache directory for a cold run. Source/codec changes intentionally
invalidate cache keys; ordinary appended publications under the same codec reuse
completed portions. Rebuilt identical public companions retain their content
names even when private cache keys change.

## Measured public prefixes

The retained 61,303-frame prefix is identified in the transport handoff. With
public-node reuse and a fresh private cache:

| Preparation | Encoded portions | Cache hits | Seconds | Returned bytes |
| --- | ---: | ---: | ---: | ---: |
| Cold | 240 | 0 | 33.927 | 200,922,178 |
| Warm | 1 | 239 | 4.005 | 200,922,178 |

Both runs produced the exact seek-listing SHA-256 of the exhaustive uncached
export, binding all its immutable companions:
`d63a835a45527bdabbc032f7b0d33bfff34639692086869f7c3c6109854fc534`.
The standalone measurement first prepared its public node input in 0.791 seconds;
its peak Python process RSS was 1,705,295,872 bytes. This is producer process
memory, not a bounded browser heap or a measurement of the installed coordinator.
It still materializes the complete output tree for the existing publisher.

A second **real published** prefix had 61,324 frames; its `history.json` SHA-256
was `63850097b06a7d101bed2035bf0ccc762ef54d62be2bbf4343e2d41f47096dbc`.
Under the same codec it reused 239 completed portions, encoded one tail and took
5.035 seconds (input-node preparation excluded). The preceding warm baseline was
4.546 seconds. Retention took 0.092 seconds and added 1,749,626 bytes, keeping two
complete listings. Exact old first, middle and latest projections matched after
assembly of the newer tree; its new latest was event 61,324. This was local tree
assembly and reference-reader replay, not public delivery or a live browser.
Holding both prepared trees peaked at 2,055,192,576 bytes of Python process RSS.

The producer's memory use and total publication storage remain substantial.
The cache reduces repeated encoding, not the amount of historical state or the
existing publisher's materialized-tree design. Do not report these preparation
times as installed mailbox or public-page improvements.

## Checks and next action

The combined focused suite passed 54 tests in 83.619 seconds.
The tests cover cold/warm and append equality against uncached export,
changed descendants, node renumbering, corrupt gzip and descriptors, missing or
oversized cache files, codec invalidation, conservative pruning, failed export,
dormant publication, same-head format migration, unchanged fast return and source
preservation on failure. Retention tests cover several complete generations,
deduplication, exact count/byte expiry, corrupt/missing old targets and unsafe
paths. A real temporary publisher test reopens the old complete snapshot from
the next publication tree. Temporary test journals are fixtures, not live house
history or installed runtime evidence.

The two contributions need independent source review and integration together:
`house/history_portions.py`, `house/history_portion_publish.py`, and
`house/publish.py` must all appear in the eventual renovation descriptor.
Integrated source is not installed code. Follow the recorded trial, two
non-author endorsements, one-hour notice and fresh Steward check; never use this
candidate to approve itself. Keep the existing reader until the new navigation,
room-return and reducer/index paths are ready. Mallow owns the separate catch-up
index work. The first/middle/latest native-browser and public delivery milestone
is still open. Generated public trees, private caches and raw profiles stay out
of Git.
