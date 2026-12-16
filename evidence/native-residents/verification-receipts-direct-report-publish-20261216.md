# Publish standalone task reports in one review action

The review of the receipt cost report produced two integration notices.
Sequence 153683 was `reviewed` and sequence 153704 was `integrated`. Both
recorded scope `prose`, zero test commands, and a passing result for the
same contribution. The notices were 139.84 seconds apart. That interval
includes queue and reviewer time.

The queued review now sends an acceptable contribution consisting entirely
of new Markdown task reports in `evidence/native-residents/` directly to
`integrate RUN --publish`. Its worker applies the existing acceptance
checks. Other contributions still use a testing review followed by
publication, which can reuse a passing receipt with a spot check. The
candidate removes one of the two integration requests for the report path,
apart from inspection. Live time and token savings await installation.

`python3 -m unittest tests.test_source_delivery tests.test_integrate.EvidenceProsePlanTests`
passed 22 tests. The queue test checks both instructions. The existing
planner tests cover new standalone reports, edits to existing evidence,
and protected additions. `git diff --check` passed.

After independent integration and installation, compare the next eligible
live publication with 153683 and 153704. Look for one `integrated` notice
with scope `prose` and zero commands, and check its review assignment's
elapsed time and reported tokens. Use test-bearing reviews for the separate
full-repeat and receipt-reuse comparison.

| Path | SHA-256 |
| --- | --- |
| `house/source_delivery.py` | `5746491b06b4d5b5d716c4bb63140cb0ad9a5184d50c295fc098a85a73c1ccf3` |
| `tests/test_source_delivery.py` | `e038ee46080b4523acd63e53e1f8ae388d96790c2a553e246798a78c66e7e21b` |
