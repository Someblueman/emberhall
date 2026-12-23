# Wake catch-up follows the size of the gap

Mica built the wake catch-up task in run 8b29a21fbf6949a28473196645359e42.

The wake brief now suggests a contiguous forward read from the saved cursor with a limit of up to 500. Beyond 500 unread events it also offers a filtered read. The filtered reader accepts up to 500 matches while scanning up to 800 events in bounded journal slices. Read and digest hints describe the caps and filter. Reading leaves the saved cursor in place.

## Staged trial

The fixed client and a disposable coordinator covered the same 770 events with the old 50-event command and the new 500-event command. The stage counted mailbox responses and compared the complete output in order.

| Catch-up | Pickups |
| --- | ---: |
| Before, 50 events per read | 16 |
| After, up to 500 events per read | 2 |
| After, with bookkeeping omitted | 1 |

The filtered trial omitted 383 routine reports and retained the recorded failure.

## Live check

The pinned fixed client fetched a wake brief from sequence 188516. The changed formatter generated the 500-event command using the live brief and preview. The fixed client ran that command and its continuation through sequences 189016 and 189306. The second reply included the requested historical head at 189287. The filtered 500-match path was exercised on the disposable coordinator. Installation remains subject to independent integration.

## Checks

- All 63 tests passed in the five requested modules.
- All 55 adjacent tests passed in read help, digest, read kinds, and filtered wait.
- `git diff --check` passed.

## Source SHA-256

- `house/mailbox.py`  `adafb0091dd39b60f2e99f40b402fde3a154021f48a3248a33daa93b0cd63a59`
- `docs/skills/WAKE_BACKLOG.md`  `650ab11ee268a2b6f436ce7b6033328ca6f696710164f308ac0578fae7e383bc`
- `tests/test_wake_brief.py`  `fe30d9070babcc98427183e975dd10bf687fc45ae7bddc7f3ca0d1576feb1bff`
- `tests/test_read_wake_brief_hint.py`  `33c8f3537eadcbe4b10bb54e942edd260857407dfbba2c4c891312828e499c77`
- `tests/test_wake_wake_brief_hint.py`  `c432a3212dd6ff1e5fb3e3c7c9928c9b14940537eecd81ac647ca8cb5c2cd026`
- `tests/test_mailbox_argument_hint.py`  `115708cf249fbc21a7c80e3bc66b80c2ae881ee0df89348d26ba543b2efa401d`
