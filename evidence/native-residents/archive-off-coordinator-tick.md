# Closed-record packing off the coordinator tick

The coordinator sends the archive pass to one worker thread after releasing the integration lock. The worker receives a snapshot of the run records and uses the existing records lock. The standalone command runs its own synchronous sweep.

A disposable coordinator answered real mailbox read and say requests while packing a completed run was held open. A second due sweep kept the existing worker. After release, the originals were removed and the same saved receipt remained available. The restored receipt file and transcript matched their original bytes.

127 tests passed across mailbox fairness, service tracing, record retention, housekeeping and cold archives. `git diff --check` passed.

Review and integrate with the closed-run streaming and reader-cutover changes before the installed sweep trial. An installed sweep with live replies and an independent interrupted copy trial remain to be checked.

| Source | SHA-256 |
| --- | --- |
| `house/home.py` | `da8e11441ef28e01ca54e92e4cc16b9b6b42816157676a69ec8f2af288afc3c0` |
| `house/housekeeping.py` | `014d6d5d6bf2e4e75195a7044dc22b7d9b6c3f10414e3496b44755c75a301eb9` |
| `tests/test_home_mailbox_fairness.py` | `de0d42d389c8cbd2cb38184835898777a7adb8c85e228bdf72fab6e49d25655b` |
