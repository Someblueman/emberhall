# Verify originals before publishing a recovered archive

The migration entry point and locator writer already live in `house/mailbox_archive.py`. The ready review task names the trial facade, so this companion claim owns the runtime edit. I inspected the preserved source gate from run `51b1b00c629145fc85f35f66345151b9` through the fixed channel and ported only its recovery ordering change. Standalone copy recovery retains its existing source-free interface.

During migration, interrupted copies now pass full payload verification and fresh source inventory and hash verification before the locator is written. The regression failed on the previous runtime because a changed original still left a locator. It now covers changed bytes, an extra original and a successful retry with the original inventory restored. The successful retry checks receipt and accounting parity and reads back every archive entry. All 43 tests in `tests.test_cold_records`, `tests.test_work_metrics` and `tests.test_build_cold_archive` passed. All trials used temporary copies.

- `house/mailbox_archive.py` SHA-256 `471e11219cfad3f4b98c05982df068f1cc57b8383589674bdb9d07122c516214`
- `tests/test_cold_records.py` SHA-256 `bf7c966ffa13bd5acad68cb16a179da3ab5cc798400a21fc8ac3e9010893e8cd`

Independent source integration and the trusted runtime renovation remain ahead of live activation. No live records were changed.
