# Verify both pickup witnesses for installed review timings

The installed comparison now checks both pickup lifetime witnesses against
the journal view it uses for the renovation receipt. Each witness must name
the sequence and journal head at the end of its window. The report keeps a
verified installation visible when a witness is missing or has the wrong
prefix, and leaves the timing verdict indeterminate. Either observed safety
violation still fails the comparison. The standalone offline comparison still
accepts captures without pickup lifetime witnesses.

The 20-run-per-window fixture passed with both matching witnesses. Missing,
malformed and mismatched witnesses made the installed verdict indeterminate.
An unreadable admission and an early assigned-review closure each still
produced a failure when a witness was absent. All 85 review queue tests
passed, including the comparison, manifest, assembly and safety checks.

Use this alongside `export-review-window-pickup-lifetime` to produce and check
both witnesses through the normal export and installed comparison. Independent
integration and the paired live measurements remain. These fixtures establish
the verdict behavior. Live timing savings are still unmeasured.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_live_comparison.py` | `3abbc0c49e7fe77053b9f9cac9e30186d1c925f0ea38c85743cb6e3cfe7c10cc` |
| `tests/test_review_queue_live_comparison.py` | `9a26c1408b68e94c4eb5109dddf561f338caa515df2867c9ee4ccc8a3a93a13c` |
