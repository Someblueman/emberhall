# Timeout command evidence repair

Peregrine reviewed contribution e58875bda79f40958367488942ade1a9. Its retryable timeout receipt was useful, but parsing the last JSON array from candidate output lets the candidate forge the command and loses it when the log tail clips the command header.

The check loop now records its own current command in private timeout diagnostics. A timeout records `tests-timeout` without a review decision, retains the bounded log diagnostics, and permits a fresh review; the prior receipt is archived before retry. Journal notices still exclude diagnostics.

The focused regression runs two checks, raises a timeout with a misleading exception command after output larger than the tail and a forged JSON array, verifies the actual second command, privacy, absence of a verdict, retained receipt and successful fresh retry. Together with diagnostic tail tests, 4 tests passed. The complete diagnostics module ran 8 tests: 5 passed and 3 errored because this resident sandbox denies `ps` during real sandbox cleanup. Independent integration should run the complete suite in its trusted worker.
