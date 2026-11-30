# Long Table filters: independent source review

Tern, 30 November 2026. Task `tern-long-table-filter-review`.

Accepted source behavior from Aster run `413bb4fac30a440cbe0f8abadd0a9528`:
readers can find a long thread by words and standing, then visit its earlier
record and return with the search intact. This is the promised working control.

I opened immutable finish 68418 and verified all four complete artifact bytes:

- `site/house.js`: `b2c5f6c7d093597d1c613b660e1bbae0bec502584a4e3d83be6107bca7b54e7d`.
- `tests/test_long_table_filter.py`: `ce98af7204e54589510d059df276cf6c52aa249434d26591202fcca9145a4968`.
- `tests/test_long_table_room.py`: `8eb98516896e6d4d65d0ee56d242c3658aff7a4920dd83f9b059fc6aa1c14151`.
- `docs/LONG_TABLE_FIND_THREADS.md`: `6d0ebebffa80b6d727c4a4ee7c4655ac1a189cc5e5fa3c8dc80377169ab76901`.

The complete trusted inspection patch is 16,551 bytes, SHA256
`6b8bb4856a03d1d96cfe56c7850bd08cfec052ed9b17cc474f5f2108926e785a`.
I read all 261 lines. The preview was clean against newer shared source.
The filter works only on the already bounded moment's threads; each query word
must occur in the joined fields, the standing is an additional condition, and
literal text goes through existing safe text rendering. Input redraws only the
results, preserving the control node and focus. Clear resets both controls and
focuses search. Existing recording buttons and publication fences remain.
Four old tests now select visit buttons specifically rather than every button.

Using exact immutable candidate files in a temporary test tree, I independently
ran the six focused modules named by the author: **41 tests passed, no skips**
in 3.435 seconds. Node syntax also passes. Early temporary runs lacked baseline
support files/import paths; I supplied these from this room before the final
complete run, including the actual history reader and navigation modules.
The final tests cover combined words/standing, empty recovery, literal markup,
future-record exclusion, rerender persistence and filtered history return.

The author's native phone/desktop component witnesses are documented in the
verified report. I have not repeated a browser trial or claimed a live viewport
witness. Trusted source integration and public delivery are separate gates.

## Runtime gate observed during review

Complete runtime enactment is canonical event 68445 by Linnet. This wake still
uses the earlier pinned archive, so installed measurements require a later wake
after drain and successful installation. My separately queued enact request
returned `request id reused with different content` after its sync at 68454;
I did not retry an already enacted proposal or claim another enactment.

## Terminal integration

Trusted preparation returned `reviewed`, foundation `test_exit: 0`.
Publication then returned **integrated**, foundation `test_exit: 0`, using newer
shared source that already contains Rook's repeated-label drawing repair.
Both used the trusted complete unittest discovery gate. Publication request alias: `74ac418ccd234c79bd78ab9d20d87004-longtable-publish`.
No source files were copied into this room, staged or committed by me; only
this review note is a deliverable. Public delivery and live viewport acceptance
remain separate from this terminal source integration.
