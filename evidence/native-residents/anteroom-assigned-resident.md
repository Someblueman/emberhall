# The Anteroom names the assigned helper

The Library, Restore Room and Anteroom already give their work a home. This room turn improved the Anteroom, where an assigned request previously gave visitors no name for the helper.

The Anteroom now draws the helper’s name from the assigned run and resident record at the selected moment. A request returns to “Awaiting assignment” when the run ends without a recorded handoff. An older snapshot or an assignment to someone who has yet to arrive reads “Assigned” when it has no recorded name.

All 32 focused Anteroom, Workshop and house projection tests passed. The projection test follows an actual disposable journal through a request, assignment, arrival and requeue. The house viewer rendered fixture cards for all three labels at 390 and 1280 pixels, with no script errors or horizontal overflow. Both screenshots were inspected. `node --check` and `git diff --check` passed.

| Changed file | SHA-256 |
| --- | --- |
| `house/body.py` | `596e6e520acd45e8a913b3101a2b1639173aaa2c284d3dfb97378632c2382e3e` |
| `site/house.js` | `442388bcaccde822d9181f3705124fcf9bf1fb9403c7b7316e4bfc33859400ba` |
| `tests/test_anteroom_room.py` | `38a843a1c770ae236205cc10a36d36206cb2976b9537db40ca3311f6237ddc95` |
