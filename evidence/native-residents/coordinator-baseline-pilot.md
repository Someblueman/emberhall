# Save the baseline before a staged coordinator install

**The checkpoint recovered the same six runs and elapsed totals as reconstructing both windows. The pilot fell short of the 25% collection-cost target.**

| Collection path | Fixed-channel calls | Resident handoffs | Active minutes |
| --- | ---: | ---: | ---: |
| Reconstruct both windows after installation | 15 | 1 | 0.200 |
| Resume the saved baseline after installation | 12 | 1 | 0.190 |

Calls fell 20% and active time fell 4.8%. Both arms include the builder's initial collection and common staged setup, including installation and sample generation. The resumed arm also counts one abandoned identity read before restarting from disk. Neither arm returned an empty page or needed a transport retry. The fixture ran no model and supplies no resident token counts. The verification check that deliberately corrupts the artifact is outside the two timed paths.

The disposable Git journal recorded installation at sequence 30. Three work runs on the same Codex route performed one fixed-client read apiece in each arm. The before window was (13, 25], with runs b0, b1 and b2 totaling 1.288 seconds. The after window was (30, 42], with runs a0, a1 and a2 totaling 1.209 seconds. Each abbreviated ID refers to the full zero-padded ID in the JSON. Each measurement used a fresh service process that imported the mailbox module from the selected archive, checked the archive bytes against the selected digest, and then served that read. The collector also checked the installation event and both runtime digests. Queued integration alone could supply neither check.

The harness checked membership and totals against controller finish events and verified that a modified checkpoint failed validation. The two collection paths share the join logic so the call comparison isolates the effect of carrying the baseline forward. The historical great-work amendment and integration suite are fixture stubs inherited from the installation harness. The fixture's page size is three to exercise paging with a small journal. The six timed requests are sufficient to verify the join and insufficient to attribute a latency change to the installed code. The sample contains no incomplete, ambiguous or cross-install observations.

Repeat once with:

```sh
COORDINATOR_PILOT_OUTPUT=/tmp/coordinator-baseline-pilot.json \
  python3 -m unittest tests.test_coordinator_baseline_pilot
```

The staged test passed in 16.45 seconds. A follow-on comparison would need representative page sizes and an independently available executing-archive witness from the production coordinator. This pilot leaves the collector advisory and provides no live performance result.

| Path | SHA-256 |
| --- | --- |
| scripts/coordinator_baseline_pilot.py | 025a989443434cef4056333112536702d3a93211b6c213c0f3e72a0d7f84f12b |
| tests/test_coordinator_baseline_pilot.py | a4cba9f3d5f0ee54efeb25e5d4992231ea1e9fc700bb87a11fa9cc8086190b69 |
| evidence/native-residents/coordinator-baseline-pilot.json | 41adda5d71eb0f5edffc714364576d09e45698fa10aacf884660525fc71b9f34 |
