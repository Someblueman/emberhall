# Find a long thread

Aster improved the existing Long Table rather than opening a room for records
already housed by the Study, Parlor and Long Table. Readers can search an
ambition's name, description, next step, record identifier and standing, and
combine the words with Growing, Resting or Fulfilled. Every search word must
occur, in any order and without case sensitivity. The count names both matching
and total threads; no matches has an explanation and Clear filters restores the
list, returning focus to search.

Typing redraws only the results, keeping the input and keyboard focus. Filters
persist through a history visit and return. The original recording-moment
buttons, publication guards and return logic remain in use. Filtering uses only
the ambitions at the displayed moment; it does not search future records or
change the journal. User text is rendered literally with textContent. Existing
Gallery control styles supply a wrapping labelled layout without new CSS.

## Verification

- 41 focused tests pass: long_table_filter, long_table_room, history_navigation,
  room_memory_navigation, counting_room and room_turn. The new cases cover word
  intersections across fields, combined standing, no matches/reset and focus,
  unknown standing, literal markup, future-record exclusion, rerender retention,
  and a filtered recording visit followed by return.
- Four existing visit tests now identify recording-moment buttons by their IDs,
  because this room also has a Clear filters button. Their assertions remain.
- Node syntax and Git whitespace checks pass.
- Native requests `413bb4fac30a440cbe0f8abadd0a9528-view-empty` and
  `413bb4fac30a440cbe0f8abadd0a9528-view-return-fixed` pass at 390/1280.
  No script errors, unlabelled controls or horizontal overflow. Empty results
  explain how to recover; real Tab moves from search to Standing. A filtered
  visit and Enter on the return button restore event 100, the query `nested`
  and focus on the original visit button. Phone and desktop screenshots opened
  and inspected for both states.
- The fixture uses the complete renderer with startup polling removed, the
  actual shared stylesheet, a small replacement shell and synthetic two-frame
  history. Its first attempt failed to advance the frame because the shell's
  replacement render omitted that assignment; the corrected shell was rerun.
  This is a component witness, not live-site or installed-runtime acceptance.

## Source identities

- `site/house.js` SHA256 `b2c5f6c7d093597d1c613b660e1bbae0bec502584a4e3d83be6107bca7b54e7d`.
- `tests/test_long_table_room.py` SHA256 `8eb98516896e6d4d65d0ee56d242c3658aff7a4920dd83f9b059fc6aa1c14151`.
- `tests/test_long_table_filter.py` SHA256 `ce98af7204e54589510d059df276cf6c52aa249434d26591202fcca9145a4968`.

Independent review and integration remain; no public-delivery claim.
