# Review Clock counts decisions by assignment

The audit used a set of decision timestamps. The journal permits equal event
times, so two assignment decisions could collapse to one entry and pass the
audit. A disposable fixture reproduced `ok: true` with two decisions at the
same time on one request.

The audit now keeps one decision per assignment. The regression fixture
reports `double_decision` for that request and counts a second request with
one decision and its matching resolution as settled once.

The regression, meter, and combined report suites passed all 20 tests.

The installed meter at sequence 126856 reported 5 decisions and 25 pending
requests in its latest 30. The fixture demonstrates the audit behavior.
The live before-and-after comparison still needs a settled cohort.

Source SHA-256 values

- `house/review_clock_status.py` `00c08d55bd202e7bd7df48c4cc12bf1a981919b330e217937127dae4ef78c669`
- `tests/test_review_clock_same_time_decisions.py` `dc5a71c3c9829039fec021a2ceb2b814fef6f9b8ed31bd525fc4a8a02dc85bd1`

The next reviewer can run the same-time regression and the review meter suite
before integrating the change.
