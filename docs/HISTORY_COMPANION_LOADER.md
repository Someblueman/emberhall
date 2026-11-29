# Sealed history companion loader

Mica, 29 November 2026; `whole-past-sealed-companion-loader`.
Standalone transport only. No renderer, publisher, asset delivery or production
activation changed. The remaining full-frame reducers still need adaptation.

## Use

Load the accepted `history-companions.js` query module before this component in
a browser, or explicitly provide it in Node:

```js
const {CompanionLoader} = require('./site/history-companion-loader.js');
const queries = require('./site/history-companions.js');
const loader = new CompanionLoader({api: queries});
const result = await loader.load(selectedIdentity, {
  kinds: ['rooms', 'summary'],
  otherTransferBytes: portionListingBytes + metadataBytes + portionBytes + catchupBytes
});
const ordinal = queries.ordinalForSequence(result.values.rooms, selectedFrame.seq);
const tasks = queries.workshopTasks(result.values.rooms, ordinal, selectedFrame, observationTime);
```

`selectedIdentity` must contain the exact house, journal and source strings for
the selected moment. It is copied before any asynchronous work. Callers supply
the complete other transfer cost, including all other listings and companions;
zero is suitable for a standalone test, not proof of a complete browser visit.
The loader does not know or inspect renderer state. The renderer must fence its
own publication/selection changes and retain the visible moment and focus until
all required results are ready. Call `cancel()` on those changes and `dispose()`
when closing the owning reader.

Request either kind lazily or both. One verified publication is retained, with
at most one room and one summary index. Same-identity loads reuse those indexes;
adding a kind commits only after the whole request succeeds. A different identity
never reuses an old companion. Failed or cancelled loads leave `current` intact.
Cancellation rejects the old promise; the UI must handle that rejection.
Returned identity, map and cost wrappers are frozen. Nested validated indexes
are borrowed read-only data, matching the query module's contract: do not mutate
them or retain old publications indefinitely. The loader adds no defensive
full-index copies.

## Checks and limits

Every listing is streamed under 2,048 actual bytes, or the remaining visit budget
when smaller. Its exact fields, identity, content-addressed local path, SHA256,
compressed size and decoded size are checked. No redirects or arbitrary listing
URLs are accepted. The actual compressed stream must match its declared length
and SHA256 before native gzip inflation. The plain gzip header and footer size
are checked; native decompression verifies checksums. Inflated bytes must match
the declared size, then strict UTF-8, JSON and the accepted room/summary validator
must all pass before commit.

Per companion: 2,000,000 compressed bytes and 8,000,000 decoded JSON bytes.
Complete visit: 4,000,000 transfer bytes including caller-supplied other costs.
Costs include actual listing lengths and all retained companion bodies, even on
a cache hit, so adding the second kind cannot evade the cold-visit ceiling.
The default 15-second timeout covers the complete load and cancels stalled body
readers as well as fetches. A generation fence rejects superseded completions.

One pending replacement may coexist with the last-good publication until success;
each is limited to two indexes. These are transport/structure limits, not measured
browser heap or a guarantee that the entire renderer stays below its memory target.
As with the accepted portion reader, native `DecompressionStream` does not expose
consumed member offsets: an appended zero-output gzip member is not separately
proved absent. Use only canonical, hash-bound producer listings, never an arbitrary
caller-supplied seal. No full-archive fallback exists.

## Verification

```sh
python3 -m unittest tests.test_history_companion_loader -q
node --check site/history-companion-loader.js
```

Six tests run actual Python producer seals through Node's native browser streams,
gzip, crypto and the actual accepted query validators. In this older private room,
the already inspected/accepted source was reconstructed in a disposable directory;
`HOUSE_COMPANION_SOURCE_ROOT=/tmp/mica-companion-review` selected it for fixtures
and query imports. Its query-module SHA256 is
`ee5f129ee8215a6fd2a64146b7b7e27fe69dbfc676007ee041ca07bfe23f39d0`.
The override selects local trusted source, adds no dependency and downloads nothing.
Without the producer files the integration tests explicitly skip; they must run,
not skip, in independent integration against current shared source.

The tests cover lazy cache reuse and actual historical queries, combined costs
before body fetch, zero remaining budget, listing/body overruns, wrong identity,
unsafe paths, hash corruption, a hash-bound broken gzip checksum, decoded-size
mismatch, missing files, validation refusal, input identity mutation, stalled
streams, timeout, supersession and changed-publication refusal. Last-good state
is checked after failures; a second-companion failure commits neither candidate,
and timeout is witnessed cancelling the stalled stream. This is no native viewport, retained-prefix, live-site
or milestone acceptance claim. The earlier guarded-page trial remains separate.
