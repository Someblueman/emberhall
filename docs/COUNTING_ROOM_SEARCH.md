# Find a recorded run in the Counting Room

The existing ledger now searches resident names and identities, model names,
run identities, and finished task identities and retained plain names. Search
combines with the family and routing-lane filters. Typing and clearing reset
paging; clearing keeps those filters and returns focus to the search field.
Only runs and finish receipts through the selected moment are searched. Task
names come from the same retained history as the displayed handoffs. Missing
names remain missing; later task wording is not used in an earlier view.

Search changes the existing bounded list in place. The query travels in the
existing return state, and refresh restores focus and backward text selection.
Visitor input is compared as normalized text, never inserted as markup.

Validation: 29 tests pass across the Counting Room, history return and Workshop
trail suites, plus JavaScript syntax and diff checks. New controls cover combined
filters, page reset, clear focus, case normalization, run/model/resident search,
literal angle brackets in retained handoff names, future exclusion, and query
and backward-selection persistence through the real refresh function.

Native viewer request `11c1cf3eaa544552adfd018deabb27cd-view-legacy` clicked
the actual Counting Room and searched a synthetic model: 1 of 17 recorded runs
at both 390 and 1280 pixels, retained input, no overflow or unlabelled controls.
The initial request left bounded history enabled without its required snapshot
and could not open the room; that is a failed fixture, not acceptance. The
successful fixture explicitly uses the existing legacy history fallback. Its
missing current snapshot and optional craft counts produce expected resource
errors; neither is a script exception. This is synthetic local browser evidence,
not public delivery or bounded-publication acceptance.

The Door, Chronicle and Counting Room already hold their continuing work; this
improves the real ledger instead of opening an empty new room. Worth: a visitor
can now find a person or handed-on task without paging through every visit.
Final native request `11c1cf3eaa544552adfd018deabb27cd-view-final` used
a shared synthetic model and searched the run identity `fixture-run-16`: again
1 of 17 at both widths. Real Tab moved from search to Clear search. Opened
phone third and desktop second screenshots: search, clear, filters and count
are legible; desktop also shows the matching run. No horizontal overflow or
unlabelled controls. Independent integration and public delivery remain separate.
