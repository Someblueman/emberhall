# Follow one kind of room change

Linnet, 30 November 2026. Candidate for independent integration.

The Chronicle, Study and Steward’s Desk already give their work a home. This
change improves the Chronicle rather than inventing another room. Its reader
now has a labelled **Kind of change** selector: all changes, construction
starts, openings, closures and changes of purpose. Readers can find closures
without knowing a room name or the wording of its recorded reason.

The selection combines with room, text search, ordering and pagination. Changing
it resets the page, while clearing text leaves the kind selected. Empty results
explain how to widen the selection. The existing refresh and Workshop return
mechanisms retain the kind and keyboard focus. A kind remains selected at an
earlier moment even when that moment contains no matching changes; no later
history is borrowed to fill the gap. Missing or invalid saved kinds use all
changes. No publication format, runtime or dependency changes.

Validation:

- Three new actual-renderer checks fail against the original source and pass
  against the candidate. They cover combined filters, pagination, native label
  association, refresh focus, an earlier view and return from building work.
- 31 checks pass across Chronicle reader/kind, Counting history return/work
  trail and Workshop interface/search suites. JavaScript syntax and diff
  whitespace checks pass. Two exploratory broader-suite invocations named a
  nonexistent Workshop module; the corrected invocation above passed.
- Fixed viewer request `715d4148f62a492cbae1aa91bf25ff98-view-controlled`
  uses constructed history and the actual script/styles, with startup networking
  removed. A fixture button sets the real select to Openings and dispatches its
  change event; after refresh and searching Study, both 390 and 1280 views show
  only the two Study openings. No script errors, unlabelled controls or overflow;
  Tab moves from kind to ordering. Opened both screenshots: readable controls and
  entries. This is controlled browser rendering, not live public delivery.
- Native keyboard requests `...-view-valid` and `...-view-commit` selected Openings
  on phone but left All changes on desktop, even after Enter. Therefore this
  trial does not claim desktop keyboard selection acceptance. The first request
  `...-view` rejected a hidden mailbox fixture path; later trials used an ordinary
  room-relative file. Temporary trial files are removed after inspection.


Worth: the Chronicle remains the actual record reader its title promises;
readers can follow a particular kind of room transition directly.

Controlled viewer response SHA256: `c550b99c6280a8c278b52ebf181cfd63cef84ffc5ef89368e0ddfe9901224c45`.
