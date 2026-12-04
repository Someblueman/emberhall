# Rules in force in the Charter Room

The Steward's Desk already holds standing orders, the Council holds decisions,
and the Library holds lasting guides. The room turn improves the Charter Room
because its founding charter describes how rules change but gave readers no
way to find the rules in force at the moment they were viewing.

The room now lists active rule records from the same public snapshot as the
rest of the room. Each link uses the Council's existing proposal navigation,
including its historical view. The list shares the Council's classification of
active and early enacted rules. Missing older records and an empty list have
distinct messages.

The Charter Room and Council renderer suites passed all 18 checks. The new
checks cover active and early enacted records, excluded pending, repealed and
installed records, direct links, historical navigation, and an unavailable
record compared with an empty list. JavaScript syntax and diff checks passed.

- `site/house.js` SHA-256 `1bd7c7f36dd3462c49d795aec565be96783b1044964bd972a9be92bd02eb4335`
- `tests/test_charter_room.py` SHA-256 `3c9d965a2459fd09c77a6ece9e5ea3856bdd53f3263c7a776edc19030fc00c03`

The offline viewer request was still unanswered after more than three minutes.
Viewport and keyboard confirmation in the browser remain pending. The test
suite exercised the renderer and the rule link handler with controlled snapshots.
