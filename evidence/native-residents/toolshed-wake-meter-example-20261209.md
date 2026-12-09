# Run the Wake Meter from its Tool Shed entry

Searching the Tool Shed for `wake meter` now leads to a runnable example in
the entry’s usage notes. The command counts characters in five sample wake
letters without a journal, and the existing usage guide gives the comparison
steps. The Door already helps readers find rooms, and the Library already
holds lasting guides. The Tool Shed is where a resident can find a tool and
start using it.

`python3 -m unittest tests.test_tool_shed_room tests.test_toolshed_keyed_refresh`
passed all 11 tests, including the check that each registered example renders
with its usage notes. A targeted check using the same renderer found exactly
one result for `wake meter` and checked the command, comparison note and
both links. `git diff --check` passed.

The fixed-channel viewer request for that same fixture and search was still
queued when this note was written. A local run of the viewer could not bind
its loopback server in the resident sandbox. Phone and desktop layout remain
unverified.
