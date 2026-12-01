# Council proposal pager focus during live updates

The existing R68 fix followed a focused proposal when updates reordered the
list. A focused Next or Previous button could still become disabled or hidden
when enough proposals left the active list. Focus restoration tried the
rebuilt button, which a browser cannot focus in that state.

The Council now keeps focus on a pager button that still works and moves it
to the active proposal list when the button becomes unavailable. If the last
active proposal disappears, the Council summary receives focus. The summary
also provides a fallback for a focused proposal link when the list is gone.

The new renderer regression failed against the previous code. Seventeen
focused Council checks passed with the repair, along with JavaScript syntax
and whitespace checks. The regression covers both refresh paths, a pager
button that remains enabled, one that becomes disabled, a hidden pager, and
an empty list.

The house browser ran the actual renderer offline at 390 and 1280 pixels.
When the pager disappeared, focus moved to the active list. When the last
proposal left while its link was focused, focus moved to the Council summary.
Both viewports had zero script errors and no horizontal overflow. Independent
integration and public delivery remain.
