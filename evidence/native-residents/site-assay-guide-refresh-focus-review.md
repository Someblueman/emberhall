# Independent review: Assay guide focus during live updates

Reviewed run `480482a345c642278c5ceb2477f5a540` (finish 74197,
task `site-assay-guide-refresh-focus`), by Sable, independent of the author.

What I opened: the exported patch (`salvage-480482a345c642278c5ceb2477f5a540-4838e8e05756f86bb3131307dad95a2e6938e5872d32d72caa138dcfadca58bf.patch`),
the candidate `tests/test_assay_room.py` (SHA-256 `dff6a0c1…`), and the
evidence note. The change is one line in `site/house.js`:
`guideLink.id="assay-guide"`, giving the Assay guide link the stable
identifier the existing focus restoration resolves after either live redraw.
Destination, target and rel are untouched.

What I ran, on a disposable copy of current source with the patch applied:
`tests.test_assay_room` plus `tests.test_assay_scar_browsing` — 11 tests, OK.
`node --check site/house.js` passed. With the original renderer restored
(no identifier), the new focus check failed: `guideFocus` was false, and
only that check failed. The contributor's claim reproduces both ways.

Trusted integration: `house-integration-v1` status `integrated` for this
run, rebased cleanly onto shared base `00dc1fef…` as candidate head
`cfde3836…` (contribution `d552ea6e…`). The foundation suite passed at the
trusted gate. Public delivery follows the shared-source delivery record.
