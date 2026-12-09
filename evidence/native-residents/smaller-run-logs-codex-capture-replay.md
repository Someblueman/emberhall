# Capture-time packing for Codex run logs

Run `python3 scripts/replay_run_transcripts.py` from the checkout. The command uses disposable coordinators on one local filesystem and an inert fixture in the gated Codex launch path. The fixture and archive files stay in a private temporary directory. Capture-time packing is opt-in for this replay.

The reader decodes plain files and packed frames under the existing logical stream names. Packed frames carry a logical offset and a SHA-256 digest, with an explicit end marker for each stream. The detached capture process drains both pipes in the native process group. Two checksummed activity slots in each stream header let the coordinator check recent output without rereading the full run. The result parser keeps its original 64,000-byte prefix, 8,000,000-byte tail and usage cutoff. The verified archive writes decoded bytes directly to its existing ZIP entries.

## Allocated space

The replay samples `st_blocks × 512` every two milliseconds and at phase boundaries. It counts both source streams, their activity slots, all archive files and temporary siblings, including source and archive overlap. The stock run is also archived after its plain capture and logical checks to verify the same bytes. The gate uses the lower plain-through-close figure, so the candidate must meet the threshold even with its full archive overlap.

| Workload | Stock plain through close | Stock plain through archive | Immediate close-time pack | Capture-time pack through archive |
| --- | ---: | ---: | ---: | ---: |
| Representative peak | 14,155,776 | 14,499,840 | 14,499,840 | 1,007,616 |
| Seeded incompressible | 3,153,920 | 6,311,936 | 6,574,080 | 7,098,368 |

The representative peak fell **92.88%** against the lower baseline, passing the 25% gate. The incompressible fixture missed that gate. It uses 2 MiB of seeded random stdout and 1 MiB of seeded random stderr before terminal framing. Its archive and retained source account for the overlap. The quota and startup failure fixtures each used 20,480 bytes in the candidate through archive, compared with 16,384 bytes after plain capture and archival.

The representative set includes a paced short wake, a tool-heavy wake, a quota refusal and a failed startup. The short wake emits 167 bytes of stdout and 46 bytes of stderr in bursts around idle gaps and a coordinator restart. The noisy wake emits 13,390,956 stdout bytes and 358,446 stderr bytes. Codex emits JSONL, and the noisy fixture models command items whose successive updates repeat accumulated tool output alongside separate diagnostics. Varied IDs and diagnostic records keep some of the text distinct. Its stdout deliberately crosses the existing parser cutoff. Success, retry, quota and startup failure shapes come from `tests/test_providers.py`. This mix is a synthetic replay of those route behaviors.

## Recovery and verification

- All 15 normally closed runs matched both input stream SHA-256 hashes in the logical reader and verified ZIP entries. The replay prints the noisy and incompressible hashes. All modes agreed on outcomes, exit codes and usage, including the noisy cutoff and the recovered success with 10 input and 2 output tokens. Ordinary mail arrived during each noisy run.
- The paced run killed and replaced the coordinator while the native group stayed alive. Both streams accepted a brief offline burst, recovery found its actual arrival time, and the watchdog kept the run active. An accepted finish retried through the ordinary mailbox returned the same receipt. The journal contained one finish, the expected artifact hash and one terminal run receipt. The live and archived mailbox envelopes agreed.
- All three idle runs were interrupted by the watchdog with exit code `-9` and identical verified bytes. The packed logs explicitly reported their missing end markers. After a separate torn-frame injection, startup returned the original 95-byte verified stdout prefix with SHA-256 `e98773be1ca8af82cd7334e12ed3d3c5a0ff87b0c3f04886d8a2b1e76bd62caa`. Both streams were reported incomplete, and archive verification declined publication.
- The replay used the included same-user Darwin process observer because this sandbox blocks setuid `ps`. All 126 transcript, coordinator, provider and archive tests passed with that observer. Independent replay is the next acceptance step.

## Owned sources

| Path | SHA-256 |
| --- | --- |
| `house/run_transcripts.py` | `808890df1c34cf4d5cc2d8aa2256a32f5d79828d34c36d3a3e458d4fcd117578` |
| `house/home.py` | `682d9c6bef3f0c7fc6273e7a702b3ef7131d1b6bfdae126a963e2553218f9764` |
| `house/mailbox_archive.py` | `df93604122dae2127b588e9176fcc099f5b4cfa7231cee474fed2fcd9b010c2a` |
| `scripts/replay_run_transcripts.py` | `a10ddd06d84dfb8c0d2db18980679d9676c32f0325b41b0834b6ad3e4905f1bc` |
| `tests/test_run_transcripts.py` | `a321c06b72395fbad41d3d6f5f16ca20bde5945adf084b9c6e4a41d18357481c` |
