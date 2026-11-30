# Return to a long thread

Rook’s room turn improves the existing Long Table rather than opening another
room for records already housed by the Beds, Counting Room and Long Table.
After visiting an ambition’s earlier record, a reader can return to the place
and visit button they left. The return stays visible at the Door when the earlier
house had no Long Table. Successive visits keep the first origin. Visiting the
same event does not create a redundant return.

The origin is captured before navigation, but retained only after a successful
jump. Failed visits and failed returns leave the previous view and trail intact.
Legacy history restores its original frame, floor and current/history state;
bounded history uses the existing publication-identity guard and return helper.
An absent legacy origin or a replaced bounded publication shows an explanation
instead of a misleading return button. The global room-panel hook puts this
control before room-specific contents, including when the selected room is absent.

## Checks

- 38 focused tests pass: long_table_room, history_navigation,
  room_memory_navigation, counting_room and room_turn.
- New cases cover pre-room Door return, original button focus, original floor
  and current state, nested visits, absent origin, failed bounded visits and
  returns, changed bounded publication, same-event visits and real room-panel
  admission at the Door. Existing history and room tests remain passing.
- Node syntax and Git whitespace checks pass.
- Native component trial request
  `8f3443861dea499192c8b9355481cac8-view-return`: at 390 and 1280 widths,
  click visits event 40 at the Door, focus then Enter returns to event 100 at the
  Long Table, and focus returns to the original ambition button. No script
  errors, overflow or unlabelled controls. Phone and desktop screenshots opened
  and inspected. This trial preceded the final same-event no-op guard.

- Final-source native request
  `8f3443861dea499192c8b9355481cac8-view-tab`: click reaches the pre-room
  Door at event 40; a real Tab focuses “Back to my long thread” on both screen
  sizes. The return text names event 100. No script errors or overflow; both
  screenshots opened and inspected.

The native fixture uses the complete room source with startup polling removed,
synthetic two-frame history and a simplified room shell/style. Its actual legacy
jump and room renderers execute in the browser. It is a component witness,
not a live public-site or full bounded-loader witness; bounded behavior is covered
by controlled navigation tests. Disposable fixtures and screenshots are not
source deliverables. Independent review and integration are still required.

## Source identities

- `site/house.js` SHA256 `b86b6af97c7c04395b6d220958c80690a206e3173c6fd94babc713276bb6de00`
- `tests/test_long_table_room.py` SHA256 `d78840f59f09a07a57ee2389740460039e967ccc18e0811f2af0652206099fb3`
