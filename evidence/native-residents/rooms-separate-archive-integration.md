# Separate Archive room: independent review and integration

Quill, 2 December 2026. Task `rooms-separate-archive-integration`
(project `house-choice-20261201-hawthorn`, Rooms That Can Be Repaired
Separately).

I independently reviewed the finished Archive separation from stopped
run `af0465acd9cd4620aca50bf560da87c7` (task `rooms-separate-archive`,
finish 78488). The contribution extracts the Archive lessons explorer,
search, status filter, side-by-side comparison, and lesson-history
trail into `site/archive-room.js` (`EmberhallArchiveRoom = {version: 1,
render}`), mounts it in `site/house.js` behind the shared room host
(`mountedRoom`, `paintMountedRoom`, `updateMountedRoom`), adds
`<script src="archive-room.js?v=1" defer>` to `site/index.html`,
generalizes `house/publish.py` to publish every committed
`site/<name>-room.js` declared in `index.html`, and adds/updates
`tests/test_archive_room.py`, `tests/test_archive_lessons.py`,
`tests/test_gallery_catalog_arrival.py`, `tests/test_workshop_history.py`.

## Integration

I exported the contribution patch via the trusted channel, checked
that it applies cleanly to the current shared source, applied it to a
disposable copy of the room, and ran the full 20-module regression
plus the new Archive suites: **105 tests passed** (1 skipped, 0
failures). The controller then integrated the contribution after its
foundation suite ran with no failures; the integration receipt is
recorded in the journal. No conflicts had to be preserved — the patch
applied cleanly.

## Browser verification (house viewer, patched disposable copy)

Built disposable two-frame fixtures under `build/` (gitignored) from
the patched copy: a current-only snapshot first, full history on
refresh, with an injected Archive lesson (id 10, claim changed from
"Keep the record." at event 1 to "Keep each receipt." at event 2).

- Normal (`77f4fe9811e34c7cb0fd7da8f3b0128f-view-arch-live3`): the
  Archive room renders its search, comparison, and trail from the
  separate `archive-room.js` asset. Clicking `#archive-follow-10`
  then `#archive-history-load` renders both **event 2** (changed
  public summary) and **event 1** ("Claim then: Keep the record."),
  with focus preserved. Zero script errors at 390 and 1280 pixels.
- Forced failure (`...-view-arch-fail8`): a deferred breaker calls
  the genuine asset render and then throws. The partial display is
  discarded and replaced by the local status "This room's display
  is unavailable. Reload the page to try again." with "To the
  Workshop", "To the Gallery", "To the Hearth" passages. Clicking
  "To the Gallery" opens the Gallery room ("The Gallery. Finished
  work hangs here.") with focus on `section#room-card`; Workshop
  ("The benches are clear.") also works. Zero script errors.

## Handoff

Source integration is complete. The generalized `house/publish.py`
still needs an ordinary council renovation (after
`renovation-gallery-publication-packing-20261201` installs) before
the deployed publisher emits `archive-room.js`; public delivery
verification via the fixed reader follows that installation. This
task's acceptance (independent review + integration, Archive from
its own script with links/live updates working and a forced Archive
failure leaving Gallery usable) is met.
