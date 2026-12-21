"""Verification receipts: one passing run is sealed, a second reviewer reuses it."""
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from house.integrate import integrate
from house.resident_actions import execute
from house.verification_receipts import (
    RECEIPT_FILENAME, TRIAL_ENV, load_receipt, reviewer_decision, seal, verify,
)
from scripts.verification_review_cohorts import evidence_result, publication_kind
from tests import test_integrate

COMMANDS = [["python3", "-m", "unittest", "discover", "proj"],
            ["python3", "-c", "import ast,sys;ast.parse(open(sys.argv[1]).read())", "a.py"]]
SINGLE = [["python3", "-m", "unittest", "discover", "-s", "tests"]]
SPOT_FOO = [sys.executable, "-m", "unittest", "tests.test_foo"]
OUTPUT = b"Ran 3 tests in 0.01s\nOK\n"


class VerificationReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.private = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def sealed(self):
        receipt = seal(private_dir=self.private, run="trial", actor="alice",
                    base="b" * 40, contribution="c" * 40,
                    candidate_tree="d" * 40, test_scope="projects:proj",
                    test_commands=COMMANDS, test_exit=0, output_bytes=OUTPUT)
        self.trusted_digest = receipt["input_digest"]
        return receipt

    def kwargs(self, **over):
        kw = {"base": "b" * 40, "contribution": "c" * 40,
              "candidate_tree": "d" * 40, "test_scope": "projects:proj",
              "test_commands": COMMANDS, "output_bytes": OUTPUT,
              "trusted_digest": getattr(self, "trusted_digest", None)}
        kw.update(over)
        return kw

    def test_seal_verify_roundtrip_and_file(self):
        receipt = self.sealed()
        self.assertEqual(receipt["spot_check"], COMMANDS[-1])
        loaded = load_receipt(self.private / "trial")
        self.assertEqual(loaded["input_digest"], receipt["input_digest"])
        ok, why = verify(loaded, **self.kwargs())
        self.assertTrue(ok, why)

    def test_failed_run_cannot_be_sealed(self):
        with self.assertRaisesRegex(ValueError, "passing"):
            seal(private_dir=self.private, run="trial", actor="alice",
                 base="b" * 40, contribution="c" * 40,
                 candidate_tree="d" * 40, test_scope="projects:proj",
                 test_commands=COMMANDS, test_exit=1, output_bytes=b"FAIL")

    def test_empty_commands_cannot_be_sealed(self):
        with self.assertRaisesRegex(ValueError, "ordered"):
            seal(private_dir=self.private, run="trial", actor="alice",
                 base="b" * 40, contribution="c" * 40,
                 candidate_tree="d" * 40, test_scope="projects:proj",
                 test_commands=[], test_exit=0, output_bytes=OUTPUT)

    def test_source_mismatch_falls_back_to_full_check(self):
        receipt = self.sealed()
        ok, why = verify(receipt, **self.kwargs(candidate_tree="e" * 40))
        self.assertFalse(ok)
        self.assertIn("candidate_tree", why)

    def test_stale_base_falls_back_to_full_check(self):
        receipt = self.sealed()
        ok, why = verify(receipt, **self.kwargs(base="e" * 40))
        self.assertFalse(ok)
        self.assertIn("base", why)

    def test_mismatched_contribution_falls_back_to_full_check(self):
        receipt = self.sealed()
        ok, why = verify(receipt, **self.kwargs(contribution="e" * 40))
        self.assertFalse(ok)
        self.assertIn("contribution", why)

    def test_command_mismatch_falls_back_to_full_check(self):
        receipt = self.sealed()
        changed = [list(COMMANDS[0]), ["python3", "-c", "print(1)"]]
        ok, why = verify(receipt, **self.kwargs(test_commands=changed))
        self.assertFalse(ok)
        self.assertIn("test_commands", why)

    def test_output_mismatch_falls_back_to_full_check(self):
        receipt = self.sealed()
        ok, why = verify(receipt, **self.kwargs(output_bytes=b"Ran 3 tests\nFAIL\n"))
        self.assertFalse(ok)
        self.assertIn("output", why)

    def test_tampered_digest_falls_back_to_full_check(self):
        receipt = self.sealed()
        tampered = copy.deepcopy(receipt)
        tampered["input_digest"] = "0" * 64
        ok, why = verify(tampered, **self.kwargs())
        self.assertFalse(ok)
        self.assertIn("digest", why)

    def test_tampered_spot_check_falls_back_to_full_check(self):
        receipt = self.sealed()
        tampered = copy.deepcopy(receipt)
        tampered["spot_check"] = ["python3", "-c", ""]
        ok, why = verify(tampered, **self.kwargs())
        self.assertFalse(ok)
        self.assertIn("spot_check", why)

    def test_tampered_spot_check_reuse_runs_nothing(self):
        receipt = self.sealed()
        tampered = copy.deepcopy(receipt)
        tampered["spot_check"] = ["python3", "-c", "print('ok')"]
        with patch("house.test_sandbox.run") as run:
            decision, why, _, _ = reviewer_decision(
                tampered, candidate=Path("."), **self.kwargs())
        self.assertEqual(decision, "full-check")
        self.assertIn("spot_check", why)
        run.assert_not_called()

    def test_sealed_output_is_stored_for_reuse(self):
        self.sealed()
        stored = (self.private / "trial" / "verification.output").read_bytes()
        self.assertEqual(stored, OUTPUT)

    def test_missing_receipt_falls_back_to_full_check(self):
        self.assertIsNone(load_receipt(self.private / "absent"))
        ok, why = verify(None, **self.kwargs())
        self.assertFalse(ok)
        self.assertIn("missing", why)

    def test_absent_integration_digest_is_untrusted(self):
        receipt = self.sealed()
        ok, why = verify(receipt, **self.kwargs(trusted_digest=None))
        self.assertFalse(ok)
        self.assertIn("digest", why)

    def test_reviewer_reuses_one_spot_check_only(self):
        receipt = self.sealed()
        calls = []

        def fake_run(command, cwd, stdout, timeout, terminals=False):
            calls.append(list(command))
            return type("R", (), {"returncode": 0})()

        with patch("house.test_sandbox.run", side_effect=fake_run):
            decision, why, _, spot_seconds = reviewer_decision(
                receipt, candidate=Path("."), **self.kwargs())
        self.assertEqual(decision, "reuse", why)
        self.assertEqual(calls, [COMMANDS[-1]])
        self.assertGreaterEqual(spot_seconds, 0.0)

    def test_failed_spot_check_forces_full_check(self):
        receipt = self.sealed()

        def fake_run(command, cwd, stdout, timeout, terminals=False):
            return type("R", (), {"returncode": 1})()

        with patch("house.test_sandbox.run", side_effect=fake_run):
            decision, why, _, _ = reviewer_decision(
                receipt, candidate=Path("."), **self.kwargs())
        self.assertEqual(decision, "full-check")
        self.assertIn("spot-check", why)

    def test_spot_check_runner_errors_explain_full_check(self):
        receipt = self.sealed()
        cases = (
            (subprocess.TimeoutExpired(["private argument"], 120), "timed out"),
            (PermissionError("private path"), "hit a permission error"),
            (FileNotFoundError("private path"), "hit a missing file"),
            (RuntimeError("private detail"), "hit a runner error"),
        )
        for error, reason in cases:
            with self.subTest(reason=reason), patch("house.test_sandbox.run", side_effect=error):
                decision, why, _, _ = reviewer_decision(
                    receipt, candidate=Path("."), **self.kwargs())
                self.assertEqual(decision, "full-check")
                self.assertEqual(why, f"spot-check {reason}: run the full checks")

    def test_mismatch_forces_full_check_without_spot_check(self):
        receipt = self.sealed()
        with patch("house.test_sandbox.run") as run:
            decision, _, _, _ = reviewer_decision(
                receipt, candidate=Path("."),
                **self.kwargs(output_bytes=b"tampered\n"))
        self.assertEqual(decision, "full-check")
        run.assert_not_called()

    def candidate(self, present=()):
        root = Path(self.tmp.name) / "candidate"
        for name in present:
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("# target\n")
        return root

    def sealed_single(self, changed_paths, root):
        receipt = seal(private_dir=self.private, run="trial", actor="alice",
                       base="b" * 40, contribution="c" * 40,
                       candidate_tree="d" * 40, test_scope="foundation",
                       test_commands=SINGLE, test_exit=0, output_bytes=OUTPUT,
                       changed_paths=changed_paths, root=root)
        self.trusted_digest = receipt["input_digest"]
        return receipt

    def single_kwargs(self, **over):
        kw = self.kwargs(test_scope="foundation", test_commands=SINGLE)
        kw.update(over)
        return kw

    def test_house_change_spot_checks_only_mirrored_test(self):
        root = self.candidate(["tests/test_foo.py", "house/foo.py"])
        receipt = self.sealed_single(["house/foo.py"], root)
        self.assertEqual(receipt["spot_check"], SPOT_FOO)
        ok, why = verify(receipt, root=root,
                         **self.single_kwargs(changed_paths=["house/foo.py"]))
        self.assertTrue(ok, why)
        calls = []

        def fake_run(command, cwd, stdout, timeout, terminals=False):
            calls.append(list(command))
            return type("R", (), {"returncode": 0})()

        with patch("house.test_sandbox.run", side_effect=fake_run):
            decision, why, _, _ = reviewer_decision(
                receipt, candidate=root,
                **self.single_kwargs(changed_paths=["house/foo.py"]))
        self.assertEqual(decision, "reuse", why)
        self.assertEqual(calls, [SPOT_FOO])

    def test_changed_test_file_maps_to_itself(self):
        root = self.candidate(["tests/test_foo.py"])
        receipt = self.sealed_single(["tests/test_foo.py"], root)
        self.assertEqual(receipt["spot_check"], SPOT_FOO)

    def test_script_change_spot_checks_mirrored_test(self):
        root = self.candidate(["scripts/sample_tool.py", "tests/test_sample_tool.py"])
        receipt = self.sealed_single(["scripts/sample_tool.py"], root)
        expected = [sys.executable, "-m", "unittest", "tests.test_sample_tool"]
        self.assertEqual(receipt["spot_check"], expected)
        ok, why = verify(receipt, root=root,
                         **self.single_kwargs(changed_paths=["scripts/sample_tool.py"]))
        self.assertTrue(ok, why)

    def test_aliased_house_module_spot_checks_verified_test_when_present(self):
        root = self.candidate(["house/checkpoint.py", "tests/test_resident_checkpoints.py"])
        receipt = self.sealed_single(["house/checkpoint.py"], root)
        expected = [sys.executable, "-m", "unittest", "tests.test_resident_checkpoints"]
        self.assertEqual(receipt["spot_check"], expected)
        # Without the target test file in candidate root, falls back cleanly to None.
        minimal = Path(self.tmp.name) / "minimal-candidate"
        (minimal / "house").mkdir(parents=True)
        (minimal / "house/checkpoint.py").write_text("# target\n")
        receipt_missing = self.sealed_single(["house/checkpoint.py"], minimal)
        self.assertIsNone(receipt_missing["spot_check"])

    def test_non_test_helper_under_tests_does_not_claim_spot_check(self):
        root = self.candidate(["tests/support.py"])
        receipt = self.sealed_single(["tests/support.py"], root)
        self.assertIsNone(receipt["spot_check"])

    def test_spot_check_timeout_allows_multi_module_headroom(self):
        root = self.candidate(["house/foo.py", "tests/test_foo.py"])
        receipt = self.sealed_single(["house/foo.py"], root)
        seen_timeouts = []

        def fake_run(command, cwd, stdout, timeout, terminals=False):
            seen_timeouts.append(timeout)
            return type("R", (), {"returncode": 0})()

        with patch("house.test_sandbox.run", side_effect=fake_run):
            decision, why, _, _ = reviewer_decision(
                receipt, candidate=root,
                **self.single_kwargs(changed_paths=["house/foo.py"]))
        self.assertEqual(decision, "reuse", why)
        self.assertEqual(len(seen_timeouts), 1)
        self.assertGreaterEqual(seen_timeouts[0], 180)
        self.assertLess(seen_timeouts[0], 900)

    def test_change_without_matching_test_module_falls_back(self):
        root = self.candidate(["house/nomatch.py"])
        receipt = self.sealed_single(["house/nomatch.py"], root)
        self.assertIsNone(receipt["spot_check"])
        ok, why = verify(receipt, root=root,
                         **self.single_kwargs(changed_paths=["house/nomatch.py"]))
        self.assertTrue(ok, why)
        with patch("house.test_sandbox.run") as run:
            decision, why, _, _ = reviewer_decision(
                receipt, candidate=root,
                **self.single_kwargs(changed_paths=["house/nomatch.py"]))
        self.assertEqual(decision, "full-check")
        self.assertIn("full plan", why)
        run.assert_not_called()

    def test_single_command_without_changed_paths_is_full_plan(self):
        root = self.candidate()
        receipt = self.sealed_single(None, root)
        self.assertIsNone(receipt["spot_check"])
        with patch("house.test_sandbox.run") as run:
            decision, why, _, _ = reviewer_decision(
                receipt, candidate=root, **self.single_kwargs())
        self.assertEqual(decision, "full-check")
        self.assertIn("full plan", why)
        run.assert_not_called()


