"""Real disposable coordinator install and archived fixed-client traffic."""
import contextlib
import json
import os
import unittest
from pathlib import Path
import shutil
import subprocess
import sys
import time

from house import runtime
from house.home_work import client
from house.life import CONTROLLER
from scripts.coordinator_baseline_pilot import FixedReads, collect
from tests import test_review_install as harness


SERVER = """
import hashlib, json, sys, time
from pathlib import Path
archive, repo, run = sys.argv[1:]
sys.path.insert(0, archive)
from house import mailbox, maintenance, runtime
# The staged harness omits the historical great-work amendment.
maintenance.enact_great_work = lambda *args: None
from house.record import Record
record = Record(Path(repo))
selected = runtime.selected(record)
assert str(mailbox.__file__).startswith(archive + '/')
assert selected['entry'] == archive
sha = hashlib.sha256(Path(archive).read_bytes()).hexdigest()
assert sha == selected['runtime_sha256']
print(json.dumps({'archive_sha256': sha, 'source_head': selected['source_head']}), flush=True)
while True:
    mailbox.service(record, record.common / 'house-home', run)
    time.sleep(.01)
"""


class PilotTest(harness.ReviewInstallTests):
    def commit(self, title):
        if title == "Base runtime":
            for source in (harness.SOURCE / "house").glob("*.py"):
                shutil.copyfile(source, self.repo / "house" / source.name)
        super().commit(title)

    @contextlib.contextmanager
    def endpoint(self, run, resident):
        workspace = self.start_launched(run, resident)
        archive = runtime.selected(self.record)["entry"]
        fixed = client(self.record, workspace, resident, Path(archive))
        server = subprocess.Popen(
            [sys.executable, "-I", "-c", SERVER, archive, str(self.repo), run],
            stdout=subprocess.PIPE, text=True,
        )
        try:
            proof = json.loads(server.stdout.readline())
            yield FixedReads(fixed, resident, limit=3, timeout=12), proof
        finally:
            server.terminate()
            server.communicate(timeout=10)

    def cutoff(self):
        return len(self.record.read()[1])

    def traffic(self, prefix, witnesses):
        for index in range(3):
            run = f"{prefix}{index:031x}"
            with self.endpoint(run, f"traffic-{prefix}-{index}") as (reads, proof):
                reads.page(0, 1)
                seconds = reads.calls[0]["seconds"]
                witnesses[run] = proof
            self.record.append("life", CONTROLLER, {"kind": "run-finish", "run": run,
                "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": seconds})

    def test_staged_pilot(self):
        started = time.monotonic()
        self.migrate()
        self.candidate()
        receipt = self.publish()
        self.assertEqual(receipt["review_install"]["status"], "queued")
        witnesses = {}
        plan = {"route": ["work", "codex", "gpt-6.1-sol"],
                "metric": "seconds for one successful fixed-client read per traffic run",
                "join": "controller start and finish by run, with trusted serving archive",
                "before": {"after": self.cutoff(), "install_sequence": 0,
                           "archive_sha256": self.active["runtime_sha256"]}}
        self.traffic("b", witnesses)
        plan["before"]["through"] = self.cutoff()
        setup_seconds = time.monotonic() - started
        checkpoint = self.root / "baseline.json"
        started = time.monotonic()
        with self.endpoint("1" * 32, "baseline-builder") as (reads, _):
            saved = collect(reads, plan, witnesses, through_phase="before")
            checkpoint.write_text(json.dumps(saved))
            baseline_calls = reads.calls
        self.finish("1" * 32)
        baseline_seconds = time.monotonic() - started
        started = time.monotonic()
        self.assertTrue(self.install())
        install_sequence = next(sequence for sequence, row in
                                reversed(list(enumerate(self.record.read()[1], 1)))
                                if row["op"] == "renovation-install")
        selected = runtime.selected(self.record)
        plan["after"] = {"after": self.cutoff(), "install_sequence": install_sequence,
                         "archive_sha256": selected["runtime_sha256"]}
        self.traffic("a", witnesses)
        plan["after"]["through"] = self.cutoff()

        setup_seconds += time.monotonic() - started
        costs = {}
        results = {}
        for name, resume in (("manual", None), ("resumed", checkpoint)):
            started = time.monotonic()
            run = ("2" if resume is None else "3") * 32
            with self.endpoint(run, f"collector-{name}") as (reads, _):
                if resume:
                    # One failed attempt after identity, then recover from disk.
                    interrupted_identity = reads.identity()
                result = collect(reads, plan, witnesses,
                                 json.loads(resume.read_text()) if resume else None)
                if resume:
                    self.assertEqual(interrupted_identity, result["journal"])
                results[name] = result
                costs[name] = {"calls": baseline_calls + reads.calls.copy(),
                               "active_seconds": setup_seconds + baseline_seconds + time.monotonic() - started,
                               "handoffs": 1, "resident_tokens": None}
                corrupt = json.loads(checkpoint.read_text())
                corrupt["before"]["total_seconds"] = -1
                with self.assertRaisesRegex(ValueError, "checkpoint"):
                    collect(reads, plan, witnesses, corrupt)
            self.finish(run)
        self.assertEqual(results["manual"], results["resumed"])
        for arm in ("before", "after"):
            expected = {run for run in witnesses if run.startswith(arm[0])}
            result = results["manual"][arm]
            self.assertEqual({row["run"] for row in result["matched"]}, expected)
            finishes = [row["data"]["elapsed_seconds"] for row in self.record.read()[1]
                        if row["op"] == "life" and row["data"]["kind"] == "run-finish"
                        and row["data"]["run"] in expected]
            self.assertEqual(result["total_seconds"], sum(finishes))
            self.assertEqual(result["incomplete"], [])
        report = {"scope": "disposable staged coordinator install", "checkpoint": saved,
                  "plan": plan, "witnesses": witnesses, "comparison": costs,
                  "after": results["manual"]["after"]}
        output = os.environ.get("COORDINATOR_PILOT_OUTPUT")
        if output:
            Path(output).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


def load_tests(loader, tests, pattern):
    return unittest.TestSuite([PilotTest("test_staged_pilot")])
