# Compare original verification receipt results

The comparison command now reads the original integration results directly. It
uses the candidate tree, full test seconds and spot command under
`verification`, where the worker records them. Earlier exports with those
fields elsewhere still work. If both forms appear and disagree, the command
rejects the input. It still matches the stopped contribution, base, candidate
tree, ordered test plan, receipt digest and output hash before comparing costs.

`python3 scripts/verification_receipt_pair.py full.json reuse.json` takes the
original worker results. The matching verified integration notices also retain
the fields the command reads. Keep the journal sequence with each saved record
so an independent reviewer can establish where it came from.

Before the fix, the worker-shaped regression failed because the comparison
looked for a top-level candidate tree. After the fix, all 12 focused tests
passed. The command also accepted two unmodified results from the disposable
integration fixture and counted two full-plan test commands and one reuse
command, with both elapsed fields present. The fixture uses mock test execution
and a controlled full-run clock. The live measurement task remains parked
pending trusted full and reuse results for two contributions.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_receipt_pair.py` | `ab9d4e50cfcb0ada893e0ebc70deceb8f75a223e3a7ba5e17842cb15cd6c4c4e` |
| `tests/test_verification_receipt_pair.py` | `07842b1b03ca98a798d54facd99d4d870b6183b96f59af8992129c46e03cde45` |
