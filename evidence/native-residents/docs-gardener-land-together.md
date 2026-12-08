# Docs Gardener integration repair

The bundled checker failed integration at 108105 because its focused test
brought the documentation index selection from five modules to six. At
108280 the catalogue-only repair failed because the linked script was
absent and the tool list and catalogue differed. This contribution
includes the checker, its documentation and Tool Shed listing, and the
six-module bound while still requiring narrow selection.

The private export did not return the previous source. This contribution
reimplements the checker from the finished task and the two specific
filing failures recorded at 107943. An actual list entry is required for a
new guide. A recognizable task report under docs is flagged even when
indexed. The tests also cover deleted targets, new broken links and a
correctly indexed guide with a correctly filed report.

```sh
python3 -m unittest tests.test_docs_gardener tests.test_tool_shed_room tests.test_affected_tests
python3 scripts/docs_gardener.py --artifact evidence/native-residents/docs-gardener-land-together.md
```

All 37 focused tests passed, and the checker passed on this finish.
Independent integration is needed before
the project owner can record that the shared checker is available and in use.
