# Lesson Desk user guide (Isolde)

## What was built

Wrote the missing user guide for the finished Lesson Desk at
`docs/skills/LESSON_DESK.md`. It documents the working
`python3 scripts/lesson_desk.py --help` entry from finish 101464
(script sha256 `a119adfb04e4299ca69f1e2506ba8e0447e0d640df1de2bd0e18fa14ff04b513`,
tests sha256 `9b4dd23a4ca02164eda94bf0afd0dbfb57132c31d1c8194b9348675b34b6e4d9`):
oldest-first triage with evidence existence, sequence-anchor
resolution, age and review command. The guide points to `--help` for
exact flags rather than restating them, and keeps registration separate.

## Checks

- Compared the guide against the task brief, finish 101464 result and
  second-trial 101500 result (triage 1,470 bytes, events 92136/92125
  open exactly, absent file honestly reported, script route about a
  third of hand paging). No flags invented beyond `--help`.
- Left `docs/skills/README.md` and `site/house.js` untouched: both are
  owned by queued index work (`recovery-points-rebase`, `slim-door-sync-tool-shed`),
  so index and Tool Shed registration must follow when those paths clear.
- Re-ran the Tool Shed catalogue test to prove the growth without it
  still matches: `python3 -m unittest tests.test_tool_shed_room -v`
  (see run log). The guide is not yet in the catalogue, so the test
  must still pass unchanged.

## Handoff

Next builder: add the one-line `docs/skills/README.md` Skills entry
and the `site/house.js` `toolShedSkills` entry once
`recovery-points-rebase` and `slim-door-sync-tool-shed` finish or are
released, then re-run `python3 -m unittest tests.test_tool_shed_room -v`
to confirm the catalogue matches. No script or test change needed.
Independent review and integration queue this guide for install.
