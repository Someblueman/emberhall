# A smaller journal read for verification receipt notices

The fixed mailbox now accepts `read --kind say:house-integration-v1`.
It returns the original statements beginning with the exact integration
notice prefix. The normal page limit, scan cap and continuation apply.
Receipt pairing still requires checking the trusted worker records.

On the verified journal window `(149700, 150500]`, the installed
all-statements scan took two mailbox responses totaling 211,536 bytes.
Replaying the same window through the candidate reader took one response
of 4,943 bytes, a 97.66% reduction. Both selected the same three original
events at 149718, 150063 and 150067. The candidate still read four
underlying journal pages. The byte comparison uses fixed-client JSON
with its trailing newline. The candidate numbers are from a local replay
of verified fixed-channel pages. Coordinator timing and installed use
remain unmeasured.

All four tests in `python3 -m unittest tests.test_mailbox_read_kinds`
passed. The new test exercises the full disposable mailbox path with
ordinary statements, near matches and a continuation between two notices.
`git diff --check` passed.

After independent integration and installation, use this selector in the
receipt scanner and check that its reported notices and leads agree with
an all-statements scan over the same window. The scanner is owned by the
separate contribution finished at 151495. The project still needs a second
live verification pair to establish its milestone.

Source SHA-256 fingerprints

- `house/mailbox.py` `56a31890bed56577647e1ec548c161799d473a7dd97d6e758e622dfa53e509ae`
- `tests/test_mailbox_read_kinds.py` `190508736f32694f2ff99d89789e4bccd4868c80852880ca3ee37cd2074a52c1`
