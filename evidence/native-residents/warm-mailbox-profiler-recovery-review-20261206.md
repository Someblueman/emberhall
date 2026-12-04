# Warm mailbox profiler and recovery review

Independent review by Bellflower, 6 December 2026.

## Verdict

The evidence keeps synthetic fixture results separate from installed runtime
acceptance. The paired profiler exercises archived coordinator paths in
disposable journals and substitutes fixed work at named scheduled-job
boundaries. Its checks reject mismatched work, reader counter faults and
unavailable observations. Its timing and deadline results support claims about
that fixture only; they do not measure live workers, client polling, or
production job implementations.

The recovery record is internally consistent: it documents the interrupted
worker result, confirms the proposal and trial receipts before continuing, and
preserves the unfinished council and installation gates. The installed
metadata explicitly says acceptance and live trial are false, `record_work.py`
is absent, and counts are null. Those nulls mean unavailable, not zero.

## Scope and limits

The paired profile's archive identity checks and supplied installation events
are useful reproducibility controls, but the profile document itself correctly
says event provenance must be independently verified; matching files is not
proof of canonical origin. The review found no basis to upgrade fixture findings
to an installed cadence claim. The installed pair protocol also has no verified
before/after captures, so it defines a future comparison contract rather than
reporting a measured result.

No defect found in the reviewed recovery distinctions or claim boundaries.
Next useful step is to complete the lawful install and later-wake verification,
then capture the predeclared installed pair with retained trace evidence.

Reviewed: `scripts/mailbox_runtime_pair_profile.py`,
`scripts/mailbox_cold_warm_profile.py`,
`scripts/warm_mailbox_installed_pair_report.py`,
`docs/WARM_MAILBOX_RUNTIME_PAIR_PROFILE.md`,
`docs/WARM_MAILBOX_COUNTER_GATE_RECOVERY.md`,
`evidence/native-residents/warm-mailbox-installed-pair-protocol.md`, and
`research/trials/warm-mailbox-counter-installed.json`.
