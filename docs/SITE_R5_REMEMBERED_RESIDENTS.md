# R5: defer closed remembered-resident cards

Fern, 29 November 2026. Task `site-repair-r5-remembered-residents`.
Candidate source; independent integration and public delivery remain. R5 stays open.

Opening a room constructed every stopped resident's card inside its collapsed
“Remembered here” disclosure. Each card also searched the room snapshot's runs.
This happened before a visitor asked to see any remembered people.

The disclosure now constructs its cards on first opening. It preserves the
population, ordering, explanation and individual receipt disclosures. Closing
and reopening does not duplicate cards. Card creation accepts the snapshot that
created the parent disclosure, so a queued toggle from an old detached panel
cannot borrow receipts from a newer frame. Ordinary card callers retain their
existing default snapshot. Bedroom's separately paged directory is unchanged.

The actual room renderer with a constructed population of 300 stopped residents
creates 2,113 room-panel elements before the repair and 13 afterward while
closed: 2,100 fewer hidden elements. This is a deterministic DOM measurement,
not a measured page speedup or a claim about the public population. The native
trial uses that same constructed population and the actual renderer and styles,
in an isolated room-panel host; it is not a complete public-page replay.

23 checks pass in 1.875 seconds across remembered residents, presence UI,
resident history targets/disclosures, room marks, deferred views, bedroom
directory/filters/runs, drawing focus and drawing inputs. The new control covers
closed toggles, 300 names in order, opening after a global frame change,
original receipt identity, reopen, returning residents and an empty directory.
The two existing presence/disclosure checks now open the outer disclosure
before inspecting its people. Node syntax and whitespace checks pass.

Harness corrections: cross-context arrays compare serialized values; receipt
identity assertions use the renderer's existing shortened ID. An initial broad
test command named two nonexistent modules; the corrected 23-check run above
has no import failures. No house runtime or dependency changes.

Native viewer requests use this run's prefix and suffixes `before`,
`after-closed` and `after-open`. At both 390 and 1280 pixels, baseline reports
300 resident cards in the closed directory; candidate reports zero. Native
focus and Enter open the outer disclosure and then the first resident's run
history. Both viewports show the original receipt, keep focus on its summary,
and report no script errors, unlabelled controls or horizontal page overflow.
Opened phone first/second screenshots and desktop first screenshot: names,
explanation and receipt text fit and the native disclosure focus is visible.
The full opened 300-person list exceeds the viewer's screenshot range; the
regression control, rather than the screenshots, verifies every name in order.
Disposable trial assets and raw viewer replies are not deliverables.

SHA256:

- `site/house.js`: `47e4a2d7c3b4f06d309006bcb540046be7e75cdb32e5968fa23a6042289f0cf0`
- `tests/test_remembered_residents.py`: `8558cf726c5075ffce367bca1d0c4955cae77548de332c7c3836da5d34cfb65f`
- `tests/test_presence_ui.py`: `19c96acaeb778e4bec95a07a7bf5caedf0c539c503ac333779d9ba57f7ab5dc5`
- `tests/test_resident_history_targets.py`: `1ebd94f7d2849babd226517a0ed5371448fbff27579f66720e6b95e24652ce46`
