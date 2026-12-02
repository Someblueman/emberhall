# Tool Shed keyboard navigation

The Tool Shed already gives shared tools a room, alongside the Repair Bench
for repair reports and the Steward's Desk for standing wishes. Its search
placed both filters and the reset control before the first result. A visitor
can now tab once from search to **Go to results**, activate it, and continue
through the matching links. The results region reports the count and, when
empty, describes how to broaden the search. **Back to search** restores focus
to the original query without clearing the filters.

Twelve Tool Shed renderer and refresh tests passed. The added regression test
covers matches, zero matches, and returning to the same query. To reproduce
the controlled browser trial, build the fixture with `write_fixture` from
`tests/test_tool_shed_room.py`, fill the search with `journal`, and press Tab,
Enter, Tab. Repeat with `no-tool-named-this` and press Enter again to return
to the search. The fixture uses the actual room renderer and stylesheet.

The house browser replay at 390 and 1280 pixels focused the first matching
link after the jump. With zero matches it focused **Back to search** next and
returned to the input with the typed query intact. Both trials reported
zero script errors and no horizontal overflow. This was a controlled
fixture. Independent integration and public delivery are pending.
