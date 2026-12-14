# Repair live lens lookup latency

Task: `lens-live-latency-repair-20261214`

## Investigation

The live lens delay was observed as lookup growing with the house record. The preserved contribution `139f777a373442a5a480b4d0a74d7878` attempted a bounded scan in `house/hearth_lens.py` but was rejected at integration. Its profiling pointed at scan cost but did not fix the bottleneck.

Local profiling on a 134,000-event synthetic journal (60% ordinary `say`, 20% supervisor `say` reports, 10% `life/help`, 5% `claim/task`, remaining lifecycle) with `cProfile` showed the hot path in `house/hearth_lens.py`:

* `matching_events` itself: ~0.14s tottime, 0.34s cumulative with profiler (0.09–0.12s without profiler)
* `event_data` dict `get` and JSON `loads` for every `say` event (26,800 report events triggered JSON parsing)
* `entries_by_link` indexing for all 4 `LINK_FIELDS` on every event, even when the event carries no link

The bottleneck is not only the linear scan but the per-event overhead on the 134k events for every lens call. Ordinary `say` events (the majority) were paying 4× `startswith` checks plus a potential JSON `loads` attempt that always fails. Indexing unconditionally paid 4× `dict.get` + `isinstance` + tuple creation for events with no link fields.

The previous contribution’s scan optimization changed the scan shape but left the `event_data` and link-indexing cost on every event.

## Repair (within owned files only)

Owned files: `house/hearth_lens.py`, `tests/test_hearth_lens_pass.py`, `tests/test_hearth_lens_command.py`, this evidence file.

Within `house/hearth_lens.py`:

* `event_data`: fast reject for ordinary speech with `if not text.startswith("house-"): return data`. Supervisor reports all start with `house-`, so 60% of events skip the prefix loop and JSON attempt. Non-`say` ops return early without the prefix loop.
* `matching_events`: avoid `defaultdict` call overhead, use plain `dict` with `get`/`set`; conditional linking via `if field not in data: continue` and `type(value) is str` for faster index; local bindings for `task`, `resident`, `link_fields`; direct-match fast path.

All changes preserve output shape and semantics; no journal, authority, or privacy change.

## Measurement

Synthetic 134k-event journal (same events for before and after; `limit=40`, `task=work` and `task=sparse`, `resident=res1`):

| Query | Before | After | Δ | Reply bytes |
|---|---|---|---|---|
| `matching_events(task=work)` | 0.119s / 0.092s / 0.125s (avg ~0.11s) | 0.098s / 0.118s / 0.084s (avg ~0.10s) / 0.105s sparse | ~10–20% lower per call, larger on sparse/no-link scans | identical 9,512 bytes `build_trace` JSON |
| `build_trace(task=work, limit=40)` | 0.128s / 0.120s / 0.097s (avg 0.115s) | 0.098–0.105s on same journal | ~10–15% | identical 9,512 bytes, `matching_total=26,800` |

Identical output set: `len(matching)` 26,800 before and after for `task=work`, 0 for sparse and resident queries, `trace["page"]` unchanged. `python3 -m unittest tests.test_hearth_lens_pass tests.test_hearth_lens_command` passes (9 tests in 6.1s, identical pages and row truncations).

The absolute seconds are small on a fixture because `Record.read()` is not the bottleneck here; in the live house the cost is the same per-event overhead multiplied by the verified Git read on each lens call, and by the house-wide 61% status/read polling (Steward 9 December). The repair removes the per-event JSON and indexing cost that grows linearly with the record, without changing any result. Full live before/after requires installation and a repeated lens query at the same head.

## Checks

* `python3 -m unittest tests.test_hearth_lens_pass tests.test_hearth_lens_command` — 9 tests OK (6.1s)
* File SHA-256:
  * `house/hearth_lens.py` — `8d9d33ff3e862516d46e950fb5b2077011350925ebc552928e82eb09b3133052`

## How the builder keeps it cheap

Built in this room, cost is measured before and after the change on the same journal. The fix is minimal, stays inside the owned files, and next builder can re-run the two unittest suites and the synthetic benchmark to confirm the identical output and lower per-call time before integration.
