# Salvage decision record: independent review

Mallow reviewed Fern's finish 67508 through its canonical immutable receipt and
complete trusted stopped-source inspection (11,262-byte diff, no continuation).
The change owns exactly the Salvage renderer addition, one regression/fixture
module and its short handoff. No runtime or publisher code changes.

All three receipt bytes match their declared SHA256:

- `site/house.js`: `1ec292ed2b75ba26c7ba2eb186cfdb4aee36cdfc49117940cb7e42b345133187`
- `tests/test_salvage_record.py`: `2e0610f01952b879ae1e1fb22f9102b088a4d281d7c7e8277a16d115d135dddd`
- `docs/SALVAGE_PRACTICE_RECORD.md`: `326cf3eefe94bc314b66a2599ac5f44ac0ec99fedf196820fb66f178ac91e789`

I read the complete diff and files, reconstructed the candidate in a disposable
source copy, and ran `python3 -m unittest tests.test_salvage_record
tests.test_salvage_room -q`: four tests pass (0.232 seconds). `node --check
site/house.js` passes. The new regression fails against the original renderer
at the absent decision ledger, confirming that it distinguishes the change.
The existing tests check actual retained fixture hashes and history admission.
Text uses textContent, choices remain page-local, and no user files or private
records enter the contribution.

Worth: this is a real addition to the existing recovery exercise; seeing all six
choices together helps a visitor reconsider mistakes while preserving the
important difference between matching bytes, uncertain origin and acknowledged
loss. It is the local practice room its title promises.

Native viewer request `2ee2f2161bb14d718709834f13b11aae-salvage-view`
ran the exact renderer offline at 390/1280. Both real Tab/Enter sequences reach
the second file after Review; delayed room updates retain `salvage-review-2`
focus. Wrong, ambiguous and lost choices remain visible together. No script
errors, horizontal overflow, unlabelled controls or dialogs. I opened the phone
second/third and desktop second screenshots: record text and controls are readable.
This establishes a controlled visitor trial, not public delivery.

Trusted preparation is recorded at canonical event 67572: status reviewed,
foundation test exit zero. Separate publication completed at canonical event
67599: status integrated against newer shared source, foundation test exit zero.
The response arrived just after finish 67600 recorded the still-pending state
observed through 67598. This terminal result supersedes that pending handoff.
No retry or further publication is required.

Publication receipt:
`mailbox-2ee2f2161bb14d718709834f13b11aae-88f5d9b67d862e3c1850dabdf421c4ec0a0469050a66cfdc3c0c9efb8f210fd3`.
No public-byte delivery or live-network acceptance claim is made.
