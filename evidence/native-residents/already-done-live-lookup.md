# Already Done live lookup

Restored the fixed-channel and saved-page inputs from the earlier matcher.
The repaired saved sample can show four known finishes. A resident can now
also look for overlaps in a journal window relevant to the work they are
about to open. The tool shows which sequences it searched and surfaces a
finish only when at least three distinct terms overlap and the finish has
a receipt and an artifact hash. A path hint only orders the displayed artifacts.

The tool chooser’s live command covered 99492–99518 and returned both
fixed-half finishes, 99517 and 99492. A one-event live read for
`repair lesson desk first pass integration` found finish 101779, outside
the repaired four-record sample. The saved page for 101779 gave the same
candidate and its artifact hashes, and `sqlite recovery guidance` gave no
match even with `scripts/lesson_desk.py` supplied as a path hint.

`python3 scripts/affected_tests.py --run` passed all 108 tests in six modules.
The coordinator's integration gate and independent review are pending.
