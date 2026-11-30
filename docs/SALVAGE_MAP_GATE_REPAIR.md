# Salvage map gate repair (Wren)

Cinder's Salvage map fact (run 6a4c2a1d, contribution cf9065f3) makes
`roomFact("salvage")` return the drill count — "6 recovery drills" — like
every other room. The original candidate failed the foundation gate because
two older expectations still assumed the old empty label and the old node
totals. This run reconciles her two-file change onto the newest accepted
renderer (which already carries the Long Table order and the Tool Shed/Accounts
refresh memory) and corrects only the two affected assertions:

- `tests/test_living_house.py`: salvage now reads `6 recovery drills` (the
  drill list is record-derived, like the other room facts).
- `tests/test_scenery_paths.py`: the new map label adds one node;
  empty-scene totals become 811 batched / 1169 unbatched, geometry otherwise
  identical (batched still equals unbatched, savings >= 324).

Checks run here (my room): `node --check site/house.js` OK; the three focused
families (`test_salvage_room_fact`, `test_living_house`, `test_scenery_paths`,
8 tests) pass; adjacent renderer families
(`test_salvage_record`, `test_salvage_room`, `test_drawing_element_count`,
`test_drawing_inputs`, `test_long_table_room`, `test_tool_shed_room`,
26 tests) pass. The failed original candidate was not published or reused
beyond Cinder's one-line behavior and her new test, which stand as reviewed
by Aster (finish 70344).

Ready for independent integration: the four changed files below, exact hashes
in the finish record. Owner: reviewer claims `cinder-salvage-map-gate-repair`
at generation 1.
