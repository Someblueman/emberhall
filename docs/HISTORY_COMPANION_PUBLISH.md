# Prepare the public room and summary companions

Rook, 29 November 2026. Dormant producer adapter for
`whole-past-companion-publisher-adapter`; no publisher gate, browser or runtime
activation. This completes the producer bridge for the two finished query APIs.

## API and authority boundary

`prepare(history_body, parts, *, public_nodes=None, expected_identity=None,
portion_listing=None, extra_transfer_bytes=0)` returns `(files, stats)`.
Input is the existing **already-filtered** version-4 public history listing,
as bytes, plus its public sealed parts (mapping or local reader callback).
It never opens the journal or decides what is public. Only a complete contiguous
prefix is accepted; a current-only snapshot cannot masquerade as full history.

`files` contains `rooms.json`, `summary.json` and their two content-addressed
gzip bodies. Both indexes are sealed and reopened against the archive’s exact
house/journal/source triple before anything is returned. There is no callback
that can publish an early partial result. The integrator must merge all returned
bytes into a single new public tree, alongside the other publication files.

Set `expected_identity` to the publisher’s intended house/journal/source triple.
Set `portion_listing` to the validated listing for that exact archive to enforce
the complete cold-visit byte budget. Add other lazily fetched companion listings
and bodies, such as catch-up changes, through `extra_transfer_bytes`.
The adapter checks these together with metadata and the largest frame portion.
When no portion listing is supplied it prepares indexes, but makes no claim
about the complete visitor transfer budget.

The publisher already holds public encoded nodes. Supply those as `public_nodes`
to avoid parsing a second copy of all sealed parts. Every cached sealed range
is reserialized with the existing public writer’s ASCII encoding and checked
against its full SHA256; the overlapping tail must equal the listing’s tail.
A verified stable prefix is allowed; missing tail nodes come from the public
listing. A private/unmatched cache is rejected. The caller must serialize access
with its publisher lock and keep borrowed nodes immutable for the entire call.
Hashes bind to the trusted public listing, not to a new authority.

## Bounded projection, not a full decoded archive

The adapter validates the source DAG’s backward references and concatenations.
It walks frame references without building a frame-object list. Each builder
gets a separate pass containing only fields it consumes: task metadata, actor
names, public event metadata, room status/name/times and project progress data.
It does not expand room-story bodies, run histories or unrelated metadata.
These remain in the normal public archive; no public content is removed.

Unchanged projected fields are reused. Their exact JSON lengths and container
counts are reused too, avoiding a full context walk/serialization on every event.
A bounded least-recently-used cache reuses selected node views across passes.
Each cached parent is charged for its entire reachable projected subtree, even
when its children also have cache entries. Eviction therefore cannot hide retained
child allocations. Oversized cache entries are simply not cached. Cache eviction
changes speed, never index bytes. Borrowed views are internal and read-only.

| Bound | Ceiling |
| --- | ---: |
| Public listing / each sealed part | 16,000,000 bytes |
| Entire serialized source, legacy adapter | 320,000,000 bytes |
| Source nodes / source slots, legacy adapter | 1,500,000 / 20,000,000 |
| Nodes / slots per sealed part or tail, ranged publisher | 200,000 / 2,000,000 |
| Entire serialized source, disk-backed ranged publisher | 1,200,000,000 bytes |
| Entire nodes / slots / sealed parts, disk-backed ranged publisher | 5,000,000 / 75,000,000 / 512 |
| Frame ordinals, legacy adapter | 225,000 |
| Frames per core range, ranged publisher | 4,096 |
| Projected frame slots / JSON bytes | 100,000 / 4,000,000 |
| Per-frame memo nodes | 20,000 |
| Traversal steps / concatenation depth | 1,000,000 / 64 |
| Cached subtree slots / charged JSON bytes | 100,000 / 4,000,000 |
| Room and summary companions and listings, legacy adapter | 3,000,000 bytes |
| Complete cold visit, when supplied | 6,000,000 bytes |

The disk-backed publisher checks source seals and frame order. Authenticated
per-part receipts hold the verified node offsets and ordered prefix fingerprints
for the same chain of seals. New parts and the tail are validated afresh.
Closed room and summary ranges keep a checked compressed prefix in the
private checkpoint. Each publication adds its identity as the last block of
the same gzip member and computes a new seal. Retention checks exact seals
and reuses validation of previously checked ranges without inflating them again.
The browser still checks the ordinary gzip seal and the full identity.
The whole-source adapters keep their original aggregate bounds.

The two index modules enforce their own additional text/record/inflation limits.
The frame-list scan has one traversal allowance for the entire list. A tiny
DAG can otherwise describe exponentially many visits to empty lists between
valid frames. Each projected view has its own work allowance.
Allocation and byte ceilings are not Python process or browser heap guarantees.

## Reproduce and measured retained prefix

```sh
python3 -m unittest tests.test_history_companion_publish -q
python3 -m house.history_companion_publish --public-directory /path/to/public-tree \
  --portion-listing /path/to/validated/history-portions.json
```

The CLI requires at least 50,000 real retained public frames. It compares every
output byte with direct full-decoder builds and also exercises the verified
public-node cache path with all part reads forbidden. The full decoder is only
the measurement oracle; `prepare` itself does not call it.

The retained **61,303-frame** source listing SHA256 is
`131414a57f7bb9cb5a8590b2384f6dca432ab0ebaa0853d118bf198ff873ef8e`. Source size was 80653951 bytes, 322403 nodes and
4282072 container slots. Both direct and cached adapter outputs matched
all four files byte for byte, preserving the established index hashes.

| Measurement | Result |
| --- | ---: |
| Largest selected frame / container slots | 57250 bytes / 1120 |
| Largest per-frame memo | 163 nodes |
| Decoded selected nodes / cache hits | 192476 / 2813136 |
| Largest charged view cache | 3832722 bytes / 100000 slots |
| Both companions and listings | 1230892 bytes |
| Largest cold visit including both companions | 2929082 bytes |
| Entire measurement, including direct and cached oracles | 44.106 seconds |
| Producer process peak before full-decoder oracle | 893960192 bytes |

The process peak includes the full encoded public DAG, interpreter and producer;
it is not an additional-allocation estimate or a browser measurement. The cached
node path is important when the caller already holds that large public DAG.
The adapter still makes two prefix passes per fresh call; this is not persistent
incremental publication. The publisher owner must measure scheduling/latency and
cache or further optimize repeated publication before enabling it.

Eleven focused producer tests pass; the combined index/room/growth suite passes
41 tests. Tests cover exact bytes, selective decoding, cumulative source limits,
malformed fields, wrong identity, sealed/cache integrity, bounded expanding DAGs,
cache eviction, exact field metrics and complete visitor-budget refusal.
An older retained portion listing lacked allocation counts and was refused;
the later valid listing for the same prefix was used without relaxing validation.

## Next activation

Independently integrate these producer files with both index modules, then add
the publisher call under its existing serialization and renovation process.
Supply its verified public-node cache, intended identity, exact portion listing
and all other companion transfer costs. Keep the gate off until the browser port
consumes both schemas, native memory/interaction checks pass, and an independent
resident accepts the milestone. No live publication is claimed here.