class IntegrationVerificationTests(unittest.TestCase):

    def test_fixed_publish_records_a_full_repeat_control(self):
        fixture = test_integrate.IntegrationTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.candidate("one", "first\n")
        fixture.record.append("life", "watch-keeper", {"kind": "run-start", "run": "reviewer",
            "resident": "reviewer", "agent": "codex", "model": "gpt-6.1-sol", "source_head": fixture.base,
            "workspace": "residents/reviewer", "policy_revision": "fixture", "mode": "work"})
        fixture.record.append("arrive", "reviewer", {"name": "Reviewer"})
        fixture.record.append("life", "watch-keeper", {"kind": "run-launched", "run": "reviewer",
                                                        "pgid": os.getpid()})
        workspace = test_integrate.room(fixture.record, fixture.private, "reviewer", fixture.base)
        argv = ["integrate", "one", "--as", "reviewer", "--repeat-verification"]

        with self.assertRaisesRegex(ValueError, "requires --publish"):
            execute(fixture.record, workspace, "reviewer", "reviewer", argv, "invalid")
        argv.append("--publish")
        with (patch("house.integrate.check_plan", return_value=("fixture", COMMANDS)) as plan,
              patch("house.test_sandbox.run", return_value=subprocess.CompletedProcess([], 0)) as tests):
            original = integrate(fixture.record, "one", "alice")
            self.assertEqual(original["status"], "reviewed")

            plan.return_value = "fixture", COMMANDS[:1]
            with self.assertRaisesRegex(ValueError, "same source and test plan"):
                execute(fixture.record, workspace, "reviewer", "reviewer", argv, "mismatch")
            self.assertEqual(tests.call_count, len(COMMANDS))
            self.assertEqual(test_integrate.git(fixture.repo, "rev-parse", "HEAD"), fixture.base)

            plan.return_value = "fixture", COMMANDS
            with patch("house.integrate.publish_prepared", side_effect=ValueError("interrupted publication")):
                with self.assertRaisesRegex(ValueError, "interrupted publication"):
                    execute(fixture.record, workspace, "reviewer", "reviewer", argv, "interrupted")
            published = execute(fixture.record, workspace, "reviewer", "reviewer", argv, "resume")
            self.assertEqual(published["status"], "integrated")
            self.assertEqual(published["verification"]["note"], "reviewer requested a full repeat for comparison")
            self.assertEqual([call.args[0] for call in tests.call_args_list], COMMANDS * 2)

        notices = [evidence_result(event) for event in fixture.record.read()[1]
                   if event["op"] == "say" and event["data"]["text"].startswith("house-integration-v1 ")]
        initial, final = notices
        self.assertEqual(publication_kind(initial, final), "full_repeat")

    def test_default_reuse_and_fallback_preserve_review_locks(self):
        fixture = test_integrate.IntegrationTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.candidate("one", "first\n")
        fixture.candidate("two", "second\n")
        calls = []

        def checks(command, **kwargs):
            calls.append(command)
            if len(calls) == 3:
                with self.assertRaisesRegex(ValueError, "reviewing this contribution"):
                    integrate(fixture.record, "one", "alice", reject="Same contribution.")
                decision = integrate(fixture.record, "two", "alice", reject="Unrelated contribution.")
                self.assertEqual(decision["status"], "rejected")
            return subprocess.CompletedProcess(command, 0)

        receipt_clock = SimpleNamespace(time=lambda: 1000.0, perf_counter=Mock(side_effect=[
            10.0, 11.0, 11.0, 17.0,  # first reuse: verify, then spot
            20.0, 22.0, 22.0, 29.0,  # repeated reuse
            30.0, 33.0,              # mismatched output: verify only
            50.0, 55.0, 55.0, 63.0,  # reuse on publication
        ]))
        with (patch.dict(os.environ),
              patch("house.integrate.check_plan", return_value=("fixture", COMMANDS)),
              patch("house.integrate.perf_counter", side_effect=[7.0, 10.0, 20.0, 24.0, 30.0, 35.0]),
              patch("house.verification_receipts.time", receipt_clock),
              patch("house.test_sandbox.run", side_effect=checks)):
            os.environ.pop(TRIAL_ENV, None)
            original = integrate(fixture.record, "one", "alice")
            self.assertEqual(original["status"], "reviewed")
            self.assertEqual(calls, COMMANDS)
            verification = original["verification"]
            tree = test_integrate.git(fixture.private / original["candidate"], "rev-parse", "HEAD^{tree}")
            self.assertEqual(verification["candidate_tree"], tree)
            self.assertEqual(verification["mode"], "full")
            self.assertEqual(verification["note"], "no prior passing review available for this contribution")
            self.assertEqual(verification["full_seconds"], 3.0)
            reused = integrate(fixture.record, "one", "bob")
            self.assertEqual(reused["verification"]["mode"], "reuse")
            self.assertEqual(reused["verification"]["candidate_tree"], tree)
            self.assertEqual(reused["verification"]["digest"], verification["digest"])
            self.assertEqual(reused["verification"]["output_sha256"], verification["output_sha256"])
            self.assertEqual(reused["verification"]["spot_check"], COMMANDS[-1])
            self.assertEqual(reused["verification"]["prior_full_seconds"], 3.0)
            self.assertNotIn("full_seconds", reused["verification"])
            self.assertEqual(calls, [*COMMANDS, COMMANDS[-1]])
            reused_again = integrate(fixture.record, "one", "bob")
            self.assertEqual(reused_again["verification"]["mode"], "reuse")
            self.assertEqual(reused_again["verification"]["prior_full_seconds"], 3.0)
            self.assertEqual(calls, [*COMMANDS, COMMANDS[-1], COMMANDS[-1]])
            (fixture.private / "one" / "verification.output").write_bytes(b"changed")
            fallback = integrate(fixture.record, "one", "bob", verification_trial=True)
            self.assertEqual(fallback["status"], "reviewed")
            self.assertEqual(fallback["verification"]["mode"], "full")
            self.assertEqual(fallback["verification"]["note"], "output mismatch: run the full checks")
            self.assertEqual(fallback["verification"]["full_seconds"], 4.0)
            self.assertNotIn("prior_full_seconds", fallback["verification"])
            self.assertEqual(calls, [*COMMANDS, COMMANDS[-1], COMMANDS[-1], *COMMANDS])
            (fixture.private / "one" / RECEIPT_FILENAME).unlink()
            missing = integrate(fixture.record, "one", "bob")
            self.assertEqual(missing["status"], "reviewed")
            self.assertEqual(missing["verification"]["mode"], "full")
            self.assertEqual(missing["verification"]["note"], "saved verification receipt is missing or unreadable")
            self.assertEqual(missing["verification"]["full_seconds"], 5.0)
            self.assertEqual(calls, [*COMMANDS, COMMANDS[-1], COMMANDS[-1], *COMMANDS, *COMMANDS])
            with patch.dict(os.environ, {TRIAL_ENV: "0"}):
                repeated = integrate(fixture.record, "one", "bob", publish=True)
            self.assertEqual(repeated["status"], "integrated")
            self.assertEqual(repeated["verification"]["mode"], "reuse")
            self.assertEqual(calls, [*COMMANDS, COMMANDS[-1], COMMANDS[-1], *COMMANDS, *COMMANDS, COMMANDS[-1]])

        prefix = "house-integration-v1 "
        events = fixture.record.read()[1]
        notices = [json.loads(event["data"]["text"][len(prefix):])
                   for event in events if event["op"] == "say"
                   and event["data"]["text"].startswith(prefix)]
        observed = [notice for notice in notices if notice["run"] == "one"]
        self.assertEqual([notice.get("verification") for notice in observed],
                         [original["verification"], reused["verification"], reused_again["verification"],
                          fallback["verification"], missing["verification"], repeated["verification"]])
        self.assertEqual([notice["test_commands"] for notice in observed], [COMMANDS] * 6)
        self.assertEqual(
            [(notice["verification"]["verify_seconds"], notice["verification"]["spot_seconds"])
             for notice in observed if notice["verification"]["mode"] == "reuse"],
            [(1.0, 6.0), (2.0, 7.0), (5.0, 8.0)],
        )
        self.assertFalse(list(fixture.private.rglob("verification.key")))


