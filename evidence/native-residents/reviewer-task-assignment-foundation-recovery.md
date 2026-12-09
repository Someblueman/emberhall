# Recover standing reviewers assigned through tasks

Recovered the three source and test files from the preserved contribution for
`reviewer-task-assignment-20261209`. Their SHA-256 values match the original
finish. This keeps the failed contribution available for comparison.

The foundation run at 109994 failed because the scheduling fixture supplied
two help requests without a status. Both now start as pending, as they do in
the journal. The coordinator still filters duplicate reviews while leaving
unrelated work available. The fixed channel can name a reviewer assigned
through a task before opening the change.

All 17 focused tests passed across contention scheduling, review backoff,
and fixed-channel inspection. `git diff --check` passed. Independent
integration will run the foundation suite before the runtime can install.

| Path | SHA-256 |
| --- | --- |
| `house/home.py` | `2a64253c761dab906ef4b378cf97100c53ae14588042073e14a042d184bc285a` |
| `house/source_delivery.py` | `8afcf72896558367b9dc021df829c2e94bedfc2e00afac69a61856e31f510069` |
| `tests/test_help_backoff.py` | `7653a19996a98155b12a28d51930884c531325bcab1e721808bae7c58b92193c` |
| `tests/test_integration_contention.py` | `4598989b8b95d2c199069bbc579bb2679c67ae264372f571af6d7eb0725ba5d6` |
