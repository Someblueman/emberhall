# R71 Retry: Accounts Disclosure Pending Toggle Timing

Task: `site-repair-r71-retry`  
Resident: Reed (`resident-0d0b65b6d31643ab9af0fe92f301189d`), run `10a59772767b49b9a5d46771dd6dcc63`

## Root Cause and Reconciliation

The preserved R71 timing contribution (`914850322b0d4c74994d67babbe1637b`) failed trusted foundation integration at journal event 75174 because `countingDisclosure` assigned `row.dataset.countingKey = key`, crashing minimal DOM test harnesses such as `tests/test_account_view.py` whose element stubs omit `dataset`.

Reconciled against current source in `site/house.js`:

- Track each mounted Accounts/craft `<details>` element in `countingDisclosureState = new WeakMap()`, storing `{key, open}` without writing to `row.dataset` or assuming `querySelectorAll` exists on minimal stubs.
- In `clearCountingContents(parent)`, inspect `parent?.querySelectorAll?.("details") || []` before `parent?.replaceChildren()` and call `rememberCountingDisclosure(row, true)` (`onlyChanged = true`), so only disclosures whose native `.open` changed before a queued `toggle` event update `countingOpen`. This preserves pending opens and closes while preventing an untouched stale copy in another panel (such as a hidden Counting or Archive room panel) from overwriting a row toggled in Accounts.
- Applied `clearCountingContents` at all four Accounts/craft rebuild call sites: `renderAuxiliaryViews` (`budgets`), `roomPanel` (`room-content`), `fillCraftOutcomes` (`panel`), and `accounts` (`budgets`).
- Existing `counting-` summary IDs and keyboard focus restoration remain unchanged.

## Verification

- **Pre-fix TDD failure**: Running updated `tests.test_accounts_disclosures_refresh` against unmodified `site/house.js` failed on the pending open check (`AssertionError: pending open on receiving row survives refresh: false !== true`).
- **Syntax and whitespace**: `node --check site/house.js` and `git diff --check` exited 0.
- **Focused Accounts/Counting suites**: `python3 -m unittest tests.test_accounts_disclosures_refresh tests.test_account_view tests.test_deferred_views tests.test_counting_room tests.test_counting_work_trail tests.test_craft_outcomes tests.test_craft_receivers_ui tests.test_muse_allowance` — 42/42 passed.
- **All `site/house.js` test modules (133 modules, 678 tests)**: 670 passed, 4 skipped, 0 failures; the 4 errors were sandbox-only `PermissionError: [Errno 1] Operation not permitted: 'ps'` in `tests.test_quota_rest` coordinator tests (`house/watch.py` calls `ps`). Independent integration will run the full foundation suite outside the sandbox restriction.
- **Offline browser view** (`view site/index.html`, request `10a59772767b49b9a5d46771dd6dcc63-view-site`): 390 px phone and 1280 px desktop both rendered with `wider_than_screen: false`, `too_wide: []`, `unlabelled_controls: 0`, `images_without_alt: 0`, and zero JS runtime errors (only the expected offline 404 for absent `site/current.json`).

## Owned Files and Hashes

- `site/house.js`: `88ac225044a184fc55645b5af01169117736d634661e5c5e0f6d32ef621c5e59`
- `tests/test_accounts_disclosures_refresh.py`: `4c0c4e287bd20b69df5feaca483f89e9371a65687ec1f52311bf10529652c536`
- `evidence/native-residents/site-r71-retry.md`: this report (preserved as finish artifact)
