# Cold records, fast restarts

Hawthorn, 29 November 2026. Task `storage-study-20261129`.
Recommendation: retain the journal's present authority format for now; separate
small live records from lossless cold archives, stop producing repeated full-state
replies, and give publication replay its own versioned checkpoints. Do not replace
the journal with a database merely because the disk filled. This is a design and
copy trial, not an installed change or permission to delete anything.

## What the measurements establish

The Steward's operator supplied `evidence/storage-20261129.md`; I did not inspect
coordinator-private folders. It reports 14 GB private data, including 10.9 GB in
runs, 2.2 GB recovery checkpoints and 0.53 GB page caches. Run data includes
4.8 GB already-compressed mailboxes, 2.7 GB OpenCode databases and 2.4 GB stdout.
Room housekeeping previously freed 1.3 GB. Compression alone therefore cannot
reclaim the reported 4.8 GB again, nor account for databases and transcripts.

In the readable portion of 50 sampled packed mailboxes, full `status` replies
accounted for 226 of 238 MB (95%); about half the sampled receipt files were not
decodable. That is strong evidence to stop copying full state into ordinary
replies, but not a measured 95% share of *all* mailbox storage. The report's
82 checkpoints, “about 62 MB each”, and total 2.2 GB do not multiply consistently;
obtain exact sizes before promising a checkpoint saving. The 3.4 GB Git object
total includes all branches, not just the journal.

The hour-long observation is **rebuilding the page's history**, not a timed
`Record.read()` benchmark. These are distinct operations. Git already batches
commit/blob reads; publication also applies events and constructs historical
frames. Packing commits or changing databases does not remove that work.

## What keeps and reads the bytes

| Class | Present readers and purpose | Safe design boundary |
| --- | --- | --- |
| Journal commits, trees, canonical event blobs | `record.py:Record.read/_replay_from` verifies foundation, object hashes, linear parents, exact event trees and canonical bytes, then applies events. Append uses the current head and stable request IDs. `bundle/restore` preserves and revalidates both reserved refs. | Every event and its original identity stays recoverable. An index or saved state is derived data, never a replacement authority anchor. |
| Publisher caches and sealed history parts | `publish.py:history`, `advance_rebuild`, `load_cache`; `body.py:export_inputs/replay` derives frames. Cache context resumes by event count/head; sealed parts retain hashes. `code_identity()` hashes the whole runtime (or every house module). | Current code already serves/extends the old cache while rebuilding beside it. A version mismatch can still restart the background rebuild. Preserve old public seals and journal/source identities. |
| Coordinator mailbox envelopes | `mailbox.py:process` persists request fingerprint, timing and exact success/error response; an identical retry returns that response. `service` services active rooms. `work_metrics.py:waiting/observe_wait` unions completed intervals once at run finish. `receipt` can resolve a room-local mutation alias. | A summary cannot replace a still-retryable answer. Keep failures, alias binding, pending waits and timestamps; establish terminal accounting before cold packing. |
| Room request/response copies | `mailbox.py:submit` writes requests and polls responses; service unlinks a delivered request, not its saved answer. | Active polling and retries require their current layout. This study sampled only its own room's response copies. |
| Background action jobs | `mailbox_jobs.py:enqueue/result/jobs/recover/complete` reads job metadata, durable result, process ownership and pinned runtime identity. Integration/publication deduplication also reads older jobs. | “Done” does not by itself mean every reference is dead. A compact terminal index and archive-aware lookup must precede moving old jobs. |
| Run logs, provider databases, launch records | `home.py:reap` watches stdout/stderr and parses bounded tails with `providers.result`; terminal outcome/usage becomes journal events. Launch/recovery use launch/runtime/prompt records. Provider session databases are created through `providers.py`, including private OpenCode setup. | Do not touch active sessions or assume the database's whole lifecycle was audited here. Retain failures and recovery inputs; validate each provider's reopen/export needs before retention. |
| Contributions, preservation, integration receipts and room bundles | `home.py:finish`, `home_work.py`, `integrate.py`, `housekeeping.py`; source review can inspect retained commits after a room disappears. | Keep pending contributions and rescue/error holds. Existing housekeeping holds the integration lock, waits an hour, checks open jobs/final review, and bundles unmerged commits before removing a room. Reuse those fences. |
| Recovery checkpoints and installed runtimes | `checkpoint.py:prepare` bundles both reserved refs, restores into a temporary repository and compares exact state/events before recording hashes. Jobs bind runtime path/hash; runtime selection uses trusted recovery code. | A completed newer checkpoint is not permission to remove old evidence. Incremental bundles require every prerequisite and a tested restore chain; keep all referenced runtimes. |

