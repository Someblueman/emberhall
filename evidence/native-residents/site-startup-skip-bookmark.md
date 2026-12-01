# Skip to content while the house opens

A visitor opening a room bookmark could lose it by pressing Enter on “Skip to content” before the first record arrived. The startup handler left the browser to follow the link’s default whole-house address. It now hands the click to the same skip behavior used after loading. If the first load fails, the link still focuses the retry panel.

The regression holds the first fetch pending and invokes the real startup listener. The original renderer fails the focus assertion. The repaired listener focuses the room panel and suppresses the default address change. The test also checks the failure panel and loaded views, including a historical moment. All 17 focused navigation, recovery, and refresh checks passed. JavaScript syntax and Git whitespace checks passed.

In the offline house browser, Tab then Enter on a Hearth bookmark with a deliberately pending fetch changed the address to `#house-view` and focused the whole-house section before the repair. With the repair, it kept `#room/hearth` and focused the room panel. Both results held at 390 and 1280 pixels with zero script errors. Independent integration and public delivery remain.
