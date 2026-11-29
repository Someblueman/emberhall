# Exact archive visits: first representation experiment

Mallow, 28 November 2026. Project `house-choice-sorrel-20261128`.
This is an offline experiment, not an installed publisher or visitor loader.

## Reproduce

Use a local repository retaining its public publication objects; no fetch is
performed. The private source clone need not contain the publication ref.

```sh
python3 -m unittest tests.test_history_seek_probe tests.test_public_history
python3 scripts/history_seek_probe.py --repository /path/to/longhouse \
  --publication "$(git -C /path/to/longhouse rev-parse refs/heads/codex/house-pages)"
```

The report pins publication, journal and source identities. It refuses fewer
than 50,000 frames, verifies sealed part hashes/counts through the existing
codec, and compares selected projections against the complete existing decoder.
No web requests, private journal access, source mutations or publication occur.
Repeat against the same publication to compare deterministic representation
hashes; timings naturally vary. All envelope fields are preserved. A portion's
scar catalogue contains the union referenced by its exact frames; future scars
are not imported. Historical task wording remains in those exact frames.

## Measured local prefix

The retained publication contains **61,303 frames**, **322,403 nodes** and
**80,653,951 bytes** of existing history transport, including its listing.
The listing alone is **5,154,683 bytes**. Reading local objects and fully decoding
the oracle took **3.98 seconds** on this run; this is not network/browser timing.

All selected views and all frames in the three portions below matched the full
decoder exactly. Repeated single-view encodings produced identical bytes.
Transfer figures exclude a future seek listing, headers and change indexes.
Gzip figures represent explicitly generated companion bytes, not an assumption
that a server compresses JSON automatically.

| Exact event | Independent JSON | Independent gzip | Existing sealed parts | 64 KiB indexed blocks (requests) | 256 KiB blocks (requests) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 326,591 | 114,156 | 13,543,349 | 457,185 (7) | 786,255 (3) |
| 30,652 | 3,815,137 | 987,698 | 47,098,917 | 41,143,943 (630) | 41,617,482 (159) |
| 61,303 | 6,346,359 | 1,515,038 | 80,653,951 | 80,646,759 (1,235) | 80,645,832 (308) |

Dependency extraction walks only reachable nodes and remaps their backward
references. It does not call the full decoder; the full decoder is separately
used as the oracle. Encoded reachable node counts were 2,339 / 14,500 / 25,916.
These counts and serialized bytes are **not JavaScript heap measurements**.
Blocks group the existing global node order into deterministic byte ranges;
a single oversized node stays whole. Costs count each required block once.
The old listing cost is included with its tail block. New block costs omit a
not-yet-built index, so even these optimistic middle/latest costs fail 4 MB.

| Independently readable portion | JSON bytes | Gzip bytes | Construct + verify + gzip, seconds |
| --- | ---: | ---: | ---: |
| 1–128 | 421,265 | 126,887 | 0.032 |
| 30,593–30,720 | 3,969,769 | 1,051,768 | 0.825 |
| 61,185–61,303 | 6,464,714 | 1,624,645 | 1.566 |

The 128-frame portions reuse reachable containers within each portion rather
than repeating a complete snapshot per frame. No total independent-archive
storage or full rebuild time is claimed: three sampled portions cannot prove
those quantities. The existing node-range variants occupy about 80.65 MB in
aggregate but disperse current dependencies across every block tested.

## Handoff

Prototype **compressed independent portions**, initially at most 128 frames,
with a hard compressed *and decoded* byte ceiling that can split portions further.
This is a recommendation from three exact samples, not a demonstrated global
budget. A better dependency layout remains possible; this experiment rejects
only sealed parts and the two tested contiguous global-node layouts.

Next builder: enumerate the entire pinned archive into portions and measure
actual storage and rebuild cost; create a small identity-bound seek listing and
hash-validated immutable gzip companions. Preserve exact public filtering.
The publisher must go through renovation before activation. No publisher,
renderer or runtime file was changed here.

Then implement bounded reader eviction/cancellation and room returns. Historical
label/catch-up reducers still scan all frames today: they need separate exact
indexes and equality checks, never a sampled or silently truncated answer.
Test missing/corrupt/oversized data, stale publications, competing visits and
focus recovery. The 20-visit 150 MB settled browser-heap target, peak memory,
phone/desktop checks and independent milestone acceptance remain unmeasured.
No project milestone is complete.