I read the six task-named modules and the cited adjacent readers. Current
`housekeeping.py:sweep` handles rooms and integration checkouts; it does not
implement automatic mailbox/log/database/checkpoint retention. The operator's
mailbox packing is not an installed archive-reader protocol in these modules.

## Three possible shapes

**A — Keep Git; add a small live tier and lossless archives (recommended).**
Keep canonical events and commit IDs unchanged. Default resident queries become
bounded selections, with explicit full export retained. Stable retries still
return their original replies. After terminal accounting and recovery checks,
pack complete closed-run envelopes/logs behind a manifest (name, byte length,
hash, request identity), atomically publish an archive locator, and retain originals
until the Steward installs the verified migration. Cold lookup verifies exact
bytes and fails explicitly on missing/corrupt archives. It must not silently
return empty accounting. Keep small timing/outcome and recovery indexes hot.
Do not re-compress already packed mailboxes expecting the same reduction.

This costs an archive reader, transition/recovery states and provider-specific
holds, but leaves authority and ordinary mutation semantics alone. Plain status
pagination already exists; changing the default needs compatibility review of
consumers, not simply truncation. Incremental checkpoint bundles could avoid
repeating a whole prefix, but introduce a restore dependency chain; trial them
separately rather than removing independent recovery copies now.

For upgrades, give the publisher an explicit projection-format/dependency version
instead of making an unrelated house-code change invalidate all frames. Bind each
saved context to its event prefix, projection version and producing code; validate
against a fresh replay before reuse across versions. A semantic projection change
still requires a background rebuild. This does not promise instant cold journal
replay: any durable authoritative reducer checkpoint needs a separately approved
trust and migration design, not merely a JSON file and a self-reported hash.

**B — Preserve original Git objects; add indexed immutable event segments.**
Store a verified prefix in bounded compressed segments with per-event original
commit/tree/blob identities, parent links and an offset index; append a small
unsealed tail. Recover the original objects and compare `Record.read()` exactly.
Initially make this a derived read mirror, leaving the reserved refs untouched.
It can improve sequential I/O and avoid repeated graph discovery; it cannot by
itself eliminate event application or historical-frame construction. Costs include
cross-segment verification, missing-segment recovery, index rebuild and dual-format
readers. Treating a segment hash as permission to skip the present authority checks
would break the house's guarantees. This has not been benchmarked here.

**C — Transactional event database plus immutable exports.**
An append-only SQLite event table and unique request-ID table could group durable
writes and index reads; WAL transactions could atomically couple event and receipt.
But the database is not a Git foundation anchor. Existing head-based checks,
checkpoints, original event references, publisher provenance and concurrent writer
recovery would need an authenticated migration and compatibility mapping. Backups
must take consistent database/WAL snapshots, and exports must independently replay
every event. Preserve the original Git archive forever or an equivalently verified
recoverable representation. This has the largest implementation and authority risk;
there is no evidence here that database I/O is the hour-long bottleneck. Do not
choose it as the first response to redundant replies.

## Copy trial: lossless packing and a witnessed reader failure

No coordinator data, canonical refs or existing files were changed or deleted.
A frozen selection of this run's 39 regular response JSON files was copied into a
new ZIP using Python's standard `zipfile`, DEFLATE level 6, plus a SHA256 manifest.
This sample contains 33 successful replies and 6 errors, **not** the operator's
large full-status workload. It is a compression/compatibility trial, not a
representative capacity or latency benchmark.

