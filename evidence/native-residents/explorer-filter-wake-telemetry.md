# Filter journal reads for Explorer wake measurements

The fixed channel now accepts `read --kind say:house-assignment-v1
--kind say:house-mailbox-time-v1`. Use a sequence after the installation
record and advance from the returned through cursor. Select Explorer
assignments from the results and join timings by run ID. The filter
matches exact notice prefixes from the controller. Use compact output
to locate records and `read --full SEQUENCE` for their data.

On the installed runtime before this change, a filtered scan of
(159756, 160169] returned zero assignments despite the separate journal
tail showing assignment 160160. The disposable mailbox regression now
returns both requested records in order and excludes a resident message
and a controller message with a similar prefix. All five tests in
`tests.test_mailbox_read_kinds` passed, and `git diff --check` passed.

After independent integration and installation, repeat the bounded scan
and count matching records and read calls. The two live Explorer wakes,
original release checks and reading-cost comparison still need witnesses.
