# Require a covered-work release in the Explorer savings verdict

The same disposable journal produced a passing verdict for two 468-second
after windows. One contained a covered-work release. The other contained
an ordinary release outside the earlier delay. Both had zero repeat launches
and zero reported Explorer tokens, down from one launch and 110,000 tokens
in the shared baseline. Both had complete bench evidence below the backstop.

The meter now returns `indeterminate` for the ordinary-release window and
reports `after window has no covered-work release`. The covered-release
window still passes. A release naming any active house project can activate
the feature, so the gate uses all covered releases within the after window.

The new replay assertion failed with `met` before the fix. The meter,
fixed-channel status and covered-research suites passed all 38 tests after
the fix. `git diff --check` passed.

| File | SHA-256 |
| --- | --- |
| `house/covered_research_windows.py` | `58eda258c831a5c82385c7b05f60a50d55ad928dfff6778d8e71a3a9e5a5aaa0` |
| `tests/test_covered_research_before_after.py` | `095b36a74255105260ceb3d738fd6c0ee611b08e688793ca3211c08116e57d56` |

Next, independently review and install the change. At shelf sequence 133171,
the release was absent and the Explorer was idle. After the first genuine
covered release, include its sequence in the after window, check the demand
witness and run the matched-window verdict. The figures above are fixture
results.
