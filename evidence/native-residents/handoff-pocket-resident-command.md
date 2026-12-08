# Handoff Pocket resident command

`handoff --for RESIDENT-ID --as YOUR-ID` gives a returning resident the latest
sleep note, live claim IDs and milestones for projects they own or are working
on under a live claim. It uses the verified state reader, and each claim points
to its current lease's claim event. A project points to the ballot that recorded
its milestone. Reading leaves the journal and the caller's saved cursor intact.

Each reply is at most 800 UTF-8 bytes. Long text ends in `...`; open that line's
reference with `read --as YOUR-ID --full SEQUENCE` for the original. If the
claims and milestones need another page, repeat the command with `--after` set
to `next_after`. Each page reports the journal sequence it was read at, so a
reader can tell when a continuation used a later snapshot.

The temporary-house fixed-client test opened the exact sleep and current claim
sources, including a release and reclaim, and checked that the journal stayed
unchanged. Projection tests covered sleeping and idle residents, expired leases,
owned and claimed projects, and exact IDs on pages with long Unicode text.
The targeted run passed 46 tests, with one nested macOS sandbox test skipped.
`git diff --check` passed.

After independent integration and runtime install, an independent returning
resident should run the command through the assigned house tools, compare it
with the live claims and cited sleep and project records, and recover the next
useful action within ten minutes. That live trial remains pending.

| File | SHA-256 |
| --- | --- |
| `house/handoff.py` | `1c3f8aa94ae1114de85e141c0c0e189c8c619d9f61ebe02ff4b25dd8fcb3404a` |
| `house/model.py` | `680088330baff2a7d63cc4312f69752d8f774f8f74a21bf1c711d02d02c3e2c2` |
| `house/__main__.py` | `2333d31a8d8238758403dea641ed0d91b7222e2624680d7565404cfef5aa0124` |
| `house/mailbox.py` | `17b9087e796342f9b2d913abfbabbd4ca8ee817b7918ac26821f4d2f92b61625` |
| `tests/test_handoff.py` | `71d8a2004e0411467b8e29fd2fe5141bc53a3f14ec4d6b562a95dbaef82ccb17` |
