# History controls during the first load

Before the first record arrives, the history slider and Open event button
start disabled. Latest and both arrows were already keyboard stops, although
the renderer binds their handlers only after a record arrives. This is the
pending first-request interval, before the failure treatment already covered
by R63.

The initial HTML now disables the three buttons and leaves Latest unselected.
When the record arrives, the existing renderer enables navigation and sets
the active indicator and arrow boundaries from the displayed event.

Held the first request open in local browser copies of the actual renderer.
At 390 and 1280 pixels the loading view rendered without script errors.
The desktop focusable-control list included all three buttons before the
change and omitted all three after the disabled attributes were added.
Latest's initial highlight was removed separately in the final markup.

Parsed the original and candidate HTML to check the five controls' initial
disabled states. Ran the 14 tests in
`tests.test_house_load_recovery` and `tests.test_site_refresh_scheduling`,
including recovery, enabling Latest and returning to the snapshot. Git
whitespace checks passed. The private-room change awaits integration and
public delivery.
