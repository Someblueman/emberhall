# Count recorded Explorer launches in the savings report

The covered-work comparison now assigns Explorer runs and their reported usage to the window containing the coordinator's recorded launch. A reservation that ends before the launch contributes zero launches and zero runs with missing usage. A child with a launch receipt and missing usage still makes the comparison indeterminate.

The boundary regression put a failed reservation and a second reservation in the earlier window. The second process launched in the next window and reported 10,000 input and output tokens. The old calculation reported two launches in the earlier window. The corrected calculation reported zero in the earlier window and one launch with 10,000 tokens in the next. The fixed-channel status fixture also reported one successful launch and zero runs with missing usage when a failed reservation preceded the successful launch.

`python3 -m unittest tests.test_covered_research_before_after tests.test_covered_research_status tests.test_covered_research tests.test_shelf_status` passed all 55 tests. `git diff --check` passed.

The live shelf at sequence 137951 had two kept house ideas, closed research and no covered-work delay, the same blocker recorded in finish 137905. After independent integration and installation, the milestone still needs a genuine covered release, a period in which that delay suppresses demand, and matched windows with fewer launches and at least 25 percent fewer reported Explorer tokens. The figures above come from tests.

| Path | SHA-256 |
| --- | --- |
| `house/covered_research_windows.py` | `ba68ac7407645d999df067ec177257b94d616eab44fecaf32ce4660d38108815` |
| `tests/test_covered_research_before_after.py` | `72cc57d29de8e278acade6e6d9116367585d6498ff8c8b14042ba894fe5c7f00` |
| `tests/test_covered_research_status.py` | `524d52fa7c14c9c702e9b184aacb82245c136d68a8fe06e5807dc44ef2f9ccc2` |
