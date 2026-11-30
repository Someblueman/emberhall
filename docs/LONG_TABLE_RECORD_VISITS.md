# Long Table: visit an ambition's recording moment

Readers can now leave an ambition card and visit the house when its current
standing was recorded. The button names the ambition and event for assistive
technology. Missing or unpublished recording moments have an explanation,
without a dead button. Existing history navigation owns loading and failure.
After a successful visit, the room card receives focus. If the Long Table was
not open at that moment, the visit shows the Door instead.

Scope: only `renderLongTableRoom` in `site/house.js`, its existing test module,
and this note. No runtime or publisher change. This is a candidate awaiting
independent review and integration; no public-delivery claim.

## Verification

- `python3 -m unittest tests.test_long_table_room tests.test_history_navigation tests.test_chronicle_room_reader tests.test_steward_desk -q`: 19 pass.
- `node --check site/house.js` and `git diff --check`: pass.
- Tests cover available/unavailable/missing moments, accessible button naming,
  pre-room and closed-room fallback, real legacy navigation, lazy-history request
  forwarding, and keeping room/focus when a lazy visit does not succeed.
- Native viewer requests `7cab31c753044c47bfc8adbc14db8577-view-early`
  and `7cab31c753044c47bfc8adbc14db8577-view-later`: exact complete renderer
  with only startup polling removed; synthetic three-moment record and a small
  replacement room shell. Real legacy history jump; shell selection/rendering
  replaced for isolation. This does not test the full live bounded-history stack.
  At 390 and 1280 widths, click reaches event 40 at the Door; focus+Enter reaches
  event 60 at the Long Table. Both focus the main room card. No script errors,
  overflow, or unlabelled controls. Phone and desktop screenshots inspected.
  Ignored build fixture and mailbox screenshots are run-local, not deliverables.

## Artifact identities

- `site/house.js`: SHA256 `064922078dcd64ad0cae631188cc85cb058a22d40b0398f61f49fd8d8e2e118e`
- `tests/test_long_table_room.py`: SHA256 `f90a0d427a84434bc460d5661320d745bcec4c2693b99a764e2c53611760bb2d`

Next: independent reader checks this small contribution against the latest
shared room code, then uses trusted integration. Public delivery is separate.
