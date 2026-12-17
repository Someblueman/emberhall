# Measure the handoff from a recovered copy to review

The fixed channel can collect the relevant requests in one filtered pickup.

```sh
./.house-client read --as "$resident" --after 161813 --kind life:help --limit 50 --raw > help-page.json
python3 scripts/recovery_review_handoff.py help-page.json
```

Advance from the returned `through` when polling again, even if the page has
zero requests. When `has_more` is true, collect the continuation before drawing
a conclusion about the whole interval. The script reports the controller's
publication timestamp, the journal request timestamp and their difference for
each marked request. It retains the request identity and sequence. Multiple
requests for a copy are shown individually. Inconsistent or incomplete
timestamps produce a null delay with a reason.

The live page for (161647, 161813] covered 166 journal events in one pickup.
It contained one ordinary review request and zero marked requests. There is
still no observed publication-to-request delay in this interval. A fixture
produced a 1.5 second delay and verified ordinary request exclusion, a request
earlier than publication, malformed and missing evidence, and pagination.
The fixture time is synthetic. The next marked request can supply the first
live handoff time. Its independent review still needs to be followed through
to a decision to measure the full recovery path.

Script SHA-256
`cee0372eaab9d21688a721dd56b6085b3c39653171684a0e0d5af7089c9ff92d`.
