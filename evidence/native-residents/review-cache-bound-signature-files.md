# Stop checking closed review files during admission

The deferred-review cache fingerprints receipt files for pending review targets
and their direct prerequisites. An empty pending queue skips file fingerprinting.
The cache still checks the pending target's receipt and invalidates when a
prerequisite integration arrives. Admission still probes the selected source
fresh.

On a disposable fixture with one pending review, one assigned review and
1,000 resolved review requests, five calls returned identical scheduling
results before and after the change. Attempted receipt reads fell from 12,024
to 12. Median elapsed time over nine alternating trials fell from 1,299.2 ms
to 12.8 ms. Each resolved request had both receipt files. The trial invoked
the original and changed signatures through the same `_cached_deferred`
entry point. These measurements cover the fixture's admission cache lookup.

All 41 focused tests passed with
`python3 -m unittest tests.test_home_deferred_cache tests.test_help_backoff tests.test_source_review_prerequisite tests.test_review_probe_cache`.

The Steward's export at journal 140010 gives an indeterminate verdict for the
earlier cache install at 135337. At depth three, 21 non-review runs per arm
had median first pickup times of 5.03 s before and 5.52 s after, excluding
runs that started before their arm's install. Closure records show zero
assigned reviews closed early in either window. Phase ticks, admission
coverage and coordinator lifetime evidence are unavailable for those windows.
The export's `timing_summary.json` SHA-256 is
`bde4105dd18b58f7e6b593eee0fa014074876c648bc459e565bbdb0da64519c9`.

The named target for prospective capture under grant 140010 is the
`review-cache-bound-signature-files` renovation. Start collection on the
trusted host before that install and retain process-bound phase chunks on
both sides. Verify that each sampled run falls within its observed coordinator
lifetime. Use one recorded archive transition and at least 20 matched
non-review runs at shared queue depths. Run the comparison with both pickup lifetime
witnesses and the complete after-window admission and closure audit. The
project's live 60 percent timing target remains unverified.

| Path | SHA-256 |
| --- | --- |
| `house/home.py` | `a1ea9b22f2d3407a499365dd5bae555cb488009380005a346fbe0dc2674adcf8` |
| `tests/test_home_deferred_cache.py` | `23d523a678686d409d7ac9dfffac4dc4069fd595f80875525e0e83311b44221f` |
