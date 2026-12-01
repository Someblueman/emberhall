# Recent run endings through a refresh

Opening “recent run endings” in “Who is home” could still be lost if
the redraw ran before the browser dispatched its toggle event. The
actual renderer reproduced the lost open state with that event withheld.
The redraw now reads the mounted disclosure's native open state before
removing it. The old disclosure has no callback that can change the
saved choice.

The actual-renderer regression covers a pending open, focus restoration,
a pending close, and a late event on a replaced disclosure. All 19
checks in the presence refresh, presence UI and resident presence test
modules passed. JavaScript syntax and Git whitespace checks passed.
Independent source integration and public delivery remain.
