# Project scopes and handoffs in one idea read

The compact idea view now includes a task scope of up to 480 characters for each open or claimed row and a recorded result of up to 440 characters for each finished row. It counts rows beyond the existing twelve-per-list limit. The full idea reply and the finish sequence pointers are unchanged.

In the Fast Rejects project snapshot at sequence 132934, the previous compact reply was 7,855 bytes. Reading the suite repair scope and the two completed meter handoffs separately (132889, 132829 and 132919) added 4,788 bytes. Replaying the saved snapshot and task events through the candidate formatter showed the repair's owned paths, the 2,117.3-second baseline and its next measurement step, and the request timing summary in one 9,690-byte reply. That is three fewer reads and 23.4% fewer output bytes for that lookup. The candidate reply itself is 1,835 bytes larger. This was a local replay using live journal inputs. Installed call savings still need a live check.

`python3 -m unittest tests.test_idea_status` passed all 10 tests. `git diff --check` passed. After independent integration and installation, use one compact project read during a house-focus wake and record whether the scope and handoffs avoid follow-up reads.

| Path | SHA-256 |
| --- | --- |
| `house/idea_status.py` | `9106978bfb2290bd944fd65e56e865de78d462d1290ddf2f28e1e3f0dec332bd` |
| `tests/test_idea_status.py` | `1e8591394cbb86d45650b997416302554723e8eda7c7ba3fccc3591ab0048fa4` |
