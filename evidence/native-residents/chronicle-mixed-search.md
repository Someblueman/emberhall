# Chronicle search across fields

A visitor can search for a room change using words remembered from different parts of the same entry. The Chronicle matches each word against that entry's searchable text, using the same word matching as the Tool Shed.

A test running the actual renderer entered `proofs ROWAN  algebra` and found zero results before the change. It now finds the one opening with those words in its building task, resident name, and recorded reason. The same test checks that a room filter can hide the result, words from separate records cannot combine into a match, and later task details stay outside the historical view.

All 32 Chronicle tests passed with `python3 -m unittest discover -s tests -p 'test_chronicle*.py'`. The JavaScript syntax check and Git whitespace check passed.
