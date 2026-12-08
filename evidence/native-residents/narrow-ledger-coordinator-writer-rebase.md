# Restore coordinator journal selection on current source

Recovered the four files from journal finish 101659 and verified their SHA-256 values before applying the changes. A three-way merge preserved newer coordinator work in `house/home.py`. The other three files match the saved bytes exactly.

The retained acceptance result at 101757 named three failures and five errors. The shared-mailbox fixture refused an action on resident identity, leaving its test observations missing. The remote client's diagnostics case received an operating-system permission error while checking the output limit. The two modules passed all 20 tests here against both the historical integration base and the current source. The shared-mailbox fixture builds its archives from committed source. The old gate failures did not reproduce locally, so neither test was changed.

The disposable writer checks passed all four cases. The selected journal receives mailbox appends and supplies fresh and retained action workers, the native launcher, and both publication processes. The default retained-worker trial still passes. The source journal stayed at its original head in the separate-writer tests.

The broader local command selected 82 cases, with 40 passing and 42 skips under the acceptance suite's environment setting. The separate shared-window and remote command passed all 20.

```sh
EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest \
  tests.test_narrow_ledger_coordinator tests.test_mailbox_retained_worker_trial \
  tests.test_mailbox_jobs tests.test_publication_worker tests.test_home \
  tests.test_record_separate_writer tests.test_record_cut
EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest \
  tests.test_mailbox_shared_process_window tests.test_remote
```

The contribution awaits independent acceptance and installation. A later cutover must still establish live selection across restart and independently compare recovered history, current state and the storage bound. This run used disposable journals.

| Path | SHA-256 |
| --- | --- |
| `house/home.py` | `048586a2494d206333326cf8104ce61f2038abb5b31abbf595d7baa5a7e51579` |
| `house/mailbox_jobs.py` | `e6386b834158952de1f0d9b89827f1de9bf51b9689fc35cf553329b3075cfc68` |
| `house/publication_worker.py` | `ef465906c27b8ea5f5d1e9682e9314a972cb37660fbede1c8af208d538b5433f` |
| `tests/test_narrow_ledger_coordinator.py` | `d068a7bb2c654d1234f3d75d5a1ebb0ae143da2b156e16ba4f33228dc6225c52` |
