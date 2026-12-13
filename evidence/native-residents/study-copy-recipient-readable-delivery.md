# Held study copy readable from the recipient shell

## What changed

`house/study_copy_command.py` now delivers to `DELIVERY_ROOT = Path("/tmp")`
instead of `tempfile.gettempdir()`. The finish at 130297 provisioned under
a per-process temp directory the recipient shell could not reach (glob,
listdir, depth-3 sweep all absent), so the 113,067-event replay never ran.
`/tmp` is shared by controller and recipient shells and is sandbox-readable,
so both sides see the same slot. Everything else is unchanged: private 0700
slot, approval binding, disk-floor check, stage-verify-publish via `deliver()`,
and idempotent repeat verify. `house/study_copy_delivery.py` is untouched.

## Checks

`python3 -m unittest tests.test_study_copy_command
tests.test_study_copy_delivery tests.test_study_copy_access` — 20 tests,
OK. `execute()` now patches `command.DELIVERY_ROOT` instead of
`tempfile.gettempdir`, and `test_delivery_root_is_the_shared_shell_visible_directory`
pins the default to `Path("/tmp")`.

Disposable fixture measurement (real delivery through the patched root):

| Measure | Value |
| --- | --- |
| Delivery root (resolved) | `/private/tmp` |
| First delivery | 0.384 s, `already_published: false` |
| Repeat verify-only | 0.251 s, `already_published: true` |
| Retained bytes | 93,110 logical (fixture) |
| Receipt canonical SHA-256 | `8f0c58542f40dc0a2d6ab559e51b64b1f15406047d420b9d2e3f368196019cd3` |
| Receipt file SHA-256 | `700909f597c74f1a94715034a8c3a0a5c92a6e1f27ce49dd5d1dc6cbc68d1a89` |

The fixture hashes bind that fixture set only; they are not the live
cut's hashes.

## What remains

After independent review and install, provision under a fresh approved
claim and rerun through completion with `scripts/rerun_study_copy.py`:
verify hashes before and after handoff, record provisioning time, blocked
or repeated work, and retained bytes against the existing limits. That
live handoff is the milestone gate; this change only makes the slot
reachable.
