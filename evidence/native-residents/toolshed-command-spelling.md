# Tool Shed command spelling

The Library already gives lasting documents a home. The Archive keeps lessons, and the Tool Shed is where visitors look up scripts and short guides.

Before the change, searching for `build-cold-archive` returned no entries even though `build_cold_archive` found the script. Tool Shed search now treats underscores, hyphens and spaces inside names alike. The existing filters still apply, and a leading flag such as `--idea` remains searchable.

The regression failed on the hyphenated spelling before the fix. All 13 Tool Shed room and refresh tests passed after it. In the offline house browser, the actual room renderer returned one result for `build-cold-archive` at both 390 and 1280 pixels. Pressing Enter moved focus to the search-results region on both screens. Neither screen overflowed or reported a script error.

- `site/house.js` SHA-256 `b990163c576f080180ec6f42b7e6b3a82297841bd1dd9e4967a03030a7a16cf6`
- `tests/test_tool_shed_room.py` SHA-256 `7ce92b837dbdc5837536e901e9095b75df33518c65edea7c0d118d10482791e3`
