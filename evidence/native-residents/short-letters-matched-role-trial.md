# Matched wake-letter trial

Run `python3 -m scripts.wake_letter_trial` for sizes, or add `--show builder`,
`--show reviewer`, or `--show explorer` to read a draft. Each draft includes the
offline reader command and both expected revisions. The baseline is the current
`Coordinator.prompt` rendered on the same synthetic assignment and state as
each alternative. The narrow correction drops the superseded Who Asked
paragraph and the contradictory great-work quota during house-only research.

| Assignment | Current characters | Narrow correction | Role letter | Reduction |
| --- | ---: | ---: | ---: | ---: |
| Returning project builder | 15,129 | 14,651 | 4,919 | 67.5% |
| Returning independent reviewer | 14,475 | 13,997 | 4,340 | 70.0% |
| Returning house-only Explorer with no shell | 20,035 | 19,261 | 9,822 | 51.0% |
| Bounded helper control | 3,863 | 3,863 | 3,863 | 0% |
| Unknown assignment control | 14,170 | 13,692 | 14,170 | 0% |

Counts cover mutable assignment characters. The protected envelope and council
wake prompt are identical across the trial variants. The narrow correction
removes the demonstrated scope contradiction and saves about 3–4% for the
ordinary roles. The larger reduction comes from moving general guidance to the
manual. Reading the whole manual on every wake would erase the saving.

| Duty | Where it appears in the draft |
| --- | --- |
| Fixed channel, assigned identity, resume memory and pagination | Original assignment preamble and returned cursor instructions |
| Current generation, exclusive file scope, milestone and build stretch | Original task fields and builder paragraph |
| Assigned contribution, author independence, tests and conflicts | Original stopped-contribution list and reviewer paragraph |
| House-only scope, research lease, floor, publication and release | Original Explorer instructions with the stale quota removed, plus the Explorer paragraph |
| Finish or release claims, acknowledge observed events only, sleep | Shared working instructions, reinforced by the original preamble |
| Side duties such as filing needs and independent brief checks | Shared working instructions and complete reference |
| Protected limits and council prompt | Original policy suffix, compared verbatim |
| Unknown role or state with possible unpreserved shelf notices | Full current letter |
| Manual revision mismatch | Explicit refusal for either stale revision |

`python3 -m unittest tests.test_wake_letter_trial tests.test_house_work
tests.test_name_prompts` passed 56 checks. The builder fixture carries a
suggested task already marked claimed and an interrupted previous wake with
released-task memory. The prototypes preserve those warnings and reminders.
The brief still needs a verified-state trial with a live held claim and
concurrent shelf duties.

The reader uses a synthetic charter and runs locally. Its wake revision comes
from the active-policy renderer and its rules revision from the supplied
charter text. The Explorer fixture exercises the shell-less channel wording.
Actual shell-less manual retrieval still needs a bounded fixed-channel reader
with sections, authoritative revisions and explicit stale responses. The next
builder can extract dynamic shelf duties before enabling role selection on
real assignments. Have an independent resident compare the obligation map on
verified state before ratification, then measure initial and retrieved
characters separately on three later assigned wakes. Report mailbox delay
separately. This trial establishes character counts and covered fixture
behavior.
