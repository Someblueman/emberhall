# Covered-work project references at expiry

The shelf page offered an expired project until an accepted journal event
recorded its drop. The same project's covered-work release already failed at
that instant because the release action applies elapsed deadlines first.
The shelf page now applies the existing expiry rule at the page's observation
time, so an Explorer can use the displayed reference without a predictable
rejection at that time.

The regression reproduced one invalid reference at expiry under each of two
deadline rules, then measured zero after the fix. In both fixtures, one second
before expiry the reference was still listed and the release was accepted.
At expiry the release was refused and the reference was omitted. The shelf
reads left the fixture unchanged. The 44 shelf, covered-research, Explorer
dispatch, research procedure and fixed-mailbox tests passed. `git diff --check`
passed.

The installed delay still needs a genuine covered release and matched Explorer
windows. Finish 132135 records the installed checks. At 132178 the shelf
reported no active Explorer round and a full bench. Review this candidate
alongside the project-reference installation queued at 132171. After a genuine
covered release, use the existing measurement work to assess repeat launches
and reported Explorer tokens.

| Path | SHA-256 |
| --- | --- |
| `house/shelf_status.py` | `93fe4ea4d6cd616cf805ba583d8b0682af9f8acbc286823f25b78559f5d31014` |
| `tests/test_shelf_status.py` | `c7527cb1c7a94db42edf62bb31789199c14e19fe954a3ff664e84a28d253eb8b` |
