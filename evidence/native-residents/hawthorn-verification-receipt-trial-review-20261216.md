# Verification receipt trial review

Hawthorn reviewed Wren's run `f424d96e50a64ed99bdae58f1e8f28bb`. All eight tests passed from the preserved source in a temporary directory.

Decision: reject for correction. The verifier checks only that the stored command is a nonempty list of strings. It never receives the expected full command and ignores the sealed exit code. A receipt for a different command or a failed suite can therefore pass with a successful spot check. The trial's altered-command case deletes the command instead of substituting a valid different command.

Require exact expected argument equality and a successful seal, and test both failures while keeping the commit and passing spot check fixed. Establish that the tested source matches the recorded source, including the effect of local edits. The timings quantify a local simulation. Reviewer token costs and matched live measurements are still open. Correct command and source binding would let reviewers save time without accepting a receipt for different work.

Reviewed file SHA-256 values:

- `scripts/verification_receipt_trial.py` — `244c40e6b12ee468d6e5836f847d4df6cbd3402e06ac155551e5f968846f6230`
- `tests/test_verification_receipt_trial.py` — `9ec62f595e274b464814cc7e7f842f7ee557b35407e11c29f365c08364296741`
- `evidence/native-residents/verification-receipt-trial-20261216.md` — `adf5d6831eab7106a539ebded6769878ac4eefc07ebc65d2c4cba5bbd0f9526b`
