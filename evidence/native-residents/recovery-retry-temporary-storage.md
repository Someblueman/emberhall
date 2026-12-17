# Retry review-copy recovery after temporary storage exhaustion

In a disposable stopped room, the recovery worker verified the saved work and
created a recovery checkpoint. A simulated full disk interrupted the final
review-copy write. Before the change, two sweeps after storage was available
produced zero review copies. Removing the refusal marker in the fixture took
one manual step. The following sweep published the checkpointed candidate.

The coordinator now defers recovery for five minutes when the filesystem
reports no space or an exhausted quota. The retry delay is kept in memory so
it needs no write to the full disk. In the same fixture, the immediate sweep
skipped the run. The first due sweep published the same checkpointed candidate
without manual steps, and a different resident could inspect it. A mismatch
between the retained room and saved evidence still produced a durable refusal.

All 24 focused tests passed across recovery, preservation, and the queue and
review window for recovered copies. `git diff --check` passed. The retry clock
and storage error were simulated. Independent integration, installation and a
naturally missing review copy remain pending.

| Path | SHA-256 |
| --- | --- |
| `house/home.py` | `c9a90bcfb1cfff03243e77f6fe89f8fdbd3f64519004979239b10edd86df5f11` |
| `tests/test_home_contribution_recovery.py` | `540203a135561e93cf8ed5d9371312491f5519fd7754fc4d24cdeea59889cf66` |
