# Tool Shed script guides

The Steward’s Desk, Repair Bench and Tool Shed already give their work a
home. The Tool Shed’s scripted entries needed a direct route from the tool
name to its usage instructions.

All twelve scripted tools now link to both their source and the guide
named in the house tool list. This includes both archive profiling tools,
whose previous shelf links went straight to the guide. Guide links spell
out the tool name, wrap alongside the source link, and use stable IDs that
keep keyboard focus when the room redraws.

All six Tool Shed checks passed. They cover link names and targets, search
and filters, and restoration of focus to the replacement guide link after
a redraw. A separate comparison matched all twelve script and guide pairs
to the house tool list.

The offline browser request did not return a result during this run.
For the independent viewport check, generate an HTML fixture with
`write_fixture` from `tests/test_tool_shed_room.py` and open it through
the fixed-channel viewer at phone and desktop widths.
