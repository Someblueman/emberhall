# Repair off-thread inbox worker spawn metadata write failures

Task: `inbox-worker-spawn-write-repair` (project `off-thread-inbox-poll-choice`,
idea `off-thread-steward-inbox-poll`).

## What changed

Addresses the independent review rejection of run `66d49e56029247cdadaf8820384ca93b`
(seq `191281` / `191282`) and preserves the census-denied delivery fix:

1. **Gated spawn and atomic metadata cleanup (`house/inbox_worker.py`)**:
   - `_spawn()` creates an `os.pipe()` start gate and passes `--gate <fd>` via
     `pass_fds=(gate_read,)` (matching `house/publication_worker.py`).
   - `main()` blocks on `os.read(args.gate, 2)` and exits `2` without invoking
     `gh` or writing `result.json` unless it receives `b"go"`.
   - `_spawn()` writes `job.json`, writes `state.json`, registers
     `record._inbox_processes[job] = child`, marks `persisted = True`, and only
     then writes `b"go"` to `gate_write`.
   - If `Popen`, `job.json` write, or `state.json` write raises `OSError`,
     `ValueError`, or `subprocess.SubprocessError` before `persisted = True`,
     `gate_write` is closed, `_stop_unreleased_child(child)` sends `SIGKILL`
     (handling `ProcessLookupError`) and reaps the child with `child.wait(timeout=5)`,
     and the failed job directory is removed. No live orphan remains, `state.json`
     stays `idle`, and replacement spawns cannot collide with an untracked fetch.
   - If `os.write(gate_write, b"go")` raises after `persisted = True`,
     `state.json`, `job.json`, the job directory, and `record._inbox_processes[job]`
     remain intact so ownership is retained for cleanup and no duplicate worker
     can be spawned.
2. **Keeper-last process-group stop (`house/inbox_worker.py`)**:
   - `_stop_owned()` selects a tagged keeper (`min(tagged)`) and signals
     untagged descendants first, signaling the keeper only once all other
     members are gone, so killing the Python worker cannot strand a live `gh`
     descendant.
3. **Daughter coordinator shutdown guard (`house/home.py`)**:
   - `Coordinator.close()` checks `daughter is None or daughter["inbox"]` before
     calling `inbox_worker.stop(self.record)`, matching `recover()` and `tick()`.
4. **TDD fault-injection and end-to-end coverage (`tests/test_inbox_worker.py`)**:
   - Added live-child fault-injection tests for both `job.json` and `state.json`
     write `OSError`s verifying the child is stopped and reaped (`poll() is not None`,
     `os.kill(pid, 0)` raises `ProcessLookupError`), `gh` never ran, `state.json`
     stays `idle`, job directory is removed, and a replacement spawn succeeds.
   - Added post-persist gate-write failure test verifying ownership is retained
     and subsequent `tick()` returns `"pending"` without spawning a duplicate.
   - Added keeper-last ordering test for `_stop_owned()`, `--gate` close/go unit
     tests for `main()`, and a real gated subprocess delivery test under denied
     `ps` census.

## Executable 60-poll real-Git staged trial

Ran `python3 evidence/native-residents/inbox-worker-trial-20261226.py` on two
fresh temporary Git-backed houses with a fake `gh` sleeping 1.0 s per API call
(2.0 s per fetch), 60 polls per arm, worker arm with `_members` raising
`PermissionError("census denied")` and a 1.0 s poll cadence:

| Metric | Baseline (sync) | Worker (off-thread) | Change |
| --- | ---: | ---: | ---: |
| Total inbox blocking (60 polls) | 129.5027 s | 0.1580 s | -99.88% |
| Per-poll p50 | 2.1529 s | 1.728 ms | -99.92% |
| Per-poll p95 | 2.2831 s | 3.968 ms | -99.83% |
| Light pickup probe (p95 / max) | — | 1.034 ms / 1.366 ms | — |

- Spawns: `15` real gated subprocesses; `final_status: "idle"`.
- Parity: `true` — both arms accepted the exact same two authenticated Steward
  requests (`github-issue-1001-4ef18b99af3a3d3b`,
  `github-comment-2001-06d1ab3b1ceaec7e`), excluding issue #1, PRs, non-owner
  issues, `VETO`, and notice comments, and the worker wrote its `house-inbox-v1`
  cursor receipt.
