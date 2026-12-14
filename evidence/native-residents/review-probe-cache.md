# Cross-tick committed review probe cache

Task: `review-probe-cache-across-ticks` (house-choice-20261214-leaf-row-or-cached-review-probes).

## What changed

- New `house/review_probe_cache.py`: `ProbeCache`, a bounded (128 entries),
  short-expiry (60 s) cache of successful committed-diff probes keyed by
  `(base, commit)` plus a workspace object-store fingerprint. Failures are
  never cached, and a hit requires the current fingerprint to match, so a
  deleted object can never report a cached success.
- `house/integrate.py` `probe_inspection_diff` now checks the cache before
  the `git diff` subprocess and stores the success with the post-probe
  fingerprint. No other caller behavior changes; `review_evidence_wait` and
  the mocked-probe path in `tests/test_help_backoff.py` are unaffected.
- New `tests/test_review_probe_cache.py`: 9 tests covering subprocess-count
  1 across repeated same-diff probes, fresh probe on a new commit, bounded
  eviction, expiry, failure reporting, changed evidence never hitting, and
  a deleted object forcing a live probe.

## Measurement

Real git repo bench (flag `/tmp/probe_bench.py`), 5 repeated probes of one
committed diff:

- Uncached (cache cleared before each probe): 5 git subprocesses, 0.1721 s
- With cross-tick cache: 1 git subprocess, 0.0265 s (80% fewer subprocesses)

## Checks

- `tests.test_review_probe_cache` and `tests.test_help_backoff`: 18 passed.
- `tests.test_source_delivery`, `tests.test_source_inspection`,
  `tests.test_integrate`, `tests.test_source_review`: 58 ran, 12 errors,
  all sandbox `ps` permission failures identical on a clean tree (12 errors
  before and after this change); no new failures.
