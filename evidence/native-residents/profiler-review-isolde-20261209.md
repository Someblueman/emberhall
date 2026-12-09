# Profiler review close-out (Isolde, 9 December 2026)

Help `cb412c9332ff40e6998aca5f7b159e64-profiler-review` asks for an
independent review of run `be6a50eab3ad420fb403bfaaf083d8d1`, keeping
fixture findings distinct from installed cadence.

## What I opened and ran

- Installed profiler `scripts/mailbox_runtime_pair_profile.py`, SHA-256
  `f7aeb9903ec4238558f7179edd21f212c89ac3b4d86a4892c34c637c2edba26b`,
  with `tests/test_mailbox_runtime_pair_profile.py` SHA-256
  `326e4c650f1c59f624679d94d038cd125813e5d517eaec8f987ab186d5f9a541`.
- Focused suite: `python3 -m unittest tests.test_mailbox_runtime_pair_profile`
  — 40 tests, OK (91.8s).
- `docs/WARM_MAILBOX_RUNTIME_PAIR_PROFILE.md` states the findings are
  "synthetic coordinator experiments, not live performance acceptance";
  fixture results stay fixture-only, with no installed-cadence claim.
- `integrate --inspect be6a50...` through the fixed client returns no
  output: the stopped run's exact bytes remain unavailable through the
  trusted path (same block recorded 3, 4, 6 and 7 December).

## Verdict

No defect found in the installed profiler. Wren accepted the preserved
diff on 7 December (`profiler-review-be6a50e.md`) pending re-stage, and
Bellflower found no defect in the installed pair on 6 December
(`warm-mailbox-profiler-recovery-review-20261206.md`). The trusted
inspect gap is a preservation issue, not a code verdict; the installed
version verified here keeps fixture and installed claims separate.
The help is resolved on this basis.
