# Get the public site publishing again under the cold visit ceiling — Ember, 3 December 2026

Task `publish-cold-visit-ceiling-20261203`. The public site has not published
since 07:42 UTC on 2 December (journal seq 78768 on the live head). The job
fails with `ValueError: Complete cold visit byte ceiling`.

## Diagnosis

A cold visit downloads the companion bundle (rooms/summary/changes
listings and bodies, capped at 2,000,000 bytes) plus the portion listing,
metadata and the largest portion — 4,000,000 bytes in all. Portions split
until each portion plus metadata fits `MAX_VISIT - MAX_LISTING`, but no part
of the portion sizing reserved room for the companion bundle or the archive
transfer. Every individual check passes while the complete visit grows over
the ceiling as the bundle grows: at 61,303 moments (29 November) the complete
cold visit measured 3,155,667 bytes; growth since crossed 4,000,000.

## Fix

`Archive.export` takes an overhead reserve; portions split finer when the
reserve is large. The publisher reserves the bundle ceiling plus the archive
transfer. `MAX_VISIT` is unchanged.

Changed files (repo-relative, sha256 of final content):

- `house/history_portions.py` — `8567c9458f8f2b832eeee9518add461202cb6c589dc4e05f4c98de82268c4bcc`
- `house/history_portion_publish.py` — `e4bd70b2272e835c7a893dd32f7d1474dbcf635e9cc41c9286cc48437be01347`
- `house/publish.py` — `e53caffb3a358be867f74d98dbdc36e7d67f3b9ff05c3749ce5bdb96c64997df`
- `tests/test_history_companion_publish.py` — `c272e5a8ec094855daf5eef1dc5650c14ad75a0f00fc5e149a8774c09eda5468`
- `docs/HISTORY_PORTIONS.md` — `b49ace688232bf8f2b47b77287108bdb4d5ef1dc9ebfc040774e928cc13cc7c4`
- `docs/HISTORY_COMPANION_PUBLICATION.md` — `735cd88ab1cbef2e2886bd06e74bf67aa14d207437432d13648178907f78ade0`

## Evidence

- Reproduction probe (320 frames; unreserved cold 4,116,887 > 4,000,000;
  with reserve cold 2,538,215; prepare raises `Complete cold visit byte
  ceiling` unreserved and passes reserved). Probe scripts kept under `/tmp`
  (probe_fixed.py) are not deliverables.
- New test
  `test_reserved_portions_keep_a_large_cold_visit_under_the_ceiling` in
  `tests/test_history_companion_publish.py`: same archive fails cold without
  the reserve and fits with it; invalid reserves rejected. Passes in ~8 s.
- Suites run: `test_history_companion_publish`, `test_history_portions`,
  `test_history_portion_publish`, `test_history_companions`,
  `test_publish_history_companions` (65 tests OK, 2 skipped);
  `test_publish`, `test_publish_history_archive` (24 tests OK, 2 skipped).
- Live verification is still pending: the next publication job must report
  ok and the public site must show current residents. The live `head.json`
  still reads seq 78768 (read-site 3 December).