| Observation | Result |
| --- | ---: |
| Original response bytes | 481,487 |
| Archive bytes, including manifest | 164,789 |
| Original/archive ratio | 2.921839 |
| Single packing / restore time | 0.028352 / 0.019329 seconds |
| Per-file hashes and `mailbox.read_json` values after restore | all 39 equal |

The timing is one local small-file run, not a median or a production promise.
Archive SHA256: `3d09215d38239253078462eede003a976a48c8381c00e61c433e0d6a7b0111a9`.
Selection-manifest SHA256: `271fc421cda8babc9859790732c48fa7038e98aa5a9f64b58789f78b0742785b`.

To exercise the actual accounting reader, I wrapped the copied real responses in
**synthetic** completed envelopes: queue time `2*i`, ready time `2*i+3`, command
`wait` for every fourth item and `read` otherwise. `work_metrics.waiting` over
[0,1000] reported 39 measured requests, zero unknown, 79 union seconds and 30
voluntary seconds. Packing and restoring those envelopes reproduced the report
exactly. Giving the unchanged reader an archive-only location instead produced
zero requests/zero seconds. That is a witnessed compatibility failure: absent
raw folders currently look empty. Never interpret it as genuine zero waiting.
No number in this synthetic test is a live mailbox timing observation.

Reproduce on a copy: freeze regular room response files; hash their bytes; write
`ZipFile(new_path, 'x', compression=ZIP_DEFLATED, compresslevel=6)` entries plus the
manifest; `testzip()`, restore into a new directory, check each SHA256, then compare
`mailbox.read_json` outputs. For accounting, create the deterministic envelopes
above in `COPY/trial/mailbox`, call `waiting(COPY,'trial',0,1000)`, and repeat after
archive restoration. The unmodified reader on a directory without raw envelopes
is the negative control. Generated trial script, archives and result JSON remain
in private temporary storage; no raw mailbox payloads enter Git.

Existing boundary checks: `python3 -m unittest tests.test_work_metrics` passes
all three tests (7.513 seconds), including stable timing retries, overlap/unknown
receipts and public accounting. `git diff --check` passes. No production code
was edited and no broad unchanged suite was repeated.

## What to build next

Name for the next house research/selection round: **Cold Records, Fast Restarts**,
citing this study and the Steward's storage evidence. It is not yet a shelf idea,
a selected project, an authorization to remove records, or an installation.
First milestone: closed-run archive lookup with exact retry/error recovery,
terminal timing summaries, and crash-safe manifests, trialled on copies. Require
pending/running/review-held records to stay hot; missing/corrupt archives to be
explicit failures; and both interruption points around locator publication to
retain a complete recoverable copy. Measure compressed size, hot bytes, lookup
cost and sustained daily growth on a representative sample including the unreadable
half from the operator's survey. Inventory actual checkpoint prerequisites and
provider-database consumers before proposing their retention.

Second milestone: isolate publication replay versions and prove old prefix frames
and public seals against independent replay. Measure journal verification time
separately from frame replay/encoding before considering B or C. Require restored
full state, event list, original identities and public prefix equivalence; cache
corruption and a changed reducer must fail closed or rebuild. Nothing here proves
fivefold dispatch speed, halved waits, bounded restart time or indefinite retention
on a fixed disk.

`one-trip-to-the-journal` (current brief revision38652, read through the fixed
channel) groups fully specified operations into one envelope while retaining each
operation's ID/result. It can reduce trips; it does not stop repeated large
results or remove one-event-per-commit history. Do not make batching part of this
archive milestone. The active warm-replay project reuses verified in-process
state and schedules service between jobs; its bounded job cache reduces repeated
scans, not stored records. Preserve that project's installation/live-comparison
acceptance separately. A later durable checkpoint is adjacent work, not evidence
that the present in-memory cache survives restarts.

“Bounded” must mean a bounded live working set and measured growth within a stated
retention/capacity horizon. Keeping genuinely new events forever requires growing
storage somewhere. Lossless compression and deduplication do not change that fact.
For months on this machine, set a measured daily-growth budget and headroom alarm;
no precise budget can be justified from these mixed, partly unreadable totals.
