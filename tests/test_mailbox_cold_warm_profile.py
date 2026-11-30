"""Focused controls for cold vs warm authentication."""
import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "scripts/mailbox_cold_warm_profile.py"
spec = importlib.util.spec_from_file_location("cold_warm_profile", PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def _make_archive(root, warm: bool):
    archive = root / ("warm.pyz" if warm else "cold.pyz")
    with zipfile.ZipFile(archive, "w") as bundle:
        main_src = "def run(args, *, record: Record | None = None):\n    pass\n" if warm else "def run(args: argparse.Namespace) -> object:\n    pass\n"
        bundle.writestr("house/__main__.py", main_src)
        bundle.writestr("house/__init__.py", "# fixture\n")
        bundle.writestr("house/mailbox.py", "def process(args):\n    return dispatch(args)\n")
        for name, functions in mod.builder.INSTRUMENTATION.items():
            bundle.writestr(name, "\n".join("def " + f + "():\n    pass\n" for f in sorted(functions)))
    event = root / ("warm-event.json" if warm else "cold-event.json")
    payload = {"fixture_only": True, "events": [{"op": "renovation-install", "sequence": 1, "data": {}}]}
    with zipfile.ZipFile(archive) as bundle:
        mods = {n: mod.profile.sha(bundle.read(n)) for n in bundle.namelist() if n.startswith("house/")}
        payload["events"][0]["data"]["runtime_sha256"] = mod.profile.sha(archive.read_bytes())
        payload["events"][0]["data"]["protected_files"] = mods
    event.write_text(json.dumps(payload))
    return archive, event


class ColdWarmTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_warm_detection(self):
        warm_a, _ = _make_archive(self.root, True)
        cold_a, _ = _make_archive(self.root, False)
        # use same root different names already made
        self.assertTrue(mod.is_warm_archive(warm_a))
        self.assertFalse(mod.is_warm_archive(cold_a))

    def test_cold_vs_warm_identity(self):
        warm_a, warm_e = _make_archive(self.root, True)
        cold_a, cold_e = _make_archive(self.root, False)
        self.assertTrue(mod.is_warm_archive(warm_a))
        self.assertFalse(mod.is_warm_archive(cold_a))

    def test_fivefold_halved_logic(self):
        checks = mod._fivefold_and_halved({"baseline": 10.0, "current": 1.0}, True, True)
        self.assertTrue(checks["fivefold_pass"])
        self.assertTrue(checks["halved_wait_pass"])
        checks2 = mod._fivefold_and_halved({"baseline": 3.0, "current": 1.0}, True, True)
        self.assertFalse(checks2["fivefold_pass"])
        self.assertTrue(checks2["halved_wait_pass"])
        checks3 = mod._fivefold_and_halved({"baseline": 1.5, "current": 1.0}, True, True)
        self.assertFalse(checks3["halved_wait_pass"])

    def test_blocker_for_warm_baseline(self):
        warm_a, warm_e = _make_archive(self.root, True)
        # Use same archive for both - should be warm+warm
        from unittest.mock import patch
        with patch.object(mod.profile, "profile", return_value={
            "median_response_seconds": {"baseline": 10.0, "current": 1.0},
            "controls_pass": True,
            "matched_executable_workload": True,
            "phase_deadline_pass": True,
            "warm_coordinator_zero_apply": True,
            "baseline_over_current": 10.0,
            "trials": [],
            "seed": {},
            "workload": {},
        }):
            report = mod.make_profile(warm_a, warm_e, warm_a, warm_e)
        self.assertFalse(report["cold_vs_warm"])
        self.assertIn("already warm", report["blocker"])
        self.assertFalse(report["fivefold_pass"])
        self.assertFalse(report["halved_wait_pass"])
        self.assertIsNone(report["ratio"])
        self.assertIsNone(report["baseline_over_current"])

    def test_ratios_require_identity_controls_matches_and_deadlines(self):
        from unittest.mock import patch
        warm, warm_event = _make_archive(self.root, True)
        cold, cold_event = _make_archive(self.root, False)
        base = dict(median_response_seconds={"baseline": 10.0, "current": 1.0},
                    controls_pass=True, matched_executable_workload=True,
                    phase_deadline_pass=True, warm_coordinator_zero_apply=True,
                    baseline_over_current=10, trials=[], seed={}, workload={})
        for failed in (None, "controls_pass", "matched_executable_workload", "phase_deadline_pass"):
            report = dict(base)
            if failed:
                report[failed] = False
            with self.subTest(failed=failed), patch.object(mod.profile, "profile", return_value=report):
                result = mod.make_profile(cold, cold_event, warm, warm_event)
                self.assertTrue(result["cold_vs_warm"])
                self.assertFalse(result["live_acceptance"])
                if failed:
                    self.assertIsNotNone(result["blocker"])
                    self.assertIsNone(result["ratio"])
                    self.assertIsNone(result["baseline_over_current"])
                    self.assertFalse(result["fivefold_pass"])
                    self.assertFalse(result["halved_wait_pass"])
                else:
                    self.assertIsNone(result["blocker"])
                    self.assertEqual(result["ratio"], 10.0)
                    self.assertEqual(result["baseline_over_current"], 10.0)
                    self.assertTrue(result["fivefold_pass"])
                    self.assertTrue(result["halved_wait_pass"])

    def test_nonwarm_is_not_enough_to_certify_cold(self):
        from unittest.mock import patch
        cold, event = _make_archive(self.root, False)
        warm, warm_event = _make_archive(self.root, True)
        # A byte-bound envelope authenticates these fixture bytes, not their semantics.
        with zipfile.ZipFile(cold) as bundle:
            sources = {name: bundle.read(name) for name in bundle.namelist()}
        sources["house/__main__.py"] = b"# no dispatch\n"
        del sources["house/service_trace.py"]
        with zipfile.ZipFile(cold, "w") as bundle:
            for name, raw in sources.items():
                bundle.writestr(name, raw)
        payload = json.loads(event.read_text())
        payload["events"][0]["data"] = dict(runtime_sha256=mod.sha(cold.read_bytes()),
                                             protected_files={n: mod.sha(r) for n, r in sources.items()})
        event.write_text(json.dumps(payload))
        base = dict(median_response_seconds={"baseline": 10, "current": 1},
                    controls_pass=True, matched_executable_workload=True,
                    phase_deadline_pass=True, warm_coordinator_zero_apply=True,
                    baseline_over_current=10, trials=[], seed={}, workload={})
        with patch.object(mod.profile, "profile", return_value=base):
            result = mod.make_profile(cold, event, warm, warm_event)
        self.assertFalse(result["cold_vs_warm"])
        self.assertFalse(result["baseline_has_cold_prerequisites"])
        self.assertIn("prerequisites", result["blocker"])
        self.assertIsNone(result["ratio"])
        self.assertIsNone(result["baseline_over_current"])

    def test_authenticate_refuses_wrong_bytes(self):
        warm_a, warm_e = _make_archive(self.root, True)
        warm_a.write_bytes(b"not archive")
        with self.assertRaises(ValueError):
            mod.authenticate(warm_a, warm_e)



if __name__ == "__main__":
    unittest.main()
