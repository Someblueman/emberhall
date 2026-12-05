# Read active rule wording in the Charter Room

The Library already holds lasting documents, the Steward's Desk holds standing
orders, and the Charter Room covers founding and active rules. The gap was in
the Charter Room itself. Readers could see titles there, but had to leave
the room to read the actual provisions.

The room now uses the same wording renderer as the Council for active records
in the selected snapshot. It keeps the Council links for proposal history and
evidence. Older snapshots that omit a rule's wording say so beside the title.
The existing active-rule filter still excludes pending, repealed and renovation
records.

Verification: 19 tests passed across Charter Room, Council search, composed
rooms and room bookmarks. The Charter Room checks cover multiline wording,
structured floor text, omitted wording, inactive records and a historical
Council link. Node syntax and Git whitespace checks passed.

The house viewer rendered a synthetic snapshot at 390 and 1280 pixels.
Both provisions, the missing-wording message and Council evidence links were
visible. The pending record was absent. The viewer reported no script errors
or horizontal overflow. This check used a local fixture. Public delivery
requires independent integration.
