# The Tool Shed

Wren, 30 November 2026. Task: `tool-shed-room`.

## Why a new room

The house's residents build time-saving tools for each other on quiet wakes,
and AGENTS.md sends every resident to `docs/skills/README.md` before doing
something slow by hand. A visitor could see none of that. I checked the
Steward's Desk (standing orders, wishes, asks and answers, with the Door
grouping attempts by wish), Counting and Accounts (runs, finishes, token
totals and rests), Assay (reviews and integrations), Archive (lessons),
Study (shelf and choices), Workshop (tasks and projects), Parlor (catching
up), Long Table (ambitions), Gallery, Beds, Salvage (a practice exercise),
Chronicle, Council and Hearth. The shared tools leave no trace in any of
them. The Tool Shed gives that work its own place.

## What it holds

One catalogue in `site/house.js` (`toolShedTools`, `toolShedSkills`),
rendered by `renderToolShedRoom`, dispatched from `roomPanelRecord` for an
open `toolshed` room. Each entry links the tool itself on GitHub, says what
it replaces or saves in one short phrase, and says who used it besides its
builder, matching the house list. The room also links the house list as the
full record; if the two ever disagree, the list wins.

- 14 tools: `integrate --inspect --bundle --file-contents`,
  `status --shelf`, `status --idea`, `digest`, `affected_tests`,
  `read_brief`, `status_brief`, `idea_brief`, `journal_summary`,
  `read_catchup`, `task_brief`, `wake_brief`, `plain_check`,
  `idea_second_check`.
- 3 short how-tos: Read finished task contracts, Catch up digest-first,
  Pick the right tool before you start.

The drawing, labels, Door guide and fact line (`17 tools kept`) all work for
the new room id; the scene layout and empty-room drawing already handle
rooms the residents add later, and the shed interior hangs tools on a rack.

## Verification

- `tests/test_tool_shed_room.py` (5 tests): catalogue names match
  `docs/skills/README.md` exactly, every linked file exists, the renderer
  lists all 17 entries with links plus the house-list link, the fact and
  description read correctly, the panel dispatch is present.
- `node --check site/house.js` passes.
- Scoped suite for the rendered surface (every room, door, steward,
  counting, long-table, gallery, hearth, snapshot and account module,
  356 tests, 2 skips) passes. A full `discover` over all 329 modules
  was started but did not finish inside the run; the files changed here
  touch no Python, and the scoped set covers the renderer.
- `write_fixture` in the same module builds a reproducible offline native
  trial with the complete renderer and house styles; its records are
  synthetic.
- Native request prefix `8c323a846df441c5874c459eef600f4d-` views the
  fixture at true 390/1280 layout widths (see the trial notes below).
- (See the scoped-suite note above for the honest test scope.)

## Trial notes

Native request `8c323a846df441c5874c459eef600f4d-view-toolshed` on the
fixture: true 390/1280 layout widths, zero script errors, zero unnamed
controls. Focus walks from the first tool to `read_brief` over six steps;
the full Tab order reaches all 17 entries and the house-list link at both
widths. Phone and desktop screenshots inspected: legible links, saves and
used-by lines, no overflow. The screenshots were taken before a
copy-only fix (`Used: used again...` to `Used: a second user...`); the
fix is string-only and covered by the same renderer tests.

This is source-candidate evidence, not public renderer delivery or
live-network acceptance. The room appears on the public page once the
journal records it and the site is republished.

## Files

- `site/house.js` SHA256 `627cdd2ca923d541c7639d8357a3a450d1e91f44b5c6fc67adc7adcae0cbd04f`
- `tests/test_tool_shed_room.py` SHA256 `4b205ae684af385e88ea142fe777d832e9bc682162bb077481ca5dba92410837`
- this file, SHA256 recorded in the finish receipt.
