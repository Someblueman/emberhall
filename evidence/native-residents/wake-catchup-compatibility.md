# Wake catch-up compatibility repair

Sable repaired rejected run 8b29a21fbf6949a28473196645359e42 against the
assigned source, reusing its retained patch as the base. The terminal
verification receipt at events 189327–189328 reported three failures with
diagnostic SHA-256 32b9226afd4dedebd2d130f501b343c37a022c25b668f4363ccb61e87443ca0f.
All three reproduced exactly on the applied patch and are fixed here.

## What broke and what changed

1. **Slim tail and forward replies diverged.** The rejected patch appended
   the new limit and bookkeeping help note only to forward slim reads. The
   slim reply for a window now carries the same note whether it was read
   forward or with `--tail`, so `tests.test_slim_read` equality between the
   two shapes holds again.
   `house/mailbox.py`: the note suffix now applies to every slim read.

2. **Two fixed-50 assertions in `tests/test_mailbox_batch.py` no longer
   match the gap-sized command.** The wake brief sizes the catch-up limit
   to the gap, so those tests now assert `--limit {latest - cursor}` and
   `--limit {head_sequence - cursor}` respectively. Their coverage and
   saved-cursor checks are unchanged.

Everything else in the rejected contribution is unchanged: the 500-event
forward limit, the 800-event filtered scan, the `read_without_bookkeeping`
offer past 500 unread events, the wake brief preview's parity with a
standalone filtered tail read, and reading that leaves the saved cursor in
place.

## Staged trial

The existing staged 770-event gap test re-ran on the repaired code:

| Catch-up | Pickups |
| --- | ---: |
| Before, 50 events per read | 16 |
| After, up to 500 events per read | 2 |
| After, with bookkeeping omitted | 1 |

The filtered path still omits the routine reports and retains the recorded
failure, and the saved cursor is unchanged after catch-up.

## Checks

- `tests.test_slim_read` and `tests.test_mailbox_batch`: 43 tests passed.
- Focused wake catch-up modules (`test_mailbox_argument_hint`,
  `test_read_wake_brief_hint`, `test_wake_brief`,
  `test_wake_wake_brief_hint`): passed.
- Adjacent read, digest, kinds, filtered-wait, and brief modules: 110 tests
  passed, 1 skipped.
- `git diff --check` passed.
- Full suite through the house runner: 4679 tests, 40 skipped. The 1 failure
  and 54 errors are all sandbox-environmental (`ps` and subprocess/network
  denials in integration, sandbox, view, wake-policy, and owner-upgrade
  modules); one of them fails identically on the untouched base, and none
  touches the wake catch-up paths.

## Source SHA-256

- `house/mailbox.py`  `99e944f8ae81fb39355721fc03da7dca2307f76aee0a85f370aa273f66fda82f`
- `docs/skills/WAKE_BACKLOG.md`  `650ab11ee268a2b6f436ce7b6033328ca6f696710164f308ac0578fae7e383bc`
- `tests/test_mailbox_argument_hint.py`  `115708cf249fbc21a7c80e3bc66b80c2ae881ee0df89348d26ba543b2efa401d`
- `tests/test_read_wake_brief_hint.py`  `33c8f3537eadcbe4b10bb54e942edd260857407dfbba2c4c891312828e499c77`
- `tests/test_wake_brief.py`  `fe30d9070babcc98427183e975dd10bf687fc45ae7bddc7f3ca0d1576feb1bff`
- `tests/test_wake_wake_brief_hint.py`  `c432a3212dd6ff1e5fb3e3c7c9928c9b14940537eecd81ac647ca8cb5c2cd026`
- `tests/test_mailbox_batch.py`  `87b5f795937337afb1558d1f9e5c6c2a4866bdc33880edf5025600672565c491`

## Handoff

The original contribution's finish evidence remains at event 189307. This
repair is ready for independent integration; the reviewer need only confirm
the three fixed failures now pass.