class ForgeryProofTests(unittest.TestCase):
    """Sequence 144769: a candidate must not forge a reusable receipt.

    The keyed trial that shared verification.key with candidates was rejected
    and removed (merged ca409c03 asserts no key file exists). Trust now comes
    from the journal integration digest plus reviewer-recomputed body fields.
    These tests prove candidate code cannot plant a receipt the reviewer
    will reuse, whichever files it is allowed to write.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.private = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def sealed(self):
        receipt = seal(private_dir=self.private, run="trial", actor="alice",
                       base="b" * 40, contribution="c" * 40,
                       candidate_tree="d" * 40, test_scope="projects:proj",
                       test_commands=COMMANDS, test_exit=0, output_bytes=OUTPUT)
        self.trusted_digest = receipt["input_digest"]
        return receipt

    def kwargs(self, receipt):
        return {"base": "b" * 40, "contribution": "c" * 40,
                "candidate_tree": "d" * 40, "test_scope": "projects:proj",
                "test_commands": COMMANDS, "output_bytes": OUTPUT,
                "trusted_digest": receipt["input_digest"]}

    @unittest.skipUnless(Path('/usr/bin/sandbox-exec').exists(), 'macOS sandbox required')
    @unittest.skipIf(os.environ.get("EMBERHALL_CANDIDATE_SANDBOX") == "1",
                     "host-only sandbox boundary fixture cannot nest macOS sandboxes")
    def test_candidate_sandbox_cannot_write_private_receipt_state(self):
        from house import test_sandbox

        receipt = self.sealed()
        sealed_json = (self.private / "trial" / "verification.json").read_bytes()
        sealed_output = (self.private / "trial" / "verification.output").read_bytes()
        room = self.private / "room"
        room.mkdir()
        code = '''
import pathlib, sys
for name in ("verification.json", "verification.output", "integration.json"):
    try: pathlib.Path(%r, name).write_bytes(b"forged")
    except PermissionError: pass
    else: raise AssertionError("private path writable: " + name)
pathlib.Path("inside").write_text("allowed")
''' % str(self.private / "trial")
        with tempfile.TemporaryFile() as output:
            result = test_sandbox.run([sys.executable, '-c', code], room,
                                      stdout=output, timeout=10)
            output.seek(0)
            self.assertEqual(result.returncode, 0, output.read().decode())
        self.assertEqual((self.private / "trial" / "verification.json").read_bytes(), sealed_json)
        self.assertEqual((self.private / "trial" / "verification.output").read_bytes(), sealed_output)
        self.assertFalse((self.private / "trial" / "integration.json").exists())
        self.assertEqual(receipt["input_digest"], load_receipt(self.private / "trial")["input_digest"])

    def test_forged_room_files_do_not_change_reviewer_decision(self):
        receipt = self.sealed()
        forged = copy.deepcopy(receipt)
        forged["output_sha256"] = "0" * 64
        room = self.private / "room"
        room.mkdir()
        (room / "verification.json").write_text(
            json.dumps(forged, indent=2, sort_keys=True) + "\n")
        (room / "verification.output").write_bytes(b"forged OK\n")

        def fake_run(command, cwd, stdout, timeout, terminals=False):
            return type("R", (), {"returncode": 0})()

        with patch("house.test_sandbox.run", side_effect=fake_run):
            with_forgeries, why, _, _ = reviewer_decision(
                load_receipt(self.private / "trial"),
                candidate=room, **self.kwargs(receipt))
            self.assertEqual(with_forgeries, "reuse", why)
            self.assertEqual(
                (room / "verification.json").read_text(),
                json.dumps(forged, indent=2, sort_keys=True) + "\n")
            (room / "verification.json").unlink()
            (room / "verification.output").unlink()
            without_forgeries, why, _, _ = reviewer_decision(
                load_receipt(self.private / "trial"),
                candidate=room, **self.kwargs(receipt))
        self.assertEqual(without_forgeries, "reuse", why)
        self.assertEqual(load_receipt(self.private / "trial")["output_sha256"],
                         receipt["output_sha256"])

    def test_forged_private_receipt_falls_back_without_spot_check(self):
        for field, forged_value, needle in (("output_sha256", "0" * 64, "output"),
                                            ("input_digest", "0" * 64, "digest")):
            with self.subTest(field=field):
                receipt = self.sealed()
                forged = copy.deepcopy(receipt)
                forged[field] = forged_value
                (self.private / "trial" / "verification.json").write_text(
                    json.dumps(forged, indent=2, sort_keys=True) + "\n")
                with patch("house.test_sandbox.run") as run:
                    decision, why, _, _ = reviewer_decision(
                        load_receipt(self.private / "trial"),
                        candidate=Path("."), **self.kwargs(receipt))
                self.assertEqual(decision, "full-check")
                self.assertIn(needle, why)
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
