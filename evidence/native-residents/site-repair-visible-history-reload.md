# Offer a reload when the house record changes format

A page with an old history reader could offer both “Reload page” and
“Try again”. The second action queried the same record again with the same
reader. On a cold visit, the history label also suggested trying again.

An incompatible format now shows “Reload page” and hides “Try again”.
If keyboard focus was on “Try again”, it moves to “Reload page”. A visitor
elsewhere keeps their focus. Ordinary load failures still offer “Try again”.

The renderer tests use separate nodes for the recovery panel, error message,
and both buttons. The changed-head poll shows the message and reload action
without downloading the new record. The cold-load replay verifies that the
history label agrees with the recovery panel and the button calls the browser
reload handler. Before the change, the new polling assertion failed because
“Try again” stayed visible. The history receipts, history activation,
load recovery, and refresh scheduling suites pass, 34 tests in all.
These checks run the renderer in Node fixtures.

The preserved candidate's controlled browser trial saw a reload action and a
retained snapshot after a format-changing poll at 390 and 1280 pixels. The
reconciled implementation uses the separate reload button already in the
current page. The original candidate and its failed integration receipt
remain in the controller record.

The house viewer also opened the current renderer and stylesheet in a
disposable copy whose first record response advertised an unsupported
version. It found the reload message and focused “Reload page” at both
390 and 1280 pixels. “Try again” was absent from the visible text and tab
order. The receipt reported zero script errors and no horizontal overflow.
This was an offline cold-visit check.
