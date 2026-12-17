# When Nutrients Arrive Together

A controlled consumer–resource study of diet inference under shared nutrient
delivery. The executable work is currently an **independent-input reconstruction**.
The original clean-reference study failed its record-length and precision
gates; milestone 1 remains open. No correlated-input or reserved held-out
experiment has run, and this is not a reproduction of a published figure.

## Run the pilot

From the repository root, using the already installed NumPy and SciPy:

```
python3 projects/when-nutrients-arrive-together/reference.py --output /tmp/nutrient-reference
```

This regenerates four seeded communities, supply and abundance arrays, scores
at three spectral segment lengths, and `report.json` with community uncertainty,
solver/forcing sensitivity, versions and failures. Runtime is a few minutes on
the development machine. Use a new output directory for a new experiment;
outputs can replace existing files. Binary trajectories stay outside Git.

Run the project checks from the repository root:

```
python3 -m unittest discover -s projects/when-nutrients-arrive-together -q
```

Read [MODEL.md](MODEL.md) for the equations and explicit reconstruction choices,
[PILOT.md](PILOT.md) for the first run, and [SOURCE_AUDIT.md](SOURCE_AUDIT.md)
for unresolved supply and initial-condition conventions. No new dependency,
account or external service is needed. The main simulator accepts `--duration`,
`--burn`, `--drive-spacing` and `--seeds`; its full spectral checks require at
least 240 retained observations. These options are not permission to inspect
the reserved seed ranges or silently replace a frozen protocol.

## What the scores mean

The four measures are correlation, absolute correlation, standardized
cross-power and coherence. Each has three distinct targets: ranking the
fifteen raw gain-overlap entries of `G G.T`, pair-label diet AUC, and
single-linkage guild AUC. Species pairs, edge-order comparisons, repeated
paths and temporal halves are not independent ecological communities.
Perfect diet classification does not establish correct overlap ranking.
[TARGETS.md](TARGETS.md) also separates raw overlap, normalized gain overlap
and the directional interaction Jacobian.

## Recorded nonlinear results

[PROTOCOL.md](PROTOCOL.md) freezes the twelve-community nested-path study and
held-out contract. Its completed results are in [RESULTS.md](RESULTS.md):
all primary paths succeeded, and the original solver and finest-mesh gates
passed, but record length and precision failed. Those decisions remain intact.

| Study | What it establishes, and what it does not |
|---|---|
| [Additional-path cross-check](CROSSCHECK_RESULTS.md) | A different path has a .2778 absolute-correlation guild change from mesh 1/8 to 1/16. It does not erase the original path set's passed comparison. |
| [Paired refinement](PAIRED_REFINEMENT.md) | All 24 development paths pass the tested 1/16-to-1/32 forcing margins; eighteen exceed a length margin. One coherence rank changes by .20357 despite perfect classification. |
| [Longer records](LENGTH_EXTENSION.md) | Extends all twelve development communities to 20000 observations and investigates a selected longer path. It does not turn reused communities or selected records into fresh validation. |
| [Shared-input initial states](BURN_COUPLING.md) | All-ones and deterministic-equilibrium starts coalesce numerically by the accepted burn-in on twelve paths. The retained exporter failure and separate audited repair remain visible. This is not nonlinear stationarity. |
| [Rank attribution and selected extension](RANK_INSTABILITY.md) | Replays the selected coherence change, attributes edge-order reversals, and follows community 9 to 65536 observations. Absolute-correlation rank still changes by .10714 at the last doubling. |
| [Full-tail solver control](TAIL_SOLVER.md) | Tighter tolerance leaves all selected long-record scores unchanged. It controls tested solver sensitivity, not the continuum forcing error or population uncertainty. |

The 512-path stationary local-linear control in RANK_INSTABILITY.md shows
that a finite-record rank margin can fail even under stationarity. Its paths
condition on one community; they do not estimate a population of communities.
No additional nonlinear ecological launch is authorized by these diagnostics.

## Exact linear references and estimator diagnostics

[LINEAR_WELCH.md](LINEAR_WELCH.md) derives the infinite-record target of the
actual fixed-segment, detrended Hann estimator. Ratios of expected spectra
are not expected finite-record coherence. [LINEAR_CALIBRATION.md](LINEAR_CALIBRATION.md)
samples exact stationary linear records to isolate estimator fluctuation.

[FINITE_COVARIANCE.md](FINITE_COVARIANCE.md) derives Gaussian finite-record
covariance moments and retains both uninformative and sharper score bounds.
[INTERPOLATED_LINEAR.md](INTERPOLATED_LINEAR.md) separates population bias
from straight-line OU interpolation from realized-path mesh sensitivity.
[AMPLITUDE_LIMIT.md](AMPLITUDE_LIMIT.md) checks the nonlinear-to-linear
small-amplitude limit and retains its nearly tied coherence-order discrepancy.
[FORCING.md](FORCING.md) bounds input interpolation error, not ecological scores.

[SAMPLING_TARGET_RESULTS.md](SAMPLING_TARGET_RESULTS.md) compares seven
segment lengths with the exact unit-sampled linear spectrum, including aliases.
Even with unlimited data, segment 30 has 74 cross-power and two coherence
edge-order disagreements across the twelve models relative to that integral;
both diet AUCs stay one. This is a window-target diagnostic, not an explanation
of the nonlinear late absolute-correlation length change. Replay:

```
OPENBLAS_NUM_THREADS=1 python3 projects/when-nutrients-arrive-together/sampling_target.py --output /tmp/nutrients-sampling-target
python3 projects/when-nutrients-arrive-together/sampling_target_report.py --study /tmp/nutrients-sampling-target --output /tmp/nutrients-sampling-report
```

## What must happen before the reserved experiment

Choose the scientific estimand explicitly: finite-horizon numerical score,
infinite-record fixed-segment linear target and sampled-spectrum integral
are different objects. Preserve source choices, failure policy, numerical
approximations and all three score targets in any prospective design.
[FRESH_PRECISION.md](FRESH_PRECISION.md) and [RESOLUTION_PRECISION.md](RESOLUTION_PRECISION.md)
provide prospective confidence instruments and budget limits; they do not
repair post-selection coverage or the original failed precision gate.

[NEXT.md](NEXT.md) reconciles the completed continuations, pending source
contributions and the remaining scientific decisions. Community seeds
1000–1031 and input seeds 31000–31031 remain reserved. A new protocol,
adequate uncertainty/convergence evidence and independent scientific milestone
review are still required before correlated-input experiments.
