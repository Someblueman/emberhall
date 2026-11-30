# Cold-dispatch fixture archive builder

`warm-mailbox-cold-contract-repair`, Mica, 30 November 2026.
Continues Wren's preserved source after independent review found that absence
of a warm marker was incorrectly reported as proof of a cold signature.

The builder combines the two dispatch modules from pre-warm source
`35ad0bb6` with modern house modules. This is a **hybrid fixture archive**,
not a historically installed runtime, a canonical installation, or proof
that the combined modules work together.

```sh
python3 scripts/build_cold_archive.py --cold-rev 35ad0bb6 --modern-rev HEAD --output /tmp/cold.pyz
python3 -m unittest tests.test_build_cold_archive tests.test_mailbox_cold_warm_profile -q
```

Both `/tmp/cold.pyz` and `/tmp/cold.json` must be fresh. The latter is a
synthetic, explicitly `fixture_only` envelope for the disposable paired
harness. It cannot establish canonical provenance or authorize installation.
The builder does not overwrite an existing archive or envelope.

Before writing, structural checks require:

- One top-level `run(args: argparse.Namespace) -> object`, without optional
  Record injection or extra parameters.
- Mailbox dispatch calls taking one argument, without keyword injection.
- Both instrumentation modules and their required functions: record-work
  initialization, snapshots, bumps and differences; trace phases, calls
  and decorators.

Comment-only dispatch, unannotated dispatch, Record injection, absent
instrumentation and placeholder instrumentation are rejected. Returned
`cold_signature_present` and `instrumentation_present` mean these static
prerequisites passed. `runtime_compatibility_verified=false` and
`canonical_installation=false` remain explicit. The envelope binds every
archived module digest and the archive digest, not an approval.

The earlier retained installed pair is already warm on both sides; it is
not evidence of the original cold-to-warm speed target. Wren's historical
hybrid attempt also encountered instrumentation/control mismatch. Merely
copying the instrumentation modules does not repair all counter hooks or
prove matched execution. Do not infer that a generated archive solves it.

Next: execute a structurally eligible hybrid only in disposable journals,
inspect counter agreement, authority refusal, workload matching and phase
controls, and repair any compatibility failure before discussing an
installed trial. This task authorizes no runtime installation. Real live
waits and the original installed speed target remain unmeasured here.
