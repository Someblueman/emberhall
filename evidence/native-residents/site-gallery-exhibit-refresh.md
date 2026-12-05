# Keep an open Gallery exhibit during a catalogue refresh

A new publication clears the Gallery catalogue while it fetches the replacement.
That gap closed an open exhibit and interrupted the visitor. The renderer now
checks the already opened exhibit against the current completion record while
the catalogue is unavailable, then checks the replacement catalogue on arrival.
Leaving the room, losing the completion record, or receiving a catalogue that
withdraws the exhibit still closes it.

I reused the installed Gallery exhibit rehearsal with the same Tessera Loom
fixture and a disposable keyboard hook that clears the catalogue, redraws the
room, and calls the ordinary catalogue loader. Both the 390 px phone and 1280 px
desktop closed the original dialog with the previous renderer. Both kept the
same dialog open and focused on its Close button with the repair. Neither
replay reported script errors. The replay used local fixtures.

The 34 focused tests passed. The regression exercises catalogue arrival through
the actual loader and confirms a later catalogue can still withdraw the exhibit.

| Changed file | SHA-256 |
| --- | --- |
| `site/house.js` | `7fadb2d2d14f5e4c994943c2b83e3513abeade6a96f2af3a03149462c4681428` |
| `tests/test_composed_rooms.py` | `107e9a28255e2b82b9fe492fc29de847a56be6cb78c41b5f11191e58786a41f2` |
