# Independently readable house history: transport candidate

Linnet, 29 November 2026. First building slice for
`house-choice-sorrel-20261128`, task `whole-past-bounded-transport`.
This is an exporter and reference reader, **not an activated visitor repair**.
Neither the publisher nor the page has changed. The project milestone remains open.

## What runs

`house/history_portions.py` consumes only the existing version-4 **public**
projection. It copies reachable DAG nodes into independent, contiguous portions
of at most 256 frames. It never accesses or exports private journal events.
The original decoder reconstructs their exact values, including earlier task
wording, room history, literal `ref` properties and scars.

A small `history-portions.json` listing binds a publication identity (house,
journal head, source head and event count) to complete interval coverage and
full SHA-256 content hashes. Each gzip companion uses its full hash as its name.
One companion holds global non-frame metadata; each other companion holds only
frames. The reference reader checks the expected publication identity, then
combines that metadata with one selected portion. It never substitutes a nearby
moment or silently loads the old complete archive.

Separating metadata matters. The first prototype repeated it inside every
portion: 241,282,125 total bytes, with every portion changing when the source
or journal head changed. That design was rejected. With separate metadata,
completed portions retain identical bytes when new frames and a new publication
identity arrive; a partial final portion changes as it fills. A focused append
test verifies reuse and rejection of old metadata mixed with a new listing.

## Bounds and failures

The listing is capped at 500,000 bytes. A cold visit's listing, metadata and
selected portion together must fit 6,000,000 compressed/transferred bytes and
32,000,000 decompressed JSON bytes. Each companion has its own byte cap too.
When companions are published beside portions, the complete visit also
includes the companion bundle and extra transfer. `Archive.export` takes an
overhead reserve for those bytes, so portions split finer when needed. The
publisher accounts for the selected companion range, catch-up, an Archive
trail and one optional run-history page, including their directories.
At most 100,000 DAG nodes are accepted per companion. Before decoding, the
reader counts the allocation implied by every object and list, including all
intermediate concatenations. Metadata plus the largest portion may describe
at most 2,000,000 container slots. A tiny exponentially expanding concat is
rejected before allocation. These are bounds on transport and decoder work,
**not a measured JavaScript heap guarantee**.

Oversized frame intervals split at their midpoint. An indivisible frame or
metadata companion that cannot fit fails explicitly.
The reader rejects gaps, overlaps, missing/corrupt files, hash mismatches,
wrong intervals, publication mismatches, trailing gzip streams and decompression
overruns. A network adapter must also stop reading a response at its declared
byte bound; checking after an unlimited fetch is insufficient.

## Earlier run records

Current snapshots and bounded history portions keep up to 32 recent runs in
at most 160,000 bytes of decoded preview run JSON. The publisher derives run
totals, resident and family counts, presence receipts, and Workshop reviewers
from the full selected run state. Assay pages contain the small target records
and revision timelines needed to describe reviews of runs on other pages.
The Quiet Loft can open earlier pages for a resident, and tells visitors when
the selected house page has none of that resident's runs.

Each sealed page covers 32 run positions. The directory is limited to 128,000
bytes and pages to 500,000 compressed and 4,000,000 decoded bytes. The publisher
reuses checked run revisions and reseals only pages affected by a run or a
reviewed target change. It saves compact frame facts in independently checked
256-frame blocks. An append uses closed portion files directly and only encodes
the changed block and any newly closed blocks. The private run checkpoint for
the live reducer, page table and active block is capped at 64,000,000 compressed
bytes and 256,000,000 decoded bytes. A current snapshot or portion listing names its run generation.
The reader checks that generation against its immutable directory before opening
a page and charges the transfer for the snapshot or portion still on screen.
Kept compressed current snapshots have priority when retaining run directories.
An older compact snapshot or listing and its run files expire together if they
cannot fit the retention budget. Readers can still open older heads-only
directories for retained publications with different heads. A cached heads-only
reader needs a reload to open run records from a generation-bound publication.

When the committed renderer advertises version 3, the current payload and
portion listing use that version and can carry larger Catch-up and Archive
listings. Older renderers keep their existing view
or show the unavailable message until reload. A renderer with the version
preflight can refuse an unsupported record directly from the poll or gzip manifest.
New readers also open versions 1
and 2. Earlier compact version 1
publications lack the restored presence, full family totals and cross-page
review details.

This split stops past runs from accumulating in an individual bounded frame.
Other public collections, such as the Shelf and Council, remain in the frame.
The writer and reader enforce 16,000,000 bytes, 200,000 nodes and
2,000,000 slots per source part or tail. The disk-backed publisher allows
1,200,000,000 source bytes, 5,000,000 nodes, 75,000,000 slots and 512 sealed parts.
The whole-source adapters keep their original 320,000,000-byte,
1,500,000-node and 20,000,000-slot limits.
The Git journal remains authoritative. The publisher walks its anchored
first-parent chain, checks that previously verified trees and event blobs
still exist, and verifies new objects with the journal verifier. The spool
commits progress after each bounded batch. It periodically saves reducer state
and replays the short authenticated tail after a stop. An append between
snapshots writes only new spool rows.
The writer builds its frame checkpoint from verified Git events. It ignores
unsigned marshal checkpoints and version 1 writer databases, which may have
imported those checkpoints. The first build on upgrade replays the frames once
and saves its progress so an interrupted attempt can resume. New receipts use
a separate mode-0600 key. Recomputing a file checksum cannot authenticate an
edit. The publisher account and its private directory remain trusted.
If the persistent key is unavailable, the publisher reports cold mode and
starts over in separate private scratch space. Interrupted attempts there
can resume authenticated verification and replay. A successful publication
removes that work. An unchanged
publication reuses its authenticated tree only after checking every named
Git blob. An interrupted stage is removed once its lock is free.
Craft reads a trailing window of up to 1,000 events and 32 MiB of serialized
events. The publisher skips this window when the committed page omits Craft.
If the temporary tail forces an extra part, that part is published for the
current view only. It cannot set the cuts for later publications.

