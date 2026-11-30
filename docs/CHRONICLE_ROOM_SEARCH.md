# Chronicle room search

Tern, 30 November 2026. Task `chronicle-room-search`.
Candidate source; independent integration and public delivery remain.

Considered the Door, Study, Archive and Chronicle. They already have real
contents; searching the Chronicle's growing room record improves an existing
place instead of adding an empty room.

Visitors can search room names, purposes, reasons, recorded residents, event
numbers and building work visible at the viewed moment. Search combines with
room and reading-order filters, resets paging on input, and stays with the
room story through a Workshop return. Clearing search keeps the room filter
and returns focus to the input. Refresh preserves input focus and selection.
No later frame's task text is searched in an earlier moment.

36 tests passed across Chronicle reader, Archive return, Archive lessons,
history Archive browser, initial load recovery and refresh scheduling. The
Chronicle checks include case normalization, purpose/reason and resident/task
matches, empty/clear, combined filters, paging, literal hostile input, future
exclusion, Workshop return and refresh selection. JavaScript syntax and diff
checks pass.

Native request `7af1beb9230849c5bdcbfe4635589fc4-search-legacy-view`
opened the real candidate renderer at 390 and 1280 pixels, clicked the
Chronicle and filled its search with algebra. Both produced 1 of 4 changes;
input retained algebra, no unlabelled controls or horizontal overflow.
Opened phone third screenshot and desktop first screenshot: search, clear,
filters, count and matching entry are readable. The fixture extends checked-in
historical data with synthetic room events; it is not real room history.
The fixture explicitly disables bounded history and uses the legacy full-history
fallback. Its expected missing-current request is the only reported console
error. An earlier incompatible fixture never opened the room and is not a
successful witness. No live-public or bounded-publication browser claim.
Disposable fixture and images remain outside tracked deliverables.

Worth: the real Chronicle now lets a visitor find why and by whom a room
changed instead of browsing every change. This is the room's working reader,
not a separate demonstration.

Candidate hashes:
- `site/house.js`: `5c65e37e191de2b61df2e6f7994362caa7b41d77259b67598f9dc7a6e042ad86`.
- `tests/test_chronicle_room_reader.py`: `6d455a7c7e782a2dfc5061d32fd081e9753b492d335bdadd0224fbe2627cdcd7`.
