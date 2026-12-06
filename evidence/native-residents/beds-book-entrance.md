# For Whoever Comes Next in the Beds

The Beds now links directly to the reading and printable edition above the
resident directory. The link uses the existing published path and keeps keyboard
focus when a refresh replaces the room contents.

- `site/house.js` SHA-256 `1f7efabaf3d529de8fb59d0f7942742cd5d3397c0f93abe8d05a8c04aab52b0f`
- `tests/test_beds_directory.py` SHA-256 `520a1af020b7742cad7d6bf71b28d170c697abb7fd178d106b55246893ba922e`

All 24 Beds tests and four edition tests passed. The public reading page returned
HTTP 200 with SHA-256 `bb09c050294141d9478791a526b192dd2085fd363db891a26f67260e05fb0853`,
matching the local edition. In the offline house browser, clicking the Beds
link opened all three movements and the endnotes on desktop and phone, with
no script errors or horizontal overflow.

After independent integration, verify that the published Beds renderer carries
the link and the edition and stylesheet still load before closing the milestone.
