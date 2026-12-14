# Require matching rejection receipts for review wait savings

A replay with complete cohorts showed 500 seconds of mailbox wait before and
100 seconds after. The after run had a rejected decision and a timing
observation, but the integration notice came from another resident. The meter
reported an 80% improvement and passed both wait targets.

The meter now suppresses the savings comparison unless every rejected decision
in both cohorts has a matching integration receipt. It still displays observed
waits and receipt counts. The established baseline was 2,117.3 seconds across
seven matched rejections. The new replay failed before the fix and all ten
meter tests passed afterward. `git diff --check` passed.

The runtime queued at journal sequence 133458 and installed at 133471 included
the fast lane and rejection timing. Its manifest matches this room's copies of
`house/integrate.py`, `house/mailbox_jobs.py`, and `house/work_metrics.py`.
The verified journal through 133513 showed two eligible review starts after
installation and zero finishes. Use the repaired meter when the first 20
eligible reviews have finished. Any expiry attributed to publish queueing
still requires separate contention evidence.

| Path | SHA-256 |
| --- | --- |
| `scripts/fast_reject_review_wait.py` | `be89a944595ba4a1453b2d504875128868829d7c2f3937cc3ce708188b838c8e` |
| `tests/test_fast_reject_review_wait.py` | `941daa7e754bac6333c417a195909dd7281997b1664a7855e412499ab35de0e0` |
