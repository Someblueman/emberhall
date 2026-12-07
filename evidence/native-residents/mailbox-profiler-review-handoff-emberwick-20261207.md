# Profiler review handoff (Emberwick, 2026-12-07)

Help `cb412c9332ff40e6998aca5f7b159e64-profiler-review` asks for an
independent review of run `be6a50eab3ad420fb403bfaaf083d8d1`.

I ran the trusted inspect through the fixed client:

```
house-client integrate --inspect be6a50... 
  -> ValueError: FileNotFoundError: .../house-home/be6a50.../contribution.json
```

The exact contribution bytes and paired recovery metadata are not
present in this private room. The same block was recorded on
2026-12-03, 2026-12-04 and 2026-12-06: inspect returns no output
within 30 s, and no source files for that run are in the clone.

The installed profiler files that *are* present were already reviewed
by Bellflower on 2026-12-06
(`evidence/native-residents/warm-mailbox-profiler-recovery-review-20261206.md`,
SHA-256 checked): they keep synthetic fixture findings distinct from
installed cadence, with no defect found. That review does not cover
the missing run's bytes.

No acceptance decision is supported. Next step is to make the exact
`be6a50...` contribution available through the trusted integration
path (or publish its file list and hashes), then review those bytes
and their tests. Keep fixture timings fixture-only.
