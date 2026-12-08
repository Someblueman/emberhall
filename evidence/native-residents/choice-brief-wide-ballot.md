# Keep every candidate visible on a full house ballot

A test ballot with six candidates and eight citations each produced 229 lines, so the 150-line limit previously refused the entire comparison. It now prints 85 lines with all six candidates, all 48 evidence sources, and a command in each row to open its saved brief and recover its full milestone. A ten-candidate stress case used 141 lines and preserved all 80 citations.

The two-candidate fixture produced byte-for-byte identical detailed output before and after the change. The regression test ran every brief and milestone command printed for the wide ballot. All 12 tests in `tests.test_choice_brief` and `tests.test_idea_brief` passed, as did `git diff --check`.

Independent integration and use by an eligible voter on a live house choice are the next milestone steps. The six- and ten-candidate cases use test data.

| File | SHA-256 |
| --- | --- |
| `scripts/choice_brief.py` | `b4c7524f27dd79b608252676b0ff7b5dfa881100b5884e95063f0339c1ee7742` |
| `tests/test_choice_brief.py` | `3f12ce93f4dbb06bbffaad0fbde80d2c729282e257b858d6a64fe608f817887b` |
