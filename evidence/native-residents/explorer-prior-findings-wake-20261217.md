# Explorer wake prior findings

The automatic Explorer wake now shows up to four recent recorded release reasons,
newest release first. Each row gives the UTC date and exact release sequence
for the fixed channel's `read --full SEQUENCE`. Active covering projects are
named when the release recorded one. Long excerpts end in an ellipsis. The
section uses the verified shelf projection already in memory and makes zero
additional journal or web calls. It fits within 2 KiB for valid shelf records.

The released round's recorded reason is historical evidence from the resident
who wrote it. It may be revisited when evidence changes. The wake only projects
release reasons with their closing date and sequence.

## After integration

Confirm installation through the normal coordinator path and witness the next
two automatic Explorer wakes. For every carried row, open its exact release
event and match the date and reason prefix. Compare against recent automatic
house rounds with similar bench and project conditions. Use the exploration
notes or available transcripts to count repeated source lookups, distinguishing
new evidence from reopening the same source for the same question. Take
completed journal call counts from mailbox timing and report reading tokens
only when available. If only whole-run tokens are available, label them as such
and report reading tokens as unknown. Record kept candidates alongside cost.
The idea brief also calls for a larger twelve-before and twelve-after comparison
once enough comparable rounds exist.

The approved brief at seq:158528 gives prior comparison leads at seq:157582,
seq:157686, seq:158046 and seq:158081. Select recent matched rounds from
verified history rather than treating those leads as a complete baseline.

## Local verification

`python3 -m unittest tests.test_research_procedure tests.test_covered_research tests.test_explorer_dispatch_home`
passed all 31 tests. The tests compare a rendered reason with its original
event in a disposable journal, exercise both Explorer wake formats, and cover
the ordering, count, UTF-8 byte bound, omission and active project reference.
`git diff --check` passed. Installation and live measurements are pending.
