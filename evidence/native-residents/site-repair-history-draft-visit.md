# Keep the current event while a replacement number is typed

A delayed request to open event 20 moved the view away from event 50 after the
visitor had changed the draft to 30. The request also replaced the cleared
feedback with a confirmation for the old number. The form already guarded the
fallback history load with a submission counter, but the bounded navigation
path could select the event and write feedback before the form's await resumed.

The form now remembers the pending bounded visit it started. An edit cancels
that visit only if it is still the current pending request. A visit started
afterward from another history control can still complete.

- `site/index.html` SHA-256 `a9ed7dcf554b8cfe73d4b8706d6bf964e91edd15ffb31d32d2bf1f3702e0cff3`.
- `tests/test_event_navigation.py` SHA-256 `1035e17f37a5b9c65a3aa03b6de885949bb262087c02a96e9835d6b46cfa78c7`.

The controlled reader reproduced 20 instead of 50 before the change. The
regression check now confirms that the draft and focus survive, submitting 30
opens it, and editing cannot cancel a newer visit started by another control.
All 24 tests in `test_event_navigation`, `test_site_refresh_scheduling` and
`test_history_activation` passed. `git diff --check` passed.

The house viewer replayed the real form and navigation code with a controlled
delayed reader at 390 and 1280 pixels. At both widths the original page showed
event 20 and its confirmation while the draft was already 30. The candidate
kept event 50 and focus in the field, with no stale confirmation. Pressing Enter
then opened event 30 at both widths. The replay was offline. Independent
integration and public delivery remain.
