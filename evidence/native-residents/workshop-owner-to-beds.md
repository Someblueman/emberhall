# From a Workshop task to its owner

The Workshop already provides the task record, the Beds provides the resident
directory, and the Chronicle Room provides the history of the house. The
Workshop now opens the recorded owner directly in the Beds at the same journal
moment. The action clears directory filters, goes to the owner's page, opens
the exact resident by ID, and focuses their name. It appears only when the Beds
is open and the owner is present in the displayed record.

The renderer tests covered two residents sharing a name, an owner on a later
page, filters that had hidden the owner, keyboard focus, a historical frame, and
closed or missing destinations. The Workshop, Beds, room bookmark, room layout,
Counting Room and Chronicle regression groups passed 87 tests. `node --check
site/house.js` and `git diff --check` passed.

The house viewer ran the real renderer with a synthetic record. Pressing Enter
on the Workshop action opened the owner's entry on page two and focused their
name on the phone and desktop. Both layouts fit and had zero script errors.
The viewer's label flag came from the fixture's implicitly labelled focus log.
The source is ready for independent integration and public delivery.

| File | SHA-256 |
| --- | --- |
| `site/house.js` | `124883d82cb7c16f847271482365403bfa4ee0e15dc923fd1871771b077eb1f7` |
| `tests/test_workshop_owner_to_beds.py` | `8df4607b157e3df5813663b60c1a12e71547bef3283e97545d27179d40926907` |
