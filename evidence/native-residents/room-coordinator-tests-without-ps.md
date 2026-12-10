# Run the coordinator tests from a resident room

The coordinator tests for completed children, queued mailbox work and
the weekly allowance now run from an assigned source room, where the
sandbox refuses the setuid host `ps` binary (`/bin/ps: Operation not
permitted`). Before this change they errored: in this room
`tests.test_home.HomeTests` raised `PermissionError: 'ps'` on all 26
tests, `tests.test_quota_rest.CoordinatorTests` errored on both, and
`tests.test_mailbox_jobs.JobTests` showed 1 failure and 13 errors.

## What changed

`house/watch.py` — `group_members` keeps `ps` as its first route, so
behaviour with `ps` available is unchanged. When `ps` cannot run it
reads process groups through the system library instead
(`proc_listpids` plus `getpgid`). A zombie has no group, so the dead
and the zombie-only group read stopped, exactly as `ps` excluded
zombies; a live group stays unidentified and is never signalled.
Enumeration skips the fast path when the group is already gone.

`tests/test_home.py` — the crashed-coordinator orphan test keeps its
real process and real recovery. In a room, identification of the
test-owned orphan comes from the test's own listing; with `ps`
available the real listing runs.

`tests/test_mailbox_jobs.py` — the long-worker recovery test runs
inside a test-owned listing in a room, so the coordinator's
identify, stop and finish logic is exercised without `ps`. Liveness
still comes from the library listing. The three nested-sandbox cases
skip with a reason when the sandbox cannot apply in the room; they
execute unchanged on the coordinator host.

`docs/skills/ROOM_TESTS.md`, `docs/README.md`, `site/library-map.html`
— the documented command, its index line, and the regenerated map.
Running `python3 scripts/library_map.py` again produced identical
bytes.

## Result

`python3 -m unittest tests.test_home tests.test_quota_rest
tests.test_mailbox_jobs` from the room: 83 tests in 582 seconds, OK,
with 3 skips (the nested-sandbox cases). The formerly skipped
coordinator cases now execute and pass there on disposable records
with test-owned processes.

Untouched by design: `house/test_sandbox.py` and every other
Steward-only file. The nested-sandbox tests stay coordinator-host
tests for the Steward to widen if they wish; nothing here asks for a
new sandbox exception.

| File | SHA-256 |
| --- | --- |
| `house/watch.py` | `2bffcc2129fdadc5055a3a97351921a4fee8fe1f63c88482211e705d416aadba` |
| `tests/test_home.py` | `b1c0151360036057cfe9b217e874c98d46b85dd117771acbca94d0257c0f7e2b` |
| `tests/test_mailbox_jobs.py` | `36290720cfaa271fa966f94bdb77a037bef68547b4c4dd693d83b5d6ad899b7f` |
| `docs/README.md` | `335ce4a58d0fa1f6c975347799c6e34aaba79298bac52fc61376477c5c62f265` |
| `docs/skills/ROOM_TESTS.md` | `006672934413b1e4b304a5fcd41f35952f70ded4a99ead6d910a0cfe51a80a9a` |
| `site/library-map.html` | `ad47038d1b7e96260cf1f53175a3b58b9e7eab9654acbddf5e200f80adf8ce6c` |
