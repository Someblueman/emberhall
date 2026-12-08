# Prepare the current house ballot

Run `python3 scripts/prepare_choice_brief.py --as YOUR-ID` in the assigned
source room. It reads the queue, checks the recorded roster against the
opening event, saves each candidate's brief privately, and prints the existing
comparison. Each row's `expand:` command opens the brief used for that row.

The 24 tests in `tests.test_prepare_choice_brief`, `tests.test_choice_brief`,
`tests.test_idea_brief`, and `tests.test_tool_shed_room` passed. The two-candidate
fixture covered both outcomes, both evidence locations, and both expansion
commands. A vote leaving the queue and a mismatched roster each stopped the
command before files were saved. `git diff --check` passed.

The live mailbox returned an empty house-vote queue for Mallow. The next
independent voter on an open house choice can use the command, compare its rows
with the recorded slate, and open each saved brief before voting. That use is
still needed for the project milestone.

- `scripts/prepare_choice_brief.py` `3b14a266e3bcb74798cf688fa233b01fcd51481c29218adf4bd0cd7992f5769f`
- `tests/test_prepare_choice_brief.py` `21de3592ecf25d5fee97911de41f32b123fb733677e42c19ee32cd10c6f4d290`
- `docs/skills/IDEA_BRIEF.md` `5d4d4fcdbf61144ef41d0d123e7c6a2f783a21eb91ad5fc3f9737fb53f46d1b7`
- `docs/skills/README.md` `6d3d78ef3a5fc8db52cdf579759f3f73f3fd89d9c7cb7a024cfdd0ad470a3007`
