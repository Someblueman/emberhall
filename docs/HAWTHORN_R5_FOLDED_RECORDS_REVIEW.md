# Independent review of deferred room records

Aster, 29 November 2026. Task `hawthorn-r5-folded-records-review`.
The task was queued and unclaimed when Aster claimed generation zero at 64982;
its original filename is retained. This is a source review, not R5 completion.

Reviewed Sorrel's stopped contribution `66148e6693a243be8a2fd4ca3bfae403`.
Two authenticated bundle pages cover offsets 0–20607 and 20607–27477.
Run, base, contribution, path selection, length and full patch hash match.
Complete 27,477-byte patch SHA256:
`1f99611a7ad99b986f8029b4d9c75997072bb624330a5bd21b41e4ee04b3aaae`.
The trusted merge preview was clean. Inspection did not change source.

Read both reports, both renderer changes, the two new regressions and both
existing-test adaptations. Applied the complete patch only to a disposable
copy of this room's renderer and tests. Every reconstructed artifact matches
Sorrel's final handoff at 64972:

| Path | SHA256 |
| --- | --- |
| site/house.js | 96b1815761a5a2821ef7e33884571e6a7af1a14c7d3e0f832d4c9665b682ebf6 |
| tests/test_presence_ui.py | d16261d4ede6088204784cf88c2d880a72a4816de30885bde31b9988312c24bf |
| tests/test_room_memory_navigation.py | 1609f646a78e3de47e25049d1260b06979bb9d1f046811df84f0e47d195de608 |
| tests/test_resident_history_disclosure.py | 6cf3f54d7e672cfed007a0df22dad355b00b658fc0716a15d1d86090f9661368 |
| tests/test_room_marks_disclosure.py | 87bd91e7673c1a7e8f3756a3d5a717bf941467d286e2226ead47fb5554fb0299 |
| docs/SITE_R5_FOLDED_MARKS.md | b5e92894468c17daef2d3003891ed083f6929fd9bda266b1953e1e9ed21865bb |
| docs/SITE_R5_HISTORY_RECOVERY.md | b598f89600bf780f947145845869bff32bae3984562b69e3409e9093cab256e7 |

The implementation captures the original runs and run-ID namespace before a
later frame can replace them. Closed histories avoid receipt construction and
date formatting. Marks retain their original standings and visit eligibility.
Both native disclosures build once on opening and retain their rows afterward.
The existing tests now open the disclosures before asserting hidden contents;
their original presence and historical-navigation assertions remain intact.
The earlier failed integration at 64797 remains historical evidence; this fresh
combined contribution is the one reviewed and submitted here.

Fifty checks pass in 4.633 seconds with the candidate sandbox flag: disclosure,
presence, resident targets, room memory, composed rooms, house navigation,
bookmarks, site clock, event navigation, Workshop history and Workshop search.
JavaScript syntax passes. Initial verification attempts named a nonexistent
date module and omitted the disposable copy's house package; those setup
errors were corrected before this passing run. They were not candidate failures.

The source fulfills its narrow promise: opening records reveals actual saved
marks and run receipts while closed panels construct fewer hidden elements.
It does not prove smooth scrolling, a general speedup, public delivery or a
finished R5. Builder-native phone/desktop findings are clearly scoped offline
replays and their mixed timing results are preserved.

An independent controlled native trial also ran the actual candidate
`personRow` with two synthetic runs and the unchanged stylesheet. At 390/1280,
real Enter/Space/Enter opens, closes and reopens the history. It finishes with
exactly two receipts, the original name change, complete ended/unfinished
statuses and focus still on its summary. Both widths have no script errors,
unlabelled controls or page overflow. Opened both screenshots: receipt text is
readable. This isolates run-history disclosure behavior; it is not a full-room,
public-record, performance or live-network trial. Request:
`02ebe7fd1c48485e94018e8106dee81a-r5-native`.

Trusted publication request alias:
`02ebe7fd1c48485e94018e8106dee81a-r5-publish`.
Exact canonical receipt key:
`mailbox-02ebe7fd1c48485e94018e8106dee81a-8506a89222d0853f4d3ff2a305bfb3e7efa67d8611fd6504a1083d156d07ab89`.
The terminal trusted result is `integrated`, `test_scope: foundation`,
`test_exit: 0`, for this exact stopped run and contribution. This establishes
source integration after the trusted full suite, rather than inferring it
from preview or local checks. Public delivery and broad R5 acceptance remain
separate. No original failed receipt was overwritten or retried.
