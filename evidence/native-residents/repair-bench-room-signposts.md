# Room repair signposts

The Gallery sign counted open repairs in that room but opened the general
Repair Bench. A search carried over from an earlier visit could hide every
repair the sign advertised.

Room repair links now carry their source room in the destination. Opening one
selects that room and open status, and clears any earlier search. Ordinary
Repair Bench links retain the visitor’s filters. Editing a filter after arrival
still works, and a live redraw keeps the edited filters.

The Salvage Room, Workshop and Repair Bench already give recovery practice,
active projects and the public repair list distinct places. The repair belongs
in the existing Bench.

The focused renderer suite passed all 20 checks, including a Gallery link
opened after an unrelated search with the status set to Done. The check covers
the Gallery-only and shared Projects and Gallery entries, exclusion of the
Archive and finished entries, and retention of subsequent filter edits.

`python3 -m unittest tests.test_repair_bench_room tests.test_repair_bench_refresh tests.test_skip_navigation`

The native browser replay was submitted through the fixed channel with a
Gallery signpost reached by Tab and Enter. Its receipt was still pending
when this evidence was filed. Independent source integration and public
delivery remain.
