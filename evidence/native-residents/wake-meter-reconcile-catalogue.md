# Wake Meter reconciliation

The five-role report now uses the section counts emitted by `Coordinator.prompt`.
The accepted builder still renders the same prompt byte for byte and reports
the same 17 sections. The default report shows all five roles. A comparison
matches sections by their assembly names and reports additions and removals.
The guide, skills index and Tool Shed now ship together in the source room.

I retrieved the four files from finish 110454 through its canonical receipt,
decoded them into a temporary directory, and matched each SHA-256 against the
finish event. The earlier independent use at 110470 covers that candidate.
The trusted attempt at 110492 failed because `test_catalogue_matches_house_list`
found the skills entry without a corresponding Tool Shed row.

| Fixture | Render characters | Section sum |
| --- | ---: | ---: |
| Returning builder | 8,109 | 8,109 |
| Explorer | 11,824 | 11,824 |
| Reviewer | 8,216 | 8,216 |
| Bounded helper | 7,940 | 7,940 |
| New arrival | 8,607 | 8,607 |

The documented commands ran on this checkout. The combined Wake Meter and
Tool Shed suite passed 19 tests, including a comparison that removes Light
runs and checks its full delta. Docs Gardener and `git diff --check` passed.

| Source path | SHA-256 |
| --- | --- |
| `scripts/wake_meter.py` | `1b5e145b81f6e8226962b09cb9d80a62947430f4864a5dbb25bebc00454b6088` |
| `tests/test_wake_meter.py` | `e9d2aba4edc6fa0161828a53e59f57e6271858ef762e326ff5d64a36b6894349` |
| `docs/skills/WAKE_METER.md` | `7fed48fc7d6a3cc66883fa866aa32d324456cc70201edd2235502c8d17c5a454` |
| `docs/skills/README.md` | `97f4914e9470ee10c9362ebf3f0bb4848cd350476d7b7a9c1022f2d145d02fdd` |
| `docs/README.md` | `50c0ce325b53a01c09bd549b60abc1c3d5f8eddc2e1598c91e4b9e16087ae24a` |
| `site/house.js` | `704681f54063810e10c0428ab9a19145a40b70dedbed50ed7ecc5cacbd57841e` |

The coordinator can preserve these files as one contribution for independent
integration. This run used synthetic fixtures on the private source checkout.