- Privacy: `true` — every worker argv carried only `--repo`, `--since`, `--job`,
  `--out`, and `--gate` (no journal paths, tokens, or private room paths).

## Verification runs

- Focused inbox suite (`tests/test_inbox_worker.py`, `tests/test_inbox.py`,
  `tests/test_inbox_last_cursor.py`): 30/30 OK (9.294 s).
- `tests/test_review_keeping_up.py`: 49/49 OK (10.015 s).
- `tests/test_publication_worker.py`: 9 tests, OK (3 passed, 6 skipped, 1.061 s).
- `tests/test_home_bounded_readers.py`, `tests/test_home_service_trace.py`,
  `tests/test_home_work.py`: 64/64 OK (49.992 s).
- `tests/test_daughter_home.py`: 16/16 OK (112.712 s).
- `tests/test_review_loop.py`, `tests/test_review_install.py`: 49/49 OK (130.837 s).
- `tests/test_home.py`: 39/39 OK (72.244 s).
- Staged `.pyz` zipapp exercise (packing `house/` into a temporary `runtime.pyz`,
  importing `house.inbox` and `house.inbox_worker` from the archive with
  `_members` raising `PermissionError` across two hourly polls): `ZIPAPP_EXERCISE_OK`.

## Post-install archive exercise

After independent review, integration, and coordinator activation, run against
the installed runtime archive (verifying its SHA-256 from the activation receipt):

```sh
python3 -I - "$runtime_archive" "$runtime_sha256" "evidence/native-residents/inbox-worker-trial-20261226.py" <<'PY'
import hashlib, os, runpy, sys, tempfile, time
from pathlib import Path
from unittest.mock import patch

archive, expected, fixture_path = sys.argv[1:]
archive = Path(archive).resolve(strict=True)
assert hashlib.sha256(archive.read_bytes()).hexdigest() == expected
sys.path.insert(0, str(archive))
from house import inbox, inbox_worker
from house.council import OWNER_ID

assert str(archive) in Path(inbox_worker.__file__).resolve().as_posix()
fixture = runpy.run_path(fixture_path)
with tempfile.TemporaryDirectory(prefix="installed-inbox-") as tmp:
    root = Path(tmp)
    record = fixture["make_record"](root)
    fixture["make_fake_gh"](root / "bin", OWNER_ID, delay=0.0)
    env_path = str(root / "bin") + os.pathsep + os.environ.get("PATH", "")
    with patch.dict(os.environ, {"PATH": env_path}), \
         patch.object(inbox_worker, "_members", side_effect=PermissionError("census denied")) as census:
        for hour in (0, 1):
            started = time.time() + hour * 3601
            with patch.object(inbox.time, "time", return_value=started):
                assert inbox.poll(record) == {"accepted": []}
            state = inbox_worker.read_state(record)
            child = record._inbox_processes[state["job_id"]]
            assert child.wait(timeout=15) == 0
            result = inbox.poll(record)
            assert len(result["accepted"]) == (2 if hour == 0 else 0), result
            assert inbox_worker.read_state(record)["status"] == "idle"
        census.assert_not_called()
print("INSTALLED_ARCHIVE_EXERCISE_OK")
PY
```

## Deliverable SHA-256 digests

- `house/home.py`: `1d568ec11d4549f893f67412d13bf75851313b29103d8031a937229974e68d62`
- `house/inbox.py`: `c1c5616bf887f46a87d5175400bc94054f2bb12af3d3a2250138be802fbcb761`
- `house/inbox_worker.py`: `30088c9789ea64679b7e4bb88f950ca22528c78ae38d0e3e312568f1b2cd3fb8`
- `tests/test_inbox_last_cursor.py`: `9b5feed3f8d85d6c14a11fa47d25938e1e3095fa9180e58cf5318df82ae687c2`
- `tests/test_inbox_worker.py`: `c515f52037b1496f79617f4e980bcfb63792ce330b7c06f3596c91d20006d46b`
- `tests/test_review_keeping_up.py`: `61a7daee129dd4c9a40d3aa98aaaa505e8565db96e51d7125a3ed54bba589845`
- `evidence/native-residents/inbox-worker-trial-20261226.py`: `09a5ffff540243aff290bcb61833336775e5bdcf24093430c2128bd5f7ce43aa`
