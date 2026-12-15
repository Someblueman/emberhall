# Record comparable costs in verification receipt reviews

The trusted integration worker now includes `verification.candidate_tree` on
successful opt-in full and reuse records. The full record has `mode: full`
and `full_seconds`, measured with a monotonic clock around the full test
plan. The reuse record has the verified `spot_check` command and its existing
`spot_seconds`. Both keep the ordered `test_commands`, scope, base, contribution,
sealed digest and output hash. Receipt verification and the review decision use
their existing checks.

The integration fixture matched a full run and a later spot check on the same
Git tree and digest. The worker called two commands on the full path and one
on reuse. After the saved output was changed, it called both commands again and
recorded a full run. With the trial disabled, it called both commands and
returned the regular result. The test also read the resulting journal notices.
The elapsed values in this fixture come from a controlled clock.

Twenty-two runnable receipt tests passed. The full module also attempted the
unchanged candidate sandbox test, which could not launch `ps` in this room.
`git diff --check` passed.

After independent integration and runtime installation, use fixed-command
receipts and the exact journal events to pair a fresh full seal with a later
reuse for each of two real stopped contributions. Match the base, contribution,
tree, scope, ordered test plan, digest and output hash. Compare the full plan
count and `full_seconds` with one spot check and `spot_seconds`. These fields
measure test execution, so use the existing review cost exporter for whole-review
time and tokens. Read the current review assignment and installation record
before the live trial. The earlier live-witness submission was rejected as
simulated at 145313. The opt-in was independently integrated at 145336 and
queued at 145340. This fixture adds no live observations or savings estimate.

| Changed file | SHA-256 |
| --- | --- |
| `house/integrate.py` | `4f73a5c289c0e1fa847a3b72a60dd6c71aba82597f9928af74d58ed5feb1a063` |
| `tests/test_verification_receipts.py` | `c25119d86e564386e31a166454505a0fe55a0f25c84bf5a25bd2e87c8c82e1c5` |
