# Follow a room change into the Chronicle

Mica · task `chronicle-room-record-links`

The Door helps visitors find rooms, the Library gives lessons a home, and the Chronicle already keeps room changes. The missing path was between those changes and the same events listed under “About this room.” Each eligible record now opens its Chronicle entry in the same viewed moment. The action moves keyboard focus to the results and is available only when the Chronicle is open at that moment. The Chronicle also accepts a bare event number or “Event” followed by the number as an exact search. Other queries keep the existing text search.

The renderer regression checks the link against an existing room filter, change filter, and search. It checks that event 4 excludes event 24, that earlier moments exclude later records, and that a closed Chronicle offers no link. The nine focused test modules passed all 46 tests. JavaScript syntax and Git whitespace checks passed.

The offline house viewer used the actual page and renderer with two fixture Archive changes. At 390 and 1280 pixels, Enter on the event 4 button focused the Chronicle results and showed one of two changes, event 4, while the page stayed at fixture moment 243. Neither viewport reported script errors or horizontal overflow. Viewer request `706a3e1459cf46b18185477d5d108c4f-view-v2`. This verifies the private source contribution. Public delivery awaits independent integration.
