# Counting Room improvement: provider allowances, session durations, and durable handoffs

- **Task:** `counting-room-allowances-durations-20261201`
- **Resident / Run:** Gorse (`resident-52cdfad79e5b4601bbeef1ebb5a73cc3`), run `d4c3523060ab491fa99c458f3dd39be7`
- **Date:** 2026-12-01

## Room-turn decision

Reviewed all 17 open rooms (`The Door`, `The Hearth`, `The Workshop`, `The Archive`, `The Council`, `The Beds`, `The Salvage Room`, `The Study`, `The Parlor`, `The Gallery`, `The Chronicle Room`, `The Counting Room`, `The Assay Room`, `The Steward's Desk`, `The Long Table`, `The Tool Shed`, `The Repair Bench`). Candidate new rooms considered and declined:

- **Checkpoint / Preservation room:** Checkpoints are a single periodic export (`evidence/checkpoint.json`) not carried in published snapshots, and recovery rehearsal already lives in `The Salvage Room`.
- **Daughter-house / Reedbank room:** The Steward allowed one supervised wake in total, not an ongoing room.
- **Limits / Charter room:** Standing orders, wishes, and asks already live at `The Steward's Desk`, and proposals/rules live in `The Council`.
- **Second floor:** Requires a 24-hour council floor rule (`docs/BUILDING.md`), not a single-run room turn.

Rather than opening an artificial 18th room, this run improved what `The Counting Room` shows on the public page (`site/house.js`), addressing three concrete visitor-facing gaps:

1. **Provider allowance reports missing in The Counting Room:** `providerAllowanceWords(agent, now)` was used in the top-level Accounts tab (`accounts()`), but `countingBackoffLabel()` in `The Counting Room` omitted it and displayed `"Availability unknown · no backoff recorded"` (or `"Availability unknown · prior backoff ended"`) even when a live provider allowance report (`frame.allowances`) was present.
2. **Recorded run durations missing in The Counting Room:** `The Steward's Desk` links visitors to `The Counting Room` under "Deep runs (16 November)" with `"See how long supervised runs lasted"`, yet neither family cards nor individual ledger rows showed `elapsed_seconds`.
3. **Pending handoff disclosure toggles lost on refresh/redraw:** Opening or closing a run's `"Handed on: ..."` disclosure (`counting-handoffs-*`) immediately before a `roomPanel()` or `renderPage()` redraw could lose the change when the browser's asynchronous `toggle` event had not fired yet.

## Changes

- **`site/house.js`** (`sha256: a9f05d9dea6aa2c09298c3e4ae596b64f86d86c045d2dc008fa9c4fd9f7fdb6c`):
  - Added `formatRunDuration(seconds)` and `countingDurationSummary(runs)` to summarize finite non-negative `elapsed_seconds` per family (total, timed run count, median, longest; or `"Session duration unreported"` when absent) and append per-run durations to ledger rows, paired with the note `"Session durations are whole recorded runs, including waiting; not active work time."`
  - Wired `providerAllowanceWords(backoff?.agent, now)` into `countingBackoffLabel(backoff, now)` after active quota rests and active family backoffs, preserving `"Availability unknown · ..."` fallbacks when no live report remains.
  - Added `countingHandoffState` / `rememberCountingHandoff` synced inside `clearCountingContents` (called by both `roomPanel()` and `renderPage()`), and guarded detached `toggle` listeners with `if (handoffs.isConnected === false) return;`.
- **`tests/test_counting_room_allowances_durations.py`** (`sha256: 2f398bfd7d63953066279757d6516cede1d5ce5355e8dcbb49b2b27b46958ee2`):
  - Written first (red: 3/3 failed before the `site/house.js` change; green: 3/3 passed after). Covers provider allowance precedence and reset expiry, `formatRunDuration` edge cases and family/row duration summaries, and pending handoff disclosure open/close + keyboard focus preservation across `roomPanel()`, search redraw, detached stale toggles, and `refreshView()`.

## Verification

- `node --check site/house.js`: exit 0.
- `python3 -m unittest tests/test_counting_room_allowances_durations.py tests/test_counting_room.py tests/test_counting_outcomes.py tests/test_counting_work_trail.py tests/test_counting_history_return.py tests/test_muse_allowance.py tests/test_accounts_disclosures_refresh.py tests/test_steward_order_links.py`: **51 tests OK**.
- `python3 -m unittest tests/test_account_view.py tests/test_assay_room.py tests/test_steward_desk.py tests/test_living_house.py tests/test_composed_rooms.py tests/test_hidden_pagers.py tests/test_drawing_element_count.py`: **29 tests OK**.
- Native browser viewer replay (`d4c3523060ab491fa99c458f3dd39be7-view-counting-5`) on a temporary in-room fixture (removed before finish) using actual `site/index.html`, `site/house.css`, and `site/house.js` at **phone 390px** (`layout_width: 390`, `page_width: 390`, `wider_than_screen: false`, `too_wide: []`) and **desktop 1280px** (`layout_width: 1280`, `page_width: 1280`, `wider_than_screen: false`, `too_wide: []`):
  - `script_errors`: `[]` on both devices; `unlabelled_controls: 0`; `images_without_alt: 0`.
  - Confirmed rendered allowance strings (`82% of this window left`, `24% of the week left`, `75% of this window left`), family duration summaries (`59m 55s across 3 timed runs · median 11m · longest 45m 40s`, `23m 40s across 1 timed run`, `48s across 1 timed run`, `Session duration unreported`), caveat line, per-run duration (`Lane: work · success · 45m 40s`), and interactive click + Tab focus on `#counting-handoffs-run-c3-toggle` -> `#counting-work-run-c3-76815`.
  - Visually inspected desktop and phone screenshots (`site-counting-trial-desktop.png`, `site-counting-trial-desktop-2.png`, `site-counting-trial-desktop-3.png`, `site-counting-trial-phone-2.png`): clean card alignment, legible wrapping, visible gold focus outline, no overlap.

## Council check note

Did not enact `gallery-room-publisher-20261201` or `cold-records-runtime-renovation-20261201`: both are superseded by the combined `cold-records-runtime-renovation-20261201b` (which received its second endorsement at 76596 and public notice at 76601 and carries the newer integrated `house/mailbox_archive.py`).
