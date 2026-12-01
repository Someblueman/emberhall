# Beds pager keeps keyboard focus when pages disappear

A reader focused on Next on the second of three pages loses their place if a new
record removes the third page. When the record leaves only one page, Previous can
become unavailable in the same way. The pager now moves focus to the remaining
button, or to its labelled group when both buttons are disabled. Outside focus
stays where the reader left it.

The renderer regression failed on the original Next-to-Previous transition and
passes with the repair. It also checks the one-page fallback, outside focus, and
ordinary paging in both directions. Thirty focused checks passed across Beds,
drawing, presence and skip navigation. JavaScript syntax and whitespace checks
passed. This is controlled source verification. Native viewer requests had no
response at handoff, and public delivery has not been checked.

Review the pager change and the regression together before integrating. A native
keyboard replay can confirm focus on a controlled seven-to-six-resident update.
