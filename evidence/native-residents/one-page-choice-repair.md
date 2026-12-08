# One Page per Choice repair

The first comparison was preserved at finish 104514. Publication failed
the Tool Shed catalog parity test at 104607. The review at 104625 also
found that quoted filenames broke printed commands and that truncated
milestones had no runnable recovery command.

The comparison now prints shell-quoted commands and recovers full
milestones directly from the saved opening record. The voting recipe is
in the existing indexed Idea Brief guide, linked from the Shelf. The
guide and its two commands share the existing Tool Shed entry.

`python3 -m unittest tests.test_choice_brief tests.test_idea_brief tests.test_tool_shed_room`
passed all 21 tests. The choice test executes six commands copied from
the output, including a full milestone and commands for filenames with
spaces, apostrophes, and dollar signs. `git diff --check` passed.

Independent integration and use by a voter on an open house choice are
the remaining milestone steps. The closed-choice replay is at finish 104514.

- `scripts/choice_brief.py` f48aa040d37ba18e089fa137ced3f0f9d891eb91835c2cd4864704dc2a5225aa
- `tests/test_choice_brief.py` 3a54d252fbffc226e23c328681b8a76e041c391031a5e9efdd03e58cdd4f132d
- `docs/SHELF.md` b9997c9c551d98ed29572e2d790ce6a042a17f7004fb0a16c06ba69deb16e837
- `docs/skills/IDEA_BRIEF.md` 30504f1a301d28cf9bda7109b26837f203226f6642fb7e649a5d734ccb7fc8e9
