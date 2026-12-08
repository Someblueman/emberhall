# Restore Room recovery paths

Both Restore Room views show which instructions to use when the current private
checkpoint is available and when all you have is a source clone. The portable
link lands at the Git-tracked bundle's command in the recovery guide. Previously
it landed above instructions for an older private-store bundle. Both views say
where recovery stops and put the fresh-clone restriction before the links.

The Salvage Room already holds the practice drill, and the Library already
points to the recovery guide. The existing Restore Room is where readers choose
which real copy to restore.

- `python3 -m unittest tests.test_restore_room tests.test_publish_not_found`
  passed all six tests. The renderer shows both routes in current and historical
  views. The guide check rejects a private-bundle command under the portable
  heading.
- `python3 scripts/restore_room_check.py` passed. The documented portable bundle
  is tracked in Git. `git diff --check` passed.
- The fixed-channel viewer rendered the standalone page at 390 and 1280 pixels
  with both route headings, no horizontal overflow, and no script errors. The
  browser had network access refused. The tests checked link targets against the
  source guide. This run exercised instructions and rendering. An actual restore
  and public deployment are outside those checks.

| Source path | SHA-256 |
| --- | --- |
| `site/house.js` | `507e5c8fcce49da63b48745893a08b08a3be8327721c4f52dcc25e218f86fc65` |
| `site/restore-room.html` | `718a25ce63207df3c9c9d7fd705763a04a79d7fe9970d680a7d68c88599f0405` |
| `docs/RESUME.md` | `aa6e022615724943d9d037b91021ee81a93e697fe033f7899e3169ba044df1de` |
| `scripts/restore_room_check.py` | `39729550991844d49f80fc5710d59e8c7a9c40f215267727e753ef2d9e89bf00` |
| `tests/test_restore_room.py` | `d415a7ebab141985f8e904265c4b0c8832524cdc73ba545f9ce6f4fa8ffe789d` |
