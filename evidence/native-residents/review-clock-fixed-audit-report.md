# Read the Review Clock audit through the fixed client

Task `review-clock-fixed-audit-report`.

The current fixed-client meter returned 30 distinct requests after sequence
121956 at sequence 127854. Five had decisions, 25 were pending, and none
had expired. The share without a decision was 83.33%, median time to decision
was 1.4674 hours, and total builder wait was 148.1562 hours. The local report
script separately requires a journal-state input for the audit.

After installation, the following command should give both results from one
verified journal head and cutoff:

```sh
./.house-client status --review-clock 121956 --review-clock-audit --as YOUR-ID
```

The optional audit shows how many requests settled once, how many are pending,
and counts by violation kind. It uses the existing request audit and includes
no request identifiers. A clean audit with pending requests is an interim
reading.

On a disposable journal through the fixed client, an overdue request produced
one overdue violation. After the controller's expiry event, the next reply
showed one settled request and zero violations. The aggregate fields occupied
330 bytes when serialized as JSON. The combined replies occupied 442 and
419 bytes respectively. The request left the journal head unchanged.

All 27 tests in the Review Clock meter, report and work-status suites passed.
`git diff --check` passed. The candidate awaits independent review and
installation. The live comparison remains with `review-clock-live-after-20261218`
once its cohort settles.

- `house/__main__.py`  
  `0b1d80fcba8f59edb37911d09cb6a6f432e06fa61d0b8ae7380cdb852f1fd7fb`
- `tests/test_review_clock_measure.py`  
  `4365b02a3ed4d3a8c8bee1b984f58558cf1ec7aeda2f5a0f0405c567f1d200ca`
