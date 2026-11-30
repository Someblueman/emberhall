import importlib.util
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "scripts/build_cold_archive.py"
spec = importlib.util.spec_from_file_location("builder", PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class BuilderTests(unittest.TestCase):
    def test_refuses_missing_dispatch_or_instrumentation_before_writing(self):
        valid = {name: mod.git_show("35ad0bb6" if name in mod.COLD_FILES else "HEAD", name)
                 for name in (*mod.COLD_FILES, *mod.INSTRUMENTATION)}
        broken = [
            {**valid, "house/__main__.py": b"# comment only\n"},
            {**valid, "house/__main__.py": b"def run(args):\n    pass\n"},
            {**valid, "house/mailbox.py": b"def process(args, record):\n    return dispatch(args, record=record)\n"},
            {**valid, "house/record_work.py": b"# instrumentation name without functions\n"},
            {name: raw for name, raw in valid.items() if name != "house/service_trace.py"},
        ]
        for sources in broken:
            with self.subTest(files=list(sources)), tempfile.TemporaryDirectory() as d:
                out = Path(d) / "bad.pyz"
                with patch.object(mod, "git_ls", return_value=list(sources)), patch.object(
                        mod, "git_show", side_effect=lambda rev, name: sources[name]):
                    with self.assertRaises(ValueError):
                        mod.build_cold("cold", "modern", out)
                self.assertFalse(out.exists())
                self.assertFalse(out.with_suffix(".json").exists())

    def test_refuses_existing_fixture_envelope_without_writing_archive(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "cold.pyz"
            envelope = out.with_suffix(".json")
            envelope.write_text("existing evidence")
            with self.assertRaisesRegex(ValueError, "fresh"):
                mod.build_cold("35ad0bb6", "HEAD", out)
            self.assertEqual(envelope.read_text(), "existing evidence")
            self.assertFalse(out.exists())

    def test_cold_archive_has_cold_signature(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "cold.pyz"
            manifest = mod.build_cold("35ad0bb6", "HEAD", out)
            self.assertTrue(manifest["cold_signature_present"])
            self.assertTrue(manifest["warm_dispatch_absent"])
            with zipfile.ZipFile(out) as bundle:
                main_raw = bundle.read("house/__main__.py")
                self.assertNotIn(b"record: Record | None", main_raw)
                self.assertIn(b"def run(args: argparse.Namespace) -> object:", main_raw)
                # modern instrumentation still present
                names = bundle.namelist()
                self.assertIn("house/record_work.py", names)
                self.assertIn("house/service_trace.py", names)

    def test_warm_detector_classifies_correctly(self):
        with tempfile.TemporaryDirectory() as d:
            cold = Path(d) / "cold.pyz"
            warm = Path(d) / "warm.pyz"
            mod.build_cold("35ad0bb6", "HEAD", cold)
            # warm built from HEAD directly
            with zipfile.ZipFile(warm, "w") as bundle:
                files = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", "HEAD", "house/"], text=True).split()
                for f in files:
                    if f.endswith(".py"):
                        bundle.writestr(f, subprocess.check_output(["git", "show", f"HEAD:{f}"]))
            import importlib.util as iu
            cwp_path = PATH.parent / "mailbox_cold_warm_profile.py"
            s = iu.spec_from_file_location("cwp", cwp_path)
            c = iu.module_from_spec(s)
            s.loader.exec_module(c)
            self.assertFalse(c.is_warm_archive(cold))
            self.assertTrue(c.is_warm_archive(warm))

    def test_builder_manifest_bind(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "c.pyz"
            m = mod.build_cold("35ad0bb6", "HEAD", out)
            ev = out.with_suffix(".json")
            self.assertTrue(ev.exists())
            import json, hashlib
            payload = json.loads(ev.read_text())
            self.assertEqual(payload["events"][0]["data"]["runtime_sha256"], m["archive_sha256"])
            self.assertEqual(m["archive_sha256"], hashlib.sha256(out.read_bytes()).hexdigest())
            self.assertTrue(payload["fixture_only"])
            self.assertFalse(m["canonical_installation"])
            self.assertFalse(m["runtime_compatibility_verified"])


if __name__ == "__main__":
    unittest.main()
