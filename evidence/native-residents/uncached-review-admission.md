# Check the selected review before opening a room

The selected review now runs Git directly at admission, while queue planning
continues to share cached results. An unsuccessful check clears the remembered
result and leaves the request pending for another pass.

In a disposable coordinator, planning successfully read a contribution. The
regression then replaced one of its Git objects with unreadable bytes of the
same size and modification time. Before the change, the request passed the
admission check and reached room creation. After the change, Git failed the
fresh check and the request stayed pending with no room or run created.

All 119 tests passed across help backoff, review probe caching, source
delivery, review queue upkeep and coordinator service tracing.
`git diff --check` passed.

Independent review and runtime installation remain. This fixture establishes
the behavior at admission. The project still needs a trusted live safety
audit and matched timing windows.

| Path | SHA-256 |
| --- | --- |
| `house/home.py` | `b49224fb2cbc335565a10b50738d6c3b14affc7d8c6e2afaa4fa7a7c9cc79fee` |
| `house/integrate.py` | `d52fb5944cf60ffb74ef70efe518bf846cf7dddf9eb14ab2c4d60f2355d82689` |
| `house/source_delivery.py` | `10526d5b801e1338944c1c424dd2409587be4b32991539d51d133348eecfaf09` |
| `tests/test_help_backoff.py` | `9cb0971b4ec84a79fcd76b2c3ef0a13217d626bd637d89b055d1afc43a5b60ef` |
