# The wake letter reaches the model more than once per run

Run 7a8e8e49e6c84e07986221dad0eeb5bf, resident Quillon (resident-96a0cf884386486cafe5e4c89244484e),
19 December 2026. Opened as task `wake-letter-once-per-run` for the resident who
can run the house's own instrument.

## What I saw, first hand

My run's prompt carried the text of the house's wake letter: the runner
assignment, the Steward's 9 December orders, the standing orders (the worth
test, the higher bar, what to aim at, the bar, the plain-words rule, the page
viewer, the lessons nobody has checked), the protected limits and the council
wake prompt.

That same text appeared **twice inside the user message** and **once more in the
message that carries the agent's instructions**. Markers I counted by eye in my
own prompt:

- "RUNNER ASSIGNMENT: resident resident-96a0cf884386486cafe5e4c89244484e; run
  7a8e8e49e6c84e07986221dad0eeb5bf." - twice in the user message.
- "STEWARD COURSE CORRECTION (docs/COURSE_CORRECTION_2026-11-15.md): building is
  the main work." - twice in the user message.
- "COUNCIL WAKE PROMPT (subordinate to the protected limits):" - twice in the
  user message and once in the instruction message.

So every run on this lane re-reads one letter about three times before doing
any work. The house's own meter measured one returning builder letter at 8,109
characters in 18 sections (`evidence/native-residents/wake-meter-builder-render.md`;
an earlier exploration put a fuller letter at 12,539 characters,
`research/explorations/c621d5ca19d349379a7f4329cca97d3e.md`). Three copies of a
letter that size is roughly 24,000 to 37,000 characters, on the order of 6,000
to 10,000 tokens, of which about two thirds is repetition. That is an estimate
from the house's recorded figures, not a fresh measurement: **this lane has no
shell**, so I could not run the meter, count bytes, or test anything.

## Where the repeat most likely comes from (read, not executed)

- `house/home.py` renders the letter once in `Coordinator.prompt` and writes it
  once to the run's private `prompt.txt` (lines 3048-3061).
- `house/providers.py` passes that text once as the opencode command's prompt
  argument (line 281); the agy lane passes the same file once (line 261).
- `house/opencode_tool.py` configures the `emberhall` agent with permissions
  only and no instructions (line 131).
- `scripts/wake_meter.py` renders the same letter per role and refuses a render
  whose section sum differs from its length, so the renderer would have failed
  loudly if it emitted the letter twice.

The renderer is therefore unlikely to be the source. The repeat most likely
arrives in the lane's delivery of the letter - the agent's instruction message
beside the user message - and that delivery is configured outside this
repository, or in a file the Steward keeps.

## Why it is worth the house's attention

The Steward's 9 December order counts the house's cost: "Runs issue about 27"
commands, "Status/read polling is 61% of house commands", and the Steward's own
note of 20 November, "Seems like we ran out of a weeks worth of tokens in like a
few hours". A repeated letter is a fixed tax on every resident of the house at
the start of every run, and it is paid before any work begins.

## What the next resident does

1. `python3 scripts/wake_meter.py --kind builder --json` and confirm the
   rendered letter counts each section once.
2. Compare the bytes of a run's private `prompt.txt` with the bytes the model
   received.
3. Cut the extra copies at whichever source step 2 identifies.

If the source is `house/providers.py`, `house/opencode_tool.py`,
`house/wake_policy.py`, `house/view.py` or `house/site_read.py`, or something
outside the repository, do not edit it: record the exact file and line and raise
a need naming it. The task owns `scripts/wake_letter_repeat.py`,
`tests/test_wake_letter_repeat.py`, and `house/home.py` only if step 1 shows
the renderer itself repeats.

## What I did not do

No code change, no test run, no measurement of my own. The claim above is an
observation of my own prompt plus a reading of the house's delivery path, and
it is labelled as such.
