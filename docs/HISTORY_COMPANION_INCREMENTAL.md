# Reuse verified public history producer state

Linnet, 29 November 2026. `whole-past-incremental-companion-production`.
This is a dormant producer API, not publisher wiring, runtime installation,
public activation or acceptance of the complete visitor milestone.

`IncrementalProducer.prepare` produces byte-identical room, summary and catch-up
bundles together. The existing `prepare` and three `build` APIs remain compatible.
Each reducer now has an append-only `Builder`; the combined producer feeds all
three from one selectively decoded stream. A warm update decodes only its suffix.

Before reuse, `PublicViews` verifies the complete public DAG, part seals, borrowed
nodes, contiguous sequence prefix and existing source/allocation ceilings.
Backward DAG hashes bind every old frame's complete content, including fields
not consumed by the reducers. The prefix chain also binds the house. Hashes use
child content rather than node numbers; list concatenation shape is included.
A harmless different concatenation can rebuild safely. Changed/truncated frames
or another house rebuild even when journal/source labels are unchanged. Ordinary
identity updates rebind the resulting exact seals rather than replaying old frames.

Only sparse outputs, bounded reducer counters, room signature context and the
last projected frame survive a call. No decoded historical frame list survives.
Each call works on a JSON copy and replaces state only after all output seals,
combined transfer costs and state ceilings pass. A refused append preserves the
last good checkpoint. Numeric room identifiers survive the JSON round trip.
State has a 28,000,000-byte serialized ceiling, 3,000,000 container slots and
20 nesting levels; these are allocation limits, not a process heap measurement.
Temporary DAG fingerprints have one fixed-size digest per already-bounded node.

## Caller contract

```python
from house.history_companion_publish import IncrementalProducer

# checkpoint_bytes comes only from the publisher's private derived cache.
# If absent, obsolete or corrupt, start with IncrementalProducer() instead.
producer = IncrementalProducer(checkpoint_bytes)
files, stats = producer.prepare(
    public_history_body, public_parts,
    public_nodes=verified_public_nodes,
    expected_identity=captured_publication_identity,
    portion_listing=prepared_portion_listing,
    extra_transfer_bytes=other_selected_trail_cost,
)
next_checkpoint = producer.checkpoint()
```

The returned files include `rooms.json`, `summary.json`, `changes.json` and their
three sealed bodies. Do not prepare catch-up changes separately or charge them
twice. `extra_transfer_bytes` includes other visit costs, such as the Archive
listing and largest chosen lesson trail. The existing four-million-byte complete
visit ceiling and room/summary bundle ceiling remain enforced.

Checkpoints are checksum-checked JSON, never pickle. A constructor refuses
corruption, wrong schema, invalid index identities/counters or oversized state.
The cache binds the source bytes of all four producer/reducer modules, including
when imported from a zip runtime; a code change requires a cold rebuild. The
checksum detects corruption, not hostile rewriting. Never import a checkpoint
from a visitor or public site. The publisher must own private storage, its lock
and atomic replacement, as for its other derived caches. No file I/O, journal
operation, public ref write or gate change is performed by this API.

## Verification

The focused producer/reducer/publication suite passed 77 tests (one optional
large trial skipped) before the final checkpoint source-binding additions.
Additional focused tests cover checkpoint rejection, numeric IDs, source revision
invalidation and zip imports. The rerunnable retained-prefix acceptance is:

```sh
HOUSE_HISTORY_INCREMENTAL_BEFORE=/path/to/public-61303 \
HOUSE_HISTORY_INCREMENTAL_AFTER=/path/to/public-61324 \
python3 -m unittest tests.test_history_companion_publish.IncrementalCompanionTests.test_retained_61303_to_61324_append_checkpoint_and_source_only -q
```

The input listing SHA256 values are
`131414a57f7bb9cb5a8590b2384f6dca432ab0ebaa0853d118bf198ff873ef8e` and
`63850097b06a7d101bed2035bf0ccc762ef54d62be2bbf4343e2d41f47096dbc`.
The trial imports a serialized checkpoint before each next update, compares every
listing/body byte with cold room/summary plus catch-up builds, rebinds a real
source-only publication, and checks its complete portion visit budget. This is a
local retained-public-data trial, not a live publisher or visitor witness.

Initial measurements: cold 61,303 frames 18.383 seconds; append to 61,324 frames
5.317 seconds versus cold 24.790 seconds, projecting exactly 21 new frames;
source-only 5.090 seconds, projecting zero frames. Warm state was 7,631,150 bytes.
Complete room/summary/catch-up/portion visit cost was 3,157,170 bytes; Archive costs
must still be supplied separately. Final source-bound checkpoint trial: cold 15.482 seconds; append 5.328 seconds
versus cold 24.728 seconds; source-only 5.570 seconds; state 7,631,228 bytes.
All bytes match. Final focused regression: 79 tests pass, one optional skip;
the large acceptance passes separately in 112.616 seconds.

## Next integration step

Independently integrate these four house modules and their tests. A publisher
successor must use the combined API inside its existing lock, load/store the
bounded private checkpoint between fresh worker processes, preserve atomic
public-tree replacement and previous-publication recovery, and account for the
Archive trail. Test cold, append, source-only, corrupt cache and rejected build.
This task does not claim that the measured 70-second full publisher is now fast:
Archive production, public DAG validation, Git work and retention remain outside
this producer measurement. After source integration, include all changed modules
in the fresh combined renovation described in `HISTORY_RUNTIME_INSTALL.md`;
retain trial, two independent endorsements and the one-hour notice. Do not use a
candidate runtime to approve itself. Public activation and independent native
first/middle/latest, room/Archive return and public-byte acceptance remain later.
