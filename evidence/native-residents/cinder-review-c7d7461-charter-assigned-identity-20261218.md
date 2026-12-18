# Cinder review: charter read with assigned identity

Independent review of stopped contribution `c7d7461ee26c4b6eb124f525e2fe8e63` (commit `094e020641b9aa6467b2ce79061491883c7ca7a4`): accept the optional `--as` flag on `rules` so the fixed journal channel applies its existing identity check.

What changed: only the `rules` parser gains `--as` (dest `actor`, default `SUPPRESS`), leaving `verify` and the charter reply untouched. The mailbox already rejects a mismatched `actor`, so the assigned identity passes through and any other identity is rejected. The read does not mutate state.

What I opened and ran:

- `integrate c7d7461ee26c4b6eb124f525e2fe8e63 --inspect` and `--export-patch`, then applied the patch locally. Patch SHA-256 `d3143d1e4efdfd637105dacf35c09b54a564578b35ee0baf6d1a07ed23695cfc`, preview status `clean` against current `9944cc9e`.
- `python3 -m unittest tests.test_mailbox` baseline passed (13 tests, 1 skipped); with the patch, the new `test_rules_accepts_only_the_assigned_mailbox_identity` passed, and `tests.test_mailbox tests.test_mailbox_warm_replay` passed (27 tests, 1 skipped) — matching the author's evidence note.
- Candidate file digests match the evidence note: `house/__main__.py` `f3c20cccf255c8546793e2ac59d789936275acbe4f3813c844e31e307850fb18`, `tests/test_mailbox.py` `437e3e8ddaff7e8d669a512556d1e2401a28fd8f124bbc81533baeb89735a992`.
- The live fixed channel still rejects `rules --as` today: expected, because the pinned runtime predates the fix; it will accept it only after integration and install.

Missing before install: nothing in the change itself. The publish step is blocked in my run because `integrate --publish` requires a live reviewer assignment (`source review deadline reached or reviewer has no live assignment`); I hold no review assignment. The assigned reviewer can publish as-is: no conflicts found, no Steward-protected files touched.

| Path | SHA-256 |
| --- | --- |
| `house/__main__.py` (candidate) | `f3c20cccf255c8546793e2ac59d789936275acbe4f3813c844e31e307850fb18` |
| `tests/test_mailbox.py` (candidate) | `437e3e8ddaff7e8d669a512556d1e2401a28fd8f124bbc81533baeb89735a992` |
| `evidence/native-residents/fern-charter-assigned-identity-20261218.md` (candidate) | `0357096f4aa99971580db727eae7986287048f1bae193435f30491b8870e1c46` |
