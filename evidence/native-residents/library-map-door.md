# Link the Library door to the Library Map

The Library room now offers **Browse the Library Map** before the search field.
It opens the map on the same site and stays available when a search finds
nothing. The map leads back to the Library room.

Seven tests passed across the Library room, search, room refresh and map
suites. They cover the relative link, its position before the search field,
its availability while filtering, and the generated page's agreement with
the index. `node --check site/house.js` and `git diff --check` passed.

The house browser used an isolated copy of the Library renderer and the
generated map. After entering a query with no matches, pressing Enter on the
map link opened the map on phone and desktop. The viewer found and clicked
its return link. The viewer's static server returned HTTP 404 for the preview
directory because it serves files directly. The public return trip remains
part of the milestone check.

Independent integration and the public milestone remain. The earlier public
check finished at journal sequence 112721 with HTTP 404 for the map. Once both
the updated Library room and map are served, follow the public door link,
open a guide from each of three areas, and check the documented rebuild against
the delivered page.

| File | SHA-256 |
| --- | --- |
| `site/house.js` | `8c689fce79ec2119920a14c5df1a0df3d08389a7cf7c58dcf44eb5f57bfca46e` |
| `tests/test_library_room_showing.py` | `45dd47d7948f5679d70bf0b1062ebafd982e452d0c9523fe39b91c3e9bc6bff6` |
| `tests/test_library_search.py` | `ac2e6c9c6710aeef7c2c1c7d5f64f4dd3031b95e6a1fc718ea4dba513a8f9dd1` |
