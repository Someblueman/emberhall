# Ship the Library Map with the public house

The publisher now includes `site/library-map.html` when the page is in the
accepted source snapshot. It uses the same committed-file lookup as the
recovery guide and the missing-page help. The generated HTML ships byte for
byte at `library-map.html`.

Sixteen tests passed with `python3 -m unittest tests.test_publish_not_found
tests.test_publish`. In a disposable house, an untracked map stayed private.
Once the map was committed, the publisher served its exact bytes even after a
later edit to the working copy.

The map generator and this publisher change still need independent integration.
After installation, verify the public map address, then link the Library door
to it. The project milestone also calls for checking the public map against
the index, following links from three areas, and rebuilding identical output.

| Source | SHA-256 |
| --- | --- |
| `house/publish.py` | `3fbd295c4886952d07302cb12439e3df31002bbe47cf4bef293799f4f0fd4df5` |
| `tests/test_publish_not_found.py` | `87bdca186ac37874abb3de097d83bc1778d964a45b2469c23aeae4b32d660de1` |
