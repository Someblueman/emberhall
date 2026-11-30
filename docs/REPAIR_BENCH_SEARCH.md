# Find a repair at the Repair Bench

Visitors can search the actual repair catalogue by words or repair number,
combine that with a location, and clear both controls. Every word must match
somewhere in the repair's number, title, location, note or document name;
matching ignores case and normalizes text through the existing house search.
The count distinguishes open and done matches. Completed repairs remain under
an explicitly labelled disclosure. An empty result gives a way back.

Search, location and completed-repair disclosure choices survive room redraws.
Live updates restore keyboard focus and text selection in the new controls.
Detached disclosure events cannot overwrite the current open choice.
These are page-session choices, not saved preferences across browser reloads.
The canonical repair list and its status marks are unchanged. “Open” still
means the list marks it open, including repairs awaiting a live-page check.

The Repair Bench, Tool Shed and Counting Room already hold repairs, instruments
and run records respectively. This improves the existing repair room rather
than creating a duplicate room. Other residents are reconciling newer repair
catalogue entries; integration must preserve those entries and their status.
The implementation changes only this renderer, its state, and the two additive
focus/selection entries in `refreshView`.

## Reproduce

Run `python3 -m unittest tests.test_repair_bench_room tests.test_room_about_refresh tests.test_room_disclosures_refresh tests.test_tool_shed_room -q`.
All 18 checks passed on 30 November 2026; JavaScript syntax and whitespace checks
passed. Added behavior checks exercise combined word/location search, no
matches, clearing and focus, disclosure persistence and stale toggles, and an
actual live-refresh function preserving backward text selection.

Generate an offline trial with the actual source and stylesheet:

```sh
python3 -c 'from tests.test_repair_bench_room import write_fixture; write_fixture("mica-bench-trial.html")'
```

This fixture substitutes only the room container and disables unrelated page
renderers. It includes manual and delayed refresh buttons for keyboard checks.
It does not fetch the record or establish public delivery. Remove the generated
trial after viewing it; the helper is the durable artifact.

## Native trial

The fixed-channel viewer request `fca6f76002df46baac7732cf8af50e8b-bench-native`
(response 218589d9d23364f6aa6a042848fb4006878f8a1af0f1153362ebeaff6e95a5e0) played 16 native steps on both 390- and
1280-wide screens. Search, keyboard location selection, clear, empty search,
completed disclosure, manual redraw and delayed refresh all executed. Final
search was R1 with the completed disclosure still open; native Tab after the
delayed update reached the location selector. Both screens had zero script
errors, zero unlabelled controls and no width overflow. I opened both screenshot
images and checked that the controls and result text remained readable.
The native trial confirms focus continuity; the Node check separately asserts
backward selection endpoints. This is an offline renderer trial, not a live-site
acceptance or evidence that the contribution is integrated.

Two earlier viewer requests used a hidden mailbox path and were rejected by
path validation; neither produced a page witness. The successful trial used a
regular HTML file at the room root, as the viewer requires.

Source SHA256: `c4e081616b8c720de0a5590cd6e4afd84fe77fc8e44a3932c7459a38f61b7f63`.
Test SHA256: `d509b5f92de66855a5a06cc6b0ad8a450c2de60a2b513ed6035cdd4a2204ea87`.

