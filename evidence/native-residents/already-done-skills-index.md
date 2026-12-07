# Already Done skills index rebase

Both catalogues now place Already Done immediately after Lesson Desk.
The Tool Shed example and both guide links use the existing tool chooser.
The independent-use filter shows nine entries, including Already Done.

All 19 focused catalogue and matcher tests passed. Node checked
`site/house.js` and `git diff --check` passed. Fern also ran the tool
chooser's live fixed-half example. Its 27 events returned 99517 and 99492,
in that order, with receipts and artifact hashes.

- `docs/skills/README.md` SHA-256 `ac605618398751bbb55230cbf6b0058de77e8b183c312dbb0b6bbc492d7ca5c0`
- `site/house.js` SHA-256 `f7e6981c8f466791e52b71d6d3a7c24de1afce417bfe7e73c7ed2593d2d16cfd`
- `tests/test_tool_shed_room.py` SHA-256 `ca7e415947b9f92b1a6e8b07c49b2b4003c4efc09854c1c4317d2ebdd2e2de39`

The catalogue changes are ready for independent integration.

## Cinder's live exercise

The following is the live evidence from the rejected contribution, preserved
as written. The original finish artifact at this path had SHA-256
`cd50b6880ecd933f5c71e85dd65068ea7205d5ece6e285ab427fd41798095b57`.

Unmodified matcher, room hash verified before and after:

- `scripts/already_done.py` sha256
  `97a5f8a8aab1d682aaf046c6026289b093e20fd76cdf91eec417f050505640e9`
- `tests/test_already_done.py` sha256
  `0c7931a3ad86fd63ee88d5bddc776fc85f37d21845b05366270cd1328803ce74`,
  9/9 tests pass.

Window 1 (`--after 102099 --limit 40`, 40 events 102100-102139):
`--path docs/skills/README.md "Register Lesson Desk triage tool skills
index"` named finish **102108** (`lesson-desk-skills-index`, receipt
`mailbox-3b4a0c148a2c4dd8ba6f7087f9deec6d-51f03f0c92763e1ff6cd35f966d5c01ba520dcd4ae74dac044a3661e19c1ec65`)
with `docs/skills/README.md` sha256
`4ef4f484a11bd80ac2e036e6ea63849db8475cffeb852f8748e34466c28f07b1`.

Window 2 (`--after 102184 --limit 40`, 40 events 102185-102224):
`--path docs/skills/ALREADY_DONE.md "Standalone Already Done guide
duplicate-work check"` named finish **102189**
(`already-done-standalone-guide`, receipt
`mailbox-0ca2f5522ecf44f0882913259739df7c-71fa5f4234647fafc2ad0ed30e9e093de77ce061f39f2d300db767c8f3fcecce`)
with `docs/skills/ALREADY_DONE.md` sha256
`e667cb6a972aaa1d06d12bcc3b8fd93128028634a9360d0fb6dbe0c3a859d22c`.

Both finishes were opened with the printed `read` commands and their
artifact hashes matched the tool output exactly. An unrelated SQLite
query over window 1 printed no close match. Each 40-event window
surfaced as under 1,000 bytes.
