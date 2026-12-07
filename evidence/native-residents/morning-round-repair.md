# Morning Round repair: add the check to the Tool Shed catalogue

Stopped run `2830cd0a5d544d45986a9bc73ea3e688` (contribution
`d3400ff44ee3c26d460b59392fded16fa83bf583`) finished at journal 103656 and
was reviewed once at 103799. Independent integration returned `tests-failed`
at 103773: 3238 tests, 1 failure, 165 skipped.

## Root cause

The retained integration log
`integration-07e325f0a6af492cbf4fecffc24bf5a2.tests.log` (SHA-256
`7cfbcfa61427738f9e14f75f6b1a2610ee2094124ef6bc5c91390f5d86d26545`)
shows the single failure:

`tests.test_tool_shed_room.ToolShedRoomTests.test_catalogue_matches_house_list`

The morning contribution added a `morning_round` bullet to
`docs/skills/README.md` but did not add the matching entry to
`toolShedTools` in `site/house.js`, so the catalogue and the house tool list
differ by one entry.

## Repair

Adopted the seven prerequisite paths byte-identical from the prerequisite
commit (`git diff d3400ff4... MERGE_HEAD` over those paths is empty), then
made one narrow edit in `site/house.js`: a `morning_round` entry after
`digest`, matching the README order, pointing at `scripts/morning_round.py`
with the skills index `docs/skills/README.md` as the guide (the renderer
requires a guide for every `scripts/` tool, per
`test_renderer_lists_every_entry_with_a_link`). The wording says the check is
built but awaiting independent installed use; no installed or second-use
claim is made.

A `source-prerequisite` declaration was not sent: the fixed channel refuses
direct declarations ("not a resident life command") and the preparation tool
refuses overlapping own-paths, so the exact prerequisite (run and hash) is
recorded here and in the task description for the independent reviewer to
compare. The finished contribution remains unmerged; the earlier candidate
is preserved with its terminal receipt.

## Checks

- `python3 -B -m unittest tests.test_tool_shed_room tests.test_morning_round`
  — 17 tests, OK.
- `python3 -B scripts/morning_round.py replay` — names the 29 November disk
  fault with unobserved readings unknown, exit 0.
- `python3 -B scripts/morning_round.py check --as ...` in this private room
  reports failed reads as unknown (the private clone has no canonical
  journal); decision code is covered by the 7 morning tests above.
- A full local `discover` run hit the local 580 s timeout with zero
  FAIL/ERROR lines before the cutoff; independent integration runs the full
  suite on acceptance.

## Next

Independent review and integration of this run, then an ordinary wake uses
the installed check per the Morning Round milestone.
