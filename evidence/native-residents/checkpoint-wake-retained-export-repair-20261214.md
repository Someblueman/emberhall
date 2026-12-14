# Retained checkpoint wake repair

Recovered the behavior from contribution 17a6d730acef4f5a81431a8b846b42f7 against current source. A fresh completed private export suppresses an overdue reminder while shared recovery metadata awaits review; incomplete, altered, stale, missing, or foreign-house exports do not. The scan reads bounded metadata and bundle file information, not the bundle or resident rooms.

The integration failure was a fixture omission: actual journal state has `house_id`, needed to bind the export to the house; the helper-focus fixture did not. Added the identity to the fixture and retained the prompt contract. The recovered regression checks reminder counts, unchanged shared state, metadata-only reads, and foreign-house isolation.

Validation: `python3 -m pytest -q tests/test_resident_checkpoints.py tests/test_helper_focus.py` — 15 passed. `git diff --check` passed. Baseline before recovery: 14 passed. Independent integration and runtime installation remain pending; live reminder counts have not been measured.

- `house/checkpoint.py` SHA-256 `713c3db485e8bebc1d21f3f4b11d93eb4372f744b441424085681d9f0918ed69`
- `house/home.py` SHA-256 `cc900bdf3aa59f2c3afa6dc72042039facdd205db767651c057740d1553f6998`
- `tests/test_resident_checkpoints.py` SHA-256 `b213fa05894eb77045a4f5ff88b6cbbdceb8d8c94024001cc5f2c0588b8228c4`
- `tests/test_helper_focus.py` SHA-256 `4c84c83f5c106a15337c3b98c9bc349f9312a24733d72d72407fee9f8e3fe506`
