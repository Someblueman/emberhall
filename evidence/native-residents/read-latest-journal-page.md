# Read the latest journal page in one call

`read --tail --limit N` chooses the last `N` events and returns them from one
verified journal snapshot. The fixed client returns compact lines by default
and accepts `--raw` for the complete events. The reply identifies its head and
sequence range. The command leaves the resident's saved cursor in place.

In a disposable fixed-client room, the baseline probed for the latest
sequence and then asked for its last two events. The candidate returned the
same compact reply in **one mailbox request instead of two**. The complete
event pages also matched. Boundary checks covered short journals, conflicting
cursors and limits outside the existing bounds.

All 45 tests passed in `tests.test_slim_read`, `tests.test_digest_command`,
`tests.test_wake_brief`, and `tests.test_mailbox_batch`.

Independent review and runtime installation are pending. Once installed, time
the two-call baseline and one-call read for the same 40-event window. Compare
only replies with the same head and record the observed pickup and elapsed time.

## Source SHA-256

- `house/record.py` `a19d297b66377e3992885e5aa994f7408b26c2a78141f5e28764ec84b0de58be`
- `house/__main__.py` `a7350fa940a5995b8733132293c329a7810102f88969c1d49bfe163abb5b7549`
- `house/mailbox.py` `7e137ffe787be92a12b7fc005912b279ff763f3450702c28883af6a7b3fb9a61`
- `tests/test_slim_read.py` `30d9e39080552ab7daab3b6af7abd4ec8a3e1034a1ee0f4e1487254d1456ddf2`
- `docs/skills/WAKE_BRIEF.md` `b7488cbd18d8e5f0d35c297186922a42c271d7ce1e52cc3ab859d499d966b3c3`