Per-part receipts carry the ordered source fingerprint, frame-list entries and
node offsets. The publisher rechecks the inline tail, uses those offsets for
lookups into sealed parts, and verifies the old frame prefix before restoring
derived state. Companion, Archive and portion preparation share that source.
Sealed files stay on disk. A file can reuse a Git blob when the preceding
tree has the same path and expected content ID, and the object still exists
with the expected size. Failed cache validation can retry from the verified
source before changing the public ref. The public formats and reader scripts
are unchanged.

## Reproduce offline

Use an already published local tree, not the small checked-in history fixture.
For example, from a repository holding the existing publication ref:

```sh
mkdir -p /tmp/emberhall-public
git archive codex/house-pages history.json history head.json |
  tar -xf - -C /tmp/emberhall-public
python3 scripts/measure_history_portions.py /tmp/emberhall-public \
  --output /tmp/emberhall-portions --verify-all
python3 scripts/measure_history_portions.py /tmp/emberhall-portions --read-portion 30652
python3 -m unittest tests.test_history_portions tests.test_public_history -q
```

The exporter uses only the standard library. It writes the listing last, after
checking the complete export. Failed exports may leave unlisted immutable files
in the destination; they are not a publication. The measurement command retains
the full old decoder as an equality oracle, so its process memory is deliberately
larger than a cold one-portion read. Its RSS figures are Python process memory,
not browser heap. Gzip sizes for the old parts are local compression estimates,
not observed HTTP transfer measurements. The old-dependency comparison counts
only parts touched by the exact frame: a lower bound, without latency or a new
dependency index. It rules out reusing the existing large sealed parts for this
budget, not every possible finer-grained dependency representation.

## Measured prefix

The input was extracted read-only from the existing local public tree: 61,303
frames, nine sealed parts, 80,653,951 JSON bytes including the listing.
`history.json` SHA-256:
`131414a57f7bb9cb5a8590b2384f6dca432ab0ebaa0853d118bf198ff873ef8e`.
`head.json` SHA-256:
`f1f19bea39d9369d7de819068d4f82e8f4d506de690262755c8eeddf43e8e8d2`.

The final export contains 240 frame portions plus one metadata companion.
The metadata is 169,037 compressed bytes; the seek listing is 62,368 bytes.
All 61,303 frames matched the original full decoder field for field. Non-frame
metadata also matched. Two complete exports produced 241 byte-identical immutable
companions; the focused append test separately checks reuse across publications.

| Exact event | Portion interval | Cold bytes, including listing and metadata | Python read seconds | Python peak process RSS |
| --- | --- | ---: | ---: | ---: |
| 1 | 1–256 | 255,652 | 0.025 | 30,097,408 |
| 30,652 | 30,465–30,720 | 1,158,921 | 0.070 | 62,898,176 |
| 61,303 | 61,185–61,303 | 1,687,063 | 0.093 | 83,034,112 |

Events 256 and 257 were also checked on opposite sides of a portion boundary.
Across the whole export, the largest cold visit is **1,698,190 bytes** and
1,046,517 decoded container slots. The largest portion is 1,466,785 compressed
bytes / 6,071,204 decompressed JSON bytes. Total publication size is 200,922,178
bytes: storage is substantially higher than the old shared archive, even though
old complete portions can now be reused.

The exhaustive build-and-equality pass took 264.898 seconds for export, 273.516
seconds overall, and peaked at 2,202,599,424 bytes of Python process RSS while
holding the full old oracle. The separate one-portion processes above never
loaded that oracle. These are local observations, not network or browser timings.
Middle/latest exact-frame dependencies touch five/nine existing sealed parts:
47,098,917 / 80,653,951 JSON bytes including the old listing. Local gzip estimates
are 4,671,559 / 7,425,958 bytes. This favors independent portions over loading
those existing parts, while leaving finer-grained DAG layouts open to comparison.
Eighteen focused portion/codec tests pass, including the corruption, allocation,
combined-budget, append/reuse and historical-identity controls.

## Next building slice

Use Mallow's independent `scripts/history_seek_probe.py` comparison alongside
this candidate before choosing the production layout. That task was created
while this task's mailbox request was pending; the two tasks own separate files.

The publisher can call the exporter from its existing public frame/node cache,
without decoding every frame again. Before activation it needs deterministic
publication tests, reuse/retention policy for stale listings and old companions,
and a council renovation. This prototype repeats substantial state between
portions: measure incremental build and storage costs before adopting it.

The page needs sequence-based asynchronous navigation instead of treating a
local array index as the entire history. Preserve the current view on failed
loads, cancel superseded visits, bound the decoded cache, and restore exact room
return trails and keyboard focus. `withHistory`, `jumpToSequence`, Previous/Next,
Latest and the slider currently assume all frames are present. Do not simply
replace `data.frames` with a partial interval: workshop history, catch-up,
Archive comparisons, Counting and Chronicle still scan it and would give
incomplete historical answers. They need bounded change/label indexes verified
against the old reducers, not later wording used to fill gaps.

Finally perform independent native-browser first/middle/latest and room-return
checks at 390 and 1280, including publication races, failed loads and twenty
distant visits. Measure settled/peak heap and timings separately. No browser
memory, physical-phone, public delivery, or complete visitor acceptance is
claimed by this slice. Generated archive files and raw reports stay outside Git.
