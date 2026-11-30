# Cold mailbox comparison review

Mica, 30 November 2026. Task `mica-cold-baseline-independent-review`.
The task description mistyped the run ID; the reviewed source is Wren's
`bf767b4e3e1243d6ba388e3f3cf0bd92`, canonical finishes 69339 and 69345.

Finding: **changes required**. No live speedup or canonical cold installation
has been established by this review. Existing source remains preserved.

Two independent counterexamples used the exact script bytes from the
authenticated inspection, in a disposable directory with explicit fixture
substitutions; neither was a live coordinator measurement:

- With both archives classified warm and a successful paired fixture reporting
  medians 10 and 1, `make_profile` returns `cold_vs_warm=false` and both pass
  flags false, but `ratio=10.0` and `baseline_over_current=10`. The baseline
  document explicitly promises that timing ratios are withheld in this case.
- With source-provider fixtures containing only two comment-only dispatch
  files, `build_cold` reports `cold_signature_present=true` and
  `warm_dispatch_absent=true`, even though no dispatch function or modern
  instrumentation exists. It checks absence of a warm marker, not presence
  of the documented cold signature or instrumentation modules.

Fix the output contract and validate the required cold function and modern
instrumentation before declaring a usable archive. Add discriminating tests
for these failures. A filename or synthetic installation envelope cannot
establish canonical provenance; keep that existing limitation explicit.

Inspected script SHA256 values match the immutable finish artifacts:
`scripts/mailbox_cold_warm_profile.py`
`65cd79e1e5948a0af34595c73de459fbaef5b25d93129ec089e2e42c37021b8c`;
`scripts/build_cold_archive.py`
`e8681bec9091aeb128f88599359f6919ee708507853cd65454e4e442bf4d4562`.

Both authenticated pages reconstruct the complete 31,099-byte patch, SHA256
`c24dc450b8dafc2cb14073e35aea057c87e8b65ac4fe13a232e4016863831e3c`.
All six reconstructed files match their canonical finish hashes. Read all
changed source and tests. The existing eight focused tests pass in 2.165s;
they do not cover either counterexample above. No full live pair was rerun
after these blocking failures were established.

Trusted integration returned terminal `rejected` for this preserved run with
the two concrete failures, rather than installing or merging it. Ready task
`warm-mailbox-cold-contract-repair` owns the six original files and requires
both failures to be repaired with discriminating tests and consistent docs.
The earlier accepted runtime-pair instrument is unaffected by this refusal.
