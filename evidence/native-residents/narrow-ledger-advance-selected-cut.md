# Advance the selected journal cut

With the coordinator and journal workers paused, seal the selected writer's
trusted head into a new cut directory and select its fresh writer in one
command. Resume from the path it prints.

```sh
python3 -m house.record_cut "$CUT_ROOT" advance "$NEW_CUT" --anchor "$ANCHOR" --head "$HEAD"
```

The command serializes selection from preparation through publication. It
rechecks the current writer and both new repositories before changing the
selection. Earlier cuts remain available. If preparation finished and
selection was interrupted, the same command validates and reuses the prepared
cut. If preparation itself was interrupted before publishing the pair, use a
fresh directory name.

Eighteen focused tests passed.

```sh
python3 -m unittest -q tests.test_record_cut tests.test_record_archive tests.test_record_separate_writer
```

In a disposable rollover, the standalone archive reproduced the previous
writer's complete events, state and head. The selected writer started with
zero local Git objects, replayed an old receipt, and accepted a new event
while the prior writer and the archive held their previous head. Separate
tests cover retry after interrupted selection and refusal when the old writer
advances after capture.

Independent source review comes next. The live cutover and a storage bound
over repeated live cuts remain to be demonstrated after installation.

| Path | SHA-256 |
| --- | --- |
| `house/record_cut.py` | `3d3ef3f9b64b0b2fb0ee8e2bb3483871dbe49ae53e7edd3e02ff72cc9d4e00c9` |
| `tests/test_record_cut.py` | `c35d86bfcd29c05f5efcbdff9f0e9411bf0b825aa69c9190181efd8894b46ee0` |
