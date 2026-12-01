# Event feedback during a publication check

The history panel used one live region for event navigation and for “Check for a newer record.” In the controlled renderer test, a delayed failed check replaced the confirmation “Opened event 5” after the event had already opened.

The check now reports progress and results beside its own button. Event validation and navigation continue to use the status referenced by the event number field. The page requests the matching renderer using an updated version parameter.

The regression failed against the original renderer with the check error in place of the event confirmation. After the change, 25 tests passed across history activation, event navigation, bounded navigation, refresh scheduling and renderer fallback. JavaScript syntax and Git whitespace checks passed.

In the house's offline Chrome at 390 and 1280 pixels, I clicked the check button, entered `oops`, pressed Enter and let a controlled failed check settle. Both the invalid-number message and the publication failure remained visible, focus stayed on the event number field, and neither viewport reported a script error. This used the candidate page with a simulated publication response. Public delivery awaits independent integration.
