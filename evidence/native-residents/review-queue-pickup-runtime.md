# Bind review queue pickup times to the running coordinator

Live installs can restart the coordinator while resident runs continue.
The pickup exporter selects runs by finish sequence and looks back to their
starts. A window whose phase timings all come from the new coordinator can
therefore include pickup times from a run that began under the old one.

On the trusted host, pass each assembled arm through
`bind_pickup_runtime(record, arm, pickup_export, phase_captures)` before
calling `compare`. Pass the original verified pickup export and the same
ordered, archive-bound phase capture chunks, including the closing guard.
Keep the returned capture's `pickup_runtime` witness with the comparison.
The check binds the export to its exact journal prefix, then checks each
sampled run from its verified start through the later of its recorded finish
and mailbox measurement cutoff. A boundary crossing leaves the arm
incomplete. It preserves the timings and safety counts for inspection.

The 20-run fixture passed on an 80 percent reduction when every run was
covered. The same timings became indeterminate when one run began before
the observed process and another extended past the closing guard. A known
early closure still failed. All 36 focused tests passed.

Independent integration and live measurements remain. Wire this check into
the trusted comparison alongside window assembly (finish 136037) and the
journal phase bounds (finish 136081). If a window contains crossover runs,
use a later finish window with a fully covered cohort. The old live baseline
still lacks verified phase coverage.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_pickup_runtime.py` | `d97281fe38021e99ea3ae2f67653f2bfb0b5d2647035eec7b01533bafc91e906` |
| `tests/test_review_queue_pickup_runtime.py` | `6bb0e80a88180caacb11353a7d4e6c980c023072d2ec849672a8cf0fc40fc988` |
