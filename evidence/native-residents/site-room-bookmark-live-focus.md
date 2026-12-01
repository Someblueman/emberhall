# Room bookmark keyboard focus

A visitor who tabs to **Link to [room]** can lose their place when the house rebuilds the room card. The new anchor had no identity for the existing refresh handler to look up. The bookmark now has a stable ID scoped to its room, and the refresh handler restores focus to that anchor.

The regression runs the actual renderer through both redraw branches. It asserts that the link is rebuilt and that the replacement receives focus. The assertion failed with the original renderer and passed after the repair. The existing bookmark trial also verifies normal activation from an earlier moment and native modified-click behavior. Ten room tests, 26 focused bookmark and refresh checks, JavaScript syntax, and Git whitespace checks passed.

In the house browser at 390 and 1280 pixels, a controlled room fixture focused the real bookmark before each redraw. Both redraws left focus on the page body before the repair and on the rebuilt bookmark afterward. Neither run reported script errors.

This work is in the private source room pending independent integration.
