"""Copy-only cold-records archive trial: byte-exact, crash-safe, loud on corrupt."""
import hashlib
import json
import os
import shutil
import tempfile
import time
import unittest
import warnings
import zipfile
from pathlib import Path

from house import work_metrics
from scripts import cold_records


class ColdRecordsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cold-records-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.src = Path(self.tmp) / "trial-run"
        self.dest = Path(self.tmp) / "dest"
        self.files = cold_records.build_fixture(self.src)

    def _original_waiting(self, start=0.0, end=1000.0):
        return work_metrics.waiting(
            self.src.parent, self.src.name, start, end)

    def test_non_receipt_files_do_not_change_accounting(self):
        # A closed run can contain housekeeping and nested files, all of
        # which must still be preserved without becoming receipt counts.
        extras = {
            "mailbox/stay.json": b'{"deadline": 1000}',
            "mailbox/not-a-request.json": b'{broken',
            "mailbox/" + "A" * 64 + ".json": b'{}',
            "mailbox/nested/" + "a" * 64 + ".json": b'{}',
        }
        for rel, raw in extras.items():
            path = self.src / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        expected = self._original_waiting()
        cold_records.pack_closed_run(self.src, self.dest)
        for rel, raw in extras.items():
            self.assertEqual(cold_records._read_entry(self.dest, rel), raw)
        # Read the archive alone, after the disposable originals are gone.
        shutil.rmtree(self.src)
        self.assertEqual(cold_records.waiting_from_archive(
            self.dest, "trial-run", 0.0, 1000.0), expected)
        self.assertEqual(expected["unmeasured_requests"], 1)


    def test_live_reader_agrees_on_invalid_and_bounded_receipts(self):
        from house import mailbox
        cases = [
            b"[]", b"null", b'{"queued_at": true}',
            b'{"queued_at": 0, "response_ready_at": 5}',
            b'{"queued_at": 9, "response_ready_at": 3, "response": {}}',
            b'{"queued_at": NaN, "response_ready_at": 5, "response": {}}',
            b"[" * 1100 + b"0" + b"]" * 1100,
            b" " * (mailbox.MAX_REQUEST + mailbox.MAX_RESPONSE) + b"{}",
        ]
        for i, raw in enumerate(cases, 100):
            (self.src / "mailbox" / (format(i, "064x") + ".json")).write_bytes(raw)
        cold_records.pack_closed_run(self.src, self.dest)
        for start, end in [(0, 1000), (3, 12), (100, 200)]:
            with self.subTest(window=(start, end)):
                self.assertEqual(cold_records.waiting_from_archive(
                    self.dest, "trial-run", start, end),
                    self._original_waiting(start, end))

    def test_housekeeping_only_archive_is_a_verified_zero(self):
        shutil.rmtree(self.src / "mailbox")
        (self.src / "mailbox").mkdir()
        (self.src / "mailbox/stay.json").write_text('{"deadline": 1000}')
        expected = self._original_waiting()
        cold_records.pack_closed_run(self.src, self.dest)
        shutil.rmtree(self.src)
        self.assertEqual(cold_records.waiting_from_archive(
            self.dest, "trial-run", 0.0, 1000.0), expected)
        self.assertEqual(expected["measured_requests"], 0)
        self.assertEqual(expected["unmeasured_requests"], 0)
        (self.dest / cold_records.MANIFEST_NAME).unlink()
        with self.assertRaises(cold_records.ArchiveCorruptionError):
            cold_records.waiting_from_archive(
                self.dest, "trial-run", 0.0, 1000.0)

    def test_byte_exact_readback_and_waiting_match_originals(self):
        locator = cold_records.pack_closed_run(self.src, self.dest)
        self.assertEqual(locator["entries"], len(self.files))
        _verify = cold_records.list_entries(self.dest)
        self.assertEqual(len(_verify), len(self.files))
        for entry in _verify:
            self.assertEqual(
                set(entry), {"name", "bytes", "sha256", "request"})
        for rel, original in self.files.items():
            got = cold_records._read_entry(self.dest, rel)
            self.assertEqual(got, original)
            self.assertEqual(hashlib.sha256(got).hexdigest(),
                             hashlib.sha256(original).hexdigest())
        orig = self._original_waiting()
        archived = cold_records.waiting_from_archive(
            self.dest, "trial-run", 0.0, 1000.0)
        self.assertEqual(archived, orig)
        self.assertGreater(archived["measured_requests"], 0)
        # One receipt lookup is byte-exact.
        rid = format(2, "064x")
        env = cold_records.lookup_receipt(self.dest, rid)
        self.assertEqual(env, json.loads(self.files[f"mailbox/{rid}.json"]))

    def test_crash_before_locator_recovers_complete_copy(self):
        with self.assertRaises(cold_records.SimulatedCrash):
            cold_records.pack_closed_run(
                self.src, self.dest, _crash_at="before_locator")
        self.assertFalse((self.dest / cold_records.LOCATOR_NAME).exists())
        self.assertTrue((self.dest / cold_records.ARCHIVE_NAME).is_file())
        got = cold_records.recover(self.dest)
        self.assertTrue(got["recovered"])
        for rel, original in self.files.items():
            self.assertEqual(cold_records._read_entry(self.dest, rel),
                             original)
        self.assertEqual(
            cold_records.waiting_from_archive(
                self.dest, "trial-run", 0.0, 1000.0),
            self._original_waiting())

    def test_crash_after_locator_retains_originals_and_reads(self):
        with self.assertRaises(cold_records.SimulatedCrash):
            cold_records.pack_closed_run(
                self.src, self.dest, _crash_at="after_locator")
        self.assertTrue((self.dest / cold_records.LOCATOR_NAME).is_file())
        got = cold_records.recover(self.dest)
        self.assertFalse(got["recovered"])
        # Originals untouched (copy trial never deletes).
        for rel, original in self.files.items():
            self.assertEqual((self.src / rel).read_bytes(), original)
        self.assertEqual(
            cold_records.waiting_from_archive(
                self.dest, "trial-run", 0.0, 1000.0),
            self._original_waiting())

    def test_corruption_errors_loudly_never_zero(self):
        cold_records.pack_closed_run(self.src, self.dest)
        archive = self.dest / cold_records.ARCHIVE_NAME
        raw = bytearray(archive.read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        archive.write_bytes(bytes(raw))
        with self.assertRaises(cold_records.ArchiveCorruptionError):
            cold_records.waiting_from_archive(
                self.dest, "trial-run", 0.0, 1000.0)
        with self.assertRaises(cold_records.ArchiveCorruptionError):
            cold_records.lookup_receipt(
                self.dest, format(2, "064x"))
        with self.assertRaises(cold_records.ArchiveCorruptionError):
            cold_records.lookup_receipt(
                self.dest, format(99, "064x"))

    def test_missing_locator_errors_loudly(self):
        cold_records.pack_closed_run(self.src, self.dest)
        (self.dest / cold_records.LOCATOR_NAME).unlink()
        with self.assertRaises(cold_records.ArchiveCorruptionError):
            cold_records.waiting_from_archive(
                self.dest, "trial-run", 0.0, 1000.0)

    def test_recovery_rejects_incomplete_or_ambiguous_manifest(self):
        mutations = {
            "manifest_only": lambda doc: doc["entries"].append({
                "name": "logs/missing.log", "bytes": 3,
                "sha256": "0" * 64, "request": "logs/missing.log"}),
            "archive_only": lambda doc: doc["entries"].pop(),
            "duplicate": lambda doc: doc["entries"].append(doc["entries"][0]),
            "wrong_archive_digest": lambda doc: doc.update(archive_sha256="0" * 64),
            "missing_archive_digest": lambda doc: doc.pop("archive_sha256"),
            "non_object_entry": lambda doc: doc["entries"].append(None),
            "missing_entry_field": lambda doc: doc["entries"][0].pop("sha256"),
            "bool_size": lambda doc: doc["entries"][0].update(bytes=True),
            "negative_size": lambda doc: doc["entries"][0].update(bytes=-1),
            "bad_hash": lambda doc: doc["entries"][0].update(sha256="garbled"),
            "wrong_identity": lambda doc: doc["entries"][0].update(request="other"),
            "unsafe_name": lambda doc: doc["entries"][0].update(name="../escape"),
        }
        for label, mutate in mutations.items():
            with self.subTest(case=label):
                dest = Path(self.tmp) / label
                with self.assertRaises(cold_records.SimulatedCrash):
                    cold_records.pack_closed_run(self.src, dest,
                                                 _crash_at="before_locator")
                path = dest / cold_records.MANIFEST_NAME
                doc = json.loads(path.read_bytes())
                mutate(doc)
                path.write_text(json.dumps(doc))
                before = {p.name: p.read_bytes() for p in dest.iterdir()}
                with self.assertRaises(cold_records.ArchiveCorruptionError):
                    cold_records.recover(dest)
                self.assertFalse((dest / cold_records.LOCATOR_NAME).exists())
                self.assertEqual(before, {p.name: p.read_bytes() for p in dest.iterdir()})
                for rel, raw in self.files.items():
                    self.assertEqual((self.src / rel).read_bytes(), raw)

    def test_recovery_rejects_broken_archive_without_publishing(self):
        with self.assertRaises(cold_records.SimulatedCrash):
            cold_records.pack_closed_run(self.src, self.dest,
                                         _crash_at="before_locator")
        (self.dest / cold_records.ARCHIVE_NAME).write_bytes(b"not a zip archive")
        with self.assertRaises(cold_records.ArchiveCorruptionError):
            cold_records.recover(self.dest)
        self.assertFalse((self.dest / cold_records.LOCATOR_NAME).exists())

    def test_published_recovery_checks_manifest_membership(self):
        cold_records.pack_closed_run(self.src, self.dest)
        manifest_path = self.dest / cold_records.MANIFEST_NAME
        doc = json.loads(manifest_path.read_bytes())
        doc["entries"].pop()
        raw = json.dumps(doc).encode()
        manifest_path.write_bytes(raw)
        locator_path = self.dest / cold_records.LOCATOR_NAME
        locator = json.loads(locator_path.read_bytes())
        locator["manifest_sha256"] = hashlib.sha256(raw).hexdigest()
        locator["entries"] = len(doc["entries"])
        locator_path.write_text(json.dumps(locator))
        # Consistent metadata hashes cannot make an incomplete inventory valid.
        with self.assertRaises(cold_records.ArchiveCorruptionError):
            cold_records.recover(self.dest)

    def test_recovery_rejects_duplicate_zip_members(self):
        with self.assertRaises(cold_records.SimulatedCrash):
            cold_records.pack_closed_run(self.src, self.dest,
                                         _crash_at="before_locator")
        archive = self.dest / cold_records.ARCHIVE_NAME
        # Even matching whole-archive metadata must not bless ambiguous names.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(archive, "a") as zf:
                name, raw = next(iter(self.files.items()))
                zf.writestr(name, raw)
        manifest = self.dest / cold_records.MANIFEST_NAME
        doc = json.loads(manifest.read_bytes())
        doc["archive_sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
        manifest.write_text(json.dumps(doc))
        with self.assertRaises(cold_records.ArchiveCorruptionError):
            cold_records.recover(self.dest)
        self.assertFalse((self.dest / cold_records.LOCATOR_NAME).exists())

    def test_recovery_verifies_payload_hashes_after_container_hash(self):
        with self.assertRaises(cold_records.SimulatedCrash):
            cold_records.pack_closed_run(self.src, self.dest,
                                         _crash_at="before_locator")
        manifest = self.dest / cold_records.MANIFEST_NAME
        doc = json.loads(manifest.read_bytes())
        doc["entries"][0]["sha256"] = "0" * 64
        manifest.write_text(json.dumps(doc))
        with self.assertRaises(cold_records.ArchiveCorruptionError):
            cold_records.recover(self.dest)
        self.assertFalse((self.dest / cold_records.LOCATOR_NAME).exists())

    def test_malformed_locators_raise_archive_corruption(self):
        cold_records.pack_closed_run(self.src, self.dest)
        path = self.dest / cold_records.LOCATOR_NAME
        original = json.loads(path.read_bytes())
        wrong_count = dict(original, entries=original["entries"] + 1)
        for value in [None, [], {}, dict(original, entries=True),
                      dict(original, archive="elsewhere.zip"), wrong_count]:
            with self.subTest(locator=value):
                path.write_text(json.dumps(value))
                with self.assertRaises(cold_records.ArchiveCorruptionError):
                    cold_records.recover(self.dest)
                with self.assertRaises(cold_records.ArchiveCorruptionError):
                    cold_records.list_entries(self.dest)
        path.write_bytes(b"not json")
        with self.assertRaises(cold_records.ArchiveCorruptionError):
            cold_records.recover(self.dest)

    def test_compression_and_lookup_cost_are_measured(self):
        cold_records.pack_closed_run(self.src, self.dest)
        live = sum(len(v) for v in self.files.values())
        packed = (self.dest / cold_records.ARCHIVE_NAME).stat().st_size
        self.assertLess(packed, live)
        self.assertGreater(live / packed, 1.0)
        start = time.time()
        cold_records.waiting_from_archive(self.dest, "trial-run", 0.0, 1000.0)
        elapsed = time.time() - start
        self.assertLess(elapsed, 5.0)


class RuntimeArchiveTests(unittest.TestCase):
    """The migration must work from the packaged runtime, not the dev tree."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cold-runtime-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.private = Path(self.tmp) / "private"
        self.run_dir = self.private / "trial-run"
        (self.run_dir / "mailbox").mkdir(parents=True)
        (self.run_dir / "logs").mkdir(parents=True)
        rid = format(1, "064x")
        (self.run_dir / "mailbox" / (rid + ".json")).write_text(json.dumps(
            {"queued_at": 0.0, "response_ready_at": 5.0,
             "request": {"argv": ["read"]}, "response": {"ok": True}},
            sort_keys=True))
        (self.run_dir / "logs" / "stdout.log").write_text("line\n" * 8)

    def _runtime_archive(self) -> Path:
        import zipfile
        room = Path(__file__).resolve().parents[1]
        pyz = Path(self.tmp) / "runtime.pyz"
        with zipfile.ZipFile(pyz, "w",
                             compression=zipfile.ZIP_DEFLATED) as zf:
            for path in sorted((room / "house").rglob("*.py")):
                zf.write(path, path.relative_to(room).as_posix())
        names = zipfile.ZipFile(pyz).namelist()
        self.assertIn("house/mailbox_archive.py", names)
        self.assertFalse(any(n.startswith("scripts/") for n in names))
        return pyz

    def test_migration_runs_from_runtime_archive(self):
        import subprocess
        import sys
        pyz = self._runtime_archive()
        runner = Path(self.tmp) / "run.py"
        runner.write_text(
            "import json, sys\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "from house import mailbox_archive\n"
            "report = mailbox_archive.migrate_closed_run(sys.argv[2])\n"
            "print(json.dumps({'status': report['status'], "
            "'entries': report['entries'], "
            "'parity': report['accounting'] == report['live_accounting'], "
            "'receipt': report['receipt_checked']}, sort_keys=True))\n")
        empty = Path(self.tmp) / "elsewhere"
        empty.mkdir()
        proc = subprocess.run(
            [sys.executable, str(runner), str(pyz), str(self.run_dir)],
            cwd=empty, capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["status"], "migrated")
        self.assertEqual(report["entries"], 2)
        self.assertTrue(report["parity"])
        self.assertTrue(report["receipt"])
        archive = self.run_dir / "archive"
        self.assertTrue((archive / "archive.locator.json").is_file())


class InventoryTests(unittest.TestCase):
    """Read-only store inventory: exact states, totals, no writes."""

    def setUp(self):
        from house import mailbox_archive
        self.ma = mailbox_archive
        self.tmp = tempfile.mkdtemp(prefix="cold-inventory-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.store = Path(self.tmp) / "store"
        self.store.mkdir()
        cold_records.build_fixture(self.store / "run-a")

    def _snapshot(self):
        return {str(p.relative_to(self.store)): p.read_bytes()
                for p in sorted(self.store.rglob("*")) if p.is_file()}

    def test_inventory_states_totals_and_no_writes(self):
        ma = self.ma
        cold_records.build_fixture(self.store / "run-b")
        cold_records.build_fixture(self.store / "run-c")
        (self.store / "stray").mkdir()
        report = ma.migrate_closed_run(self.store / "run-a")
        ma.migrate_closed_run(self.store / "run-c")
        archive = ma.archive_dir_for(self.store / "run-c") / ma.ARCHIVE_NAME
        raw = bytearray(archive.read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        archive.write_bytes(bytes(raw))
        before = self._snapshot()
        result = ma.inventory(self.store)
        self.assertEqual(self._snapshot(), before)
        states = {r["run"]: r["state"] for r in result["runs"]}
        self.assertEqual(states, {"run-a": "migrated-verified",
                                  "run-b": "live-not-migrated",
                                  "run-c": "archive-corrupt"})
        corrupt = next(r for r in result["runs"] if r["run"] == "run-c")
        self.assertIn("error", corrupt)
        by_run = {r["run"]: r for r in result["runs"]}
        self.assertEqual(by_run["run-a"]["entries"],
                         report["entries"])
        self.assertEqual(result["totals"]["runs"], 3)
        self.assertEqual(result["totals"]["live_bytes"],
                         sum(r["live_bytes"] for r in result["runs"]))
        self.assertEqual(result["totals"]["migrated_verified"], 1)
        self.assertEqual(result["totals"]["live_not_migrated"], 1)

    def test_inventory_stale_after_source_change(self):
        ma = self.ma
        ma.migrate_closed_run(self.store / "run-a")
        (self.store / "run-a" / "mailbox" / (format(9, "064x") + ".json")
         ).write_text('{"queued_at": 1, "response_ready_at": 2, '
                      '"response": {}}')
        result = ma.inventory(self.store)
        self.assertEqual(result["runs"][0]["state"], "archive-stale")
        self.assertIn("error", result["runs"][0])

    def test_inventory_empty_store_and_cli(self):
        import io
        from contextlib import redirect_stdout
        ma = self.ma
        empty = Path(self.tmp) / "empty"
        empty.mkdir()
        self.assertEqual(ma.inventory(empty)["totals"]["runs"], 0)
        out = io.StringIO()
        with redirect_stdout(out):
            code = ma.main(["inventory", str(self.store)])
        self.assertEqual(code, 0)
        parsed = json.loads(out.getvalue())
        self.assertEqual(parsed["runs"][0]["state"], "live-not-migrated")

    def test_inventory_reports_archive_only_corrupt_and_symlink_runs(self):
        ma = self.ma
        ma.migrate_closed_run(self.store / "run-a")

        only = self.store / "run-archived-only"
        cold_records.build_fixture(only)
        only_report = ma.migrate_closed_run(only)
        for sub in ("mailbox", "logs", "jobs"):
            shutil.rmtree(only / sub)

        corrupt = self.store / "run-archived-corrupt"
        cold_records.build_fixture(corrupt)
        ma.migrate_closed_run(corrupt)
        shutil.rmtree(corrupt / "mailbox")
        zip_path = ma.archive_dir_for(corrupt) / ma.ARCHIVE_NAME
        raw = bytearray(zip_path.read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        zip_path.write_bytes(bytes(raw))

        sym_only = self.store / "run-archived-symlink"
        sym_only.mkdir()
        os.symlink(ma.archive_dir_for(self.store / "run-a"), ma.archive_dir_for(sym_only))

        sym_live = self.store / "run-live-symlink-archive"
        cold_records.build_fixture(sym_live)
        os.symlink(ma.archive_dir_for(self.store / "run-a"), ma.archive_dir_for(sym_live))

        (self.store / "stray").mkdir()

        before = self._snapshot()
        result = ma.inventory(self.store)
        self.assertEqual(self._snapshot(), before)
        states = {r["run"]: r["state"] for r in result["runs"]}
        self.assertEqual(states, {
            "run-a": "migrated-verified",
            "run-archived-only": "archived-only",
            "run-archived-corrupt": "archive-corrupt",
            "run-archived-symlink": "archive-corrupt",
            "run-live-symlink-archive": "archive-corrupt",
        })
        by_run = {r["run"]: r for r in result["runs"]}
        self.assertEqual(by_run["run-archived-only"]["live_bytes"], 0)
        self.assertEqual(by_run["run-archived-only"]["entries"], only_report["entries"])
        self.assertGreater(by_run["run-archived-only"]["archive_bytes"], 0)
        for name in ("run-archived-corrupt", "run-archived-symlink", "run-live-symlink-archive"):
            self.assertIn("error", by_run[name])
        self.assertEqual(result["totals"]["runs"], 5)
        self.assertEqual(result["totals"]["migrated_verified"], 1)
        self.assertEqual(result["totals"]["archived_only"], 1)
        self.assertEqual(result["totals"]["archive_corrupt"], 3)
        self.assertEqual(result["totals"]["archive_stale"], 0)
        self.assertEqual(result["totals"]["live_not_migrated"], 0)


class RestoreTests(unittest.TestCase):
    """Restore rebuilds byte-exact copies and refuses to clobber."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cold-restore-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.src = Path(self.tmp) / "trial-run"
        self.files = cold_records.build_fixture(self.src)
        self.dest = Path(self.tmp) / "archive"
        from house import mailbox_archive
        mailbox_archive.pack_closed_run(self.src, self.dest)
        self.ma = mailbox_archive

    def _snapshot(self, root: Path):
        return {str(p.relative_to(root)): p.read_bytes()
                for p in sorted(root.rglob("*")) if p.is_file()}

    def test_restore_round_trip_matches_originals(self):
        target = Path(self.tmp) / "rebuilt"
        report = self.ma.restore(self.dest, target)
        self.assertEqual(report["entries"], len(self.files))
        self.assertEqual(report["restored"], len(self.files))
        for rel, raw in self.files.items():
            self.assertEqual((target / rel).read_bytes(), raw)
        again = self.ma.restore(self.dest, target)
        self.assertEqual(again["restored"], 0)

    def test_restore_refuses_differing_file_without_writing(self):
        target = Path(self.tmp) / "rebuilt"
        self.ma.restore(self.dest, target)
        first = next(iter(self.files))
        (target / first).write_bytes(b"changed")
        before = self._snapshot(target)
        with self.assertRaises(self.ma.ArchiveCorruptionError):
            self.ma.restore(self.dest, target)
        self.assertEqual(self._snapshot(target), before)
        self.assertEqual((target / first).read_bytes(), b"changed")

    def test_restore_preserves_unrelated_sibling_file(self):
        target = Path(self.tmp) / "rebuilt"
        target_file = target / "logs" / "stdout.log"
        target_file.parent.mkdir(parents=True)
        sibling = target_file.with_name("stdout.log.restore-tmp")
        sibling.write_bytes(b"existing unrelated file")

        self.ma.restore(self.dest, target)

        self.assertEqual(sibling.read_bytes(), b"existing unrelated file")
        self.assertEqual(target_file.read_bytes(), self.files["logs/stdout.log"])

    def test_restore_does_not_replace_a_target_created_during_publication(self):
        from unittest.mock import patch

        target = Path(self.tmp) / "rebuilt"
        link = self.ma.os.link

        def publish_after_another_writer(source, destination):
            destination.write_bytes(b"other writer")
            return link(source, destination)

        with patch.object(self.ma.os, "link", side_effect=publish_after_another_writer):
            with self.assertRaisesRegex(self.ma.ArchiveCorruptionError, "appeared"):
                self.ma.restore(self.dest, target)

        self.assertEqual(list(self._snapshot(target).values()), [b"other writer"])

    def test_restore_corrupt_archive_writes_nothing(self):
        archive = self.dest / self.ma.ARCHIVE_NAME
        raw = bytearray(archive.read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        archive.write_bytes(bytes(raw))
        target = Path(self.tmp) / "empty-dest"
        with self.assertRaises(self.ma.ArchiveCorruptionError):
            self.ma.restore(self.dest, target)
        self.assertFalse(target.exists() or any(target.rglob("*")))

    def test_restore_rejects_symlink_escape(self):
        target = Path(self.tmp) / "escape"
        outside = Path(self.tmp) / "outside"
        outside.mkdir()
        target.mkdir()
        (target / "logs").symlink_to(outside)
        with self.assertRaises(self.ma.ArchiveCorruptionError):
            self.ma.restore(self.dest, target)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertFalse((target / "logs" / "stdout.log").exists())

    def test_restore_cli(self):
        import io
        from contextlib import redirect_stdout
        target = Path(self.tmp) / "cli-dest"
        out = io.StringIO()
        with redirect_stdout(out):
            code = self.ma.main(["restore", str(self.dest), str(target)])
        self.assertEqual(code, 0)
        parsed = json.loads(out.getvalue())
        self.assertEqual(parsed["restored"], len(self.files))


class InstalledModuleTests(unittest.TestCase):
    """The installed reader (house.mailbox_archive) behind verified migration."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cold-installed-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.private = Path(self.tmp) / "private"
        self.private.mkdir()
        self.src = self.private / "trial-run"
        self.files = cold_records.build_fixture(self.src)

    def _oracle(self, start=0.0, end=1000.0):
        return work_metrics.waiting(self.private, "trial-run", start, end)

    def test_installed_reader_byte_exact_and_parity_after_originals_gone(self):
        from house import mailbox_archive
        dest = Path(self.tmp) / "dest"
        mailbox_archive.pack_closed_run(self.src, dest)
        for rel, raw in self.files.items():
            self.assertEqual(mailbox_archive.read_entry(dest, rel), raw)
        expected = self._oracle()
        shutil.rmtree(self.src)
        self.assertEqual(mailbox_archive.waiting_from_archive(
            dest, "trial-run", 0.0, 1000.0), expected)
        self.assertGreater(expected["measured_requests"], 0)

    def test_import_does_not_change_live_accounting(self):
        before = self._oracle()
        from house import mailbox_archive
        after = self._oracle()
        self.assertEqual(before, after)
        self.assertFalse((self.src / mailbox_archive.ARCHIVE_DIR_NAME).exists())

    def test_migration_streams_log_and_archive_bytes(self):
        from unittest.mock import patch
        from house import mailbox_archive

        member = "logs/streamed.log"
        log = self.src / member
        log.write_bytes(b"transcript\n" * 100_000)
        read_path = Path.read_bytes
        read_member = zipfile.ZipFile.read

        def read_small_file(path):
            self.assertNotIn(path.name, {log.name, mailbox_archive.ARCHIVE_NAME})
            return read_path(path)

        def read_small_member(archive, entry, *args, **kwargs):
            name = entry.filename if isinstance(entry, zipfile.ZipInfo) else entry
            self.assertNotEqual(name, member)
            return read_member(archive, entry, *args, **kwargs)

        with patch.object(Path, "read_bytes", read_small_file), \
                patch.object(zipfile.ZipFile, "read", read_small_member):
            report = mailbox_archive.migrate_closed_run(self.src)
        self.assertTrue(report["receipt_checked"])
        dest = mailbox_archive.archive_dir_for(self.src)
        self.assertEqual(mailbox_archive.read_entry(dest, member), log.read_bytes())

    def test_migrate_publishes_verified_copy_and_keeps_originals(self):
        from house import mailbox_archive
        report = mailbox_archive.migrate_closed_run(self.src)
        self.assertEqual(report["status"], "migrated")
        self.assertTrue(report["receipt_checked"])
        self.assertEqual(report["accounting"], self._oracle(0.0, float("inf")))
        dest = mailbox_archive.archive_dir_for(self.src)
        self.assertEqual(mailbox_archive.verify_archive(dest)["entries"],
                         len(self.files))
        for rel, raw in self.files.items():
            self.assertEqual((self.src / rel).read_bytes(), raw)
            self.assertEqual(mailbox_archive.read_entry(dest, rel), raw)
        self.assertGreater(report["live_bytes"], 0)
        self.assertGreater(report["archive_bytes"], 0)
        self.assertEqual(mailbox_archive.migrate_closed_run(self.src)["status"],
                         "already")

    def test_migrate_publishes_interrupted_archive_only_after_source_matches(self):
        from house import mailbox_archive

        dest = mailbox_archive.archive_dir_for(self.src)
        locator = dest / mailbox_archive.LOCATOR_NAME
        with self.assertRaises(mailbox_archive.SimulatedCrash):
            mailbox_archive.pack_closed_run(self.src, dest, _crash_at="before_locator")
        self.assertFalse(locator.exists())
        archive_before = {path.name: path.read_bytes() for path in dest.iterdir()}

        original = self.src / "logs/stderr.log"
        original_bytes = original.read_bytes()
        changed = original_bytes + b"changed"
        original.write_bytes(changed)
        with self.assertRaisesRegex(mailbox_archive.ArchiveCorruptionError, "source mismatch"):
            mailbox_archive.migrate_closed_run(self.src)
        self.assertFalse(locator.exists())
        self.assertEqual(original.read_bytes(), changed)
        original.write_bytes(original_bytes)

        extra = self.src / "logs/extra.log"
        extra.write_bytes(b"extra")
        with self.assertRaisesRegex(mailbox_archive.ArchiveCorruptionError, "inventory differs"):
            mailbox_archive.migrate_closed_run(self.src)
        self.assertFalse(locator.exists())
        self.assertEqual(extra.read_bytes(), b"extra")
        extra.unlink()
        self.assertEqual({path.name: path.read_bytes() for path in dest.iterdir()}, archive_before)

        report = mailbox_archive.migrate_closed_run(self.src)
        self.assertTrue(locator.is_file())
        self.assertTrue(report["receipt_checked"])
        self.assertEqual(report["accounting"], self._oracle(0.0, float("inf")))
        for rel, raw in self.files.items():
            self.assertEqual(mailbox_archive.read_entry(dest, rel), raw)
            self.assertEqual((self.src / rel).read_bytes(), raw)

    def test_migrate_maps_top_level_logs_into_logs(self):
        from house import mailbox_archive
        (self.src / "logs" / "stderr.log").unlink()
        (self.src / "stdout.jsonl").write_bytes(b"live stdout\n")
        (self.src / "stderr.log").write_bytes(b"live stderr\n")
        mailbox_archive.migrate_closed_run(self.src)
        dest = mailbox_archive.archive_dir_for(self.src)
        self.assertEqual(mailbox_archive.read_entry(dest, "logs/stdout.jsonl"),
                         b"live stdout\n")
        self.assertEqual(mailbox_archive.read_entry(dest, "logs/stderr.log"),
                         b"live stderr\n")

    def test_migrate_refuses_tampered_archive_without_overwrite(self):
        from house import mailbox_archive
        mailbox_archive.migrate_closed_run(self.src)
        dest = mailbox_archive.archive_dir_for(self.src)
        archive = dest / mailbox_archive.ARCHIVE_NAME
        raw = bytearray(archive.read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        archive.write_bytes(bytes(raw))
        tampered = archive.read_bytes()
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            mailbox_archive.migrate_closed_run(self.src)
        self.assertEqual(archive.read_bytes(), tampered)

    def test_migrate_publishes_nothing_when_parity_broken(self):
        from unittest import mock
        from house import mailbox_archive
        with mock.patch.object(mailbox_archive, "waiting_from_archive",
                               return_value={"run": "trial-run",
                                             "mailbox_seconds": -1.0,
                                             "voluntary_seconds": 0.0,
                                             "measured_requests": 0,
                                             "unmeasured_requests": 0}):
            with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
                mailbox_archive.migrate_closed_run(self.src)
        self.assertFalse(mailbox_archive.archive_dir_for(self.src).exists())

    def test_corrupt_entry_is_loud_never_a_zero(self):
        from house import mailbox_archive
        dest = Path(self.tmp) / "dest"
        mailbox_archive.pack_closed_run(self.src, dest)
        archive = dest / mailbox_archive.ARCHIVE_NAME
        raw = bytearray(archive.read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        archive.write_bytes(bytes(raw))
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            mailbox_archive.waiting_from_archive(dest, "trial-run", 0.0, 1000.0)
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            mailbox_archive.lookup_receipt(dest, format(2, "064x"))
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            mailbox_archive.verify_archive(dest)

    def test_measure_sizes_reports_live_vs_archive(self):
        from house import mailbox_archive
        dest = Path(self.tmp) / "dest"
        mailbox_archive.pack_closed_run(self.src, dest)
        sizes = mailbox_archive.measure_sizes(self.src, dest)
        self.assertEqual(sizes["live_bytes"],
                         sum(len(v) for v in self.files.values()))
        self.assertEqual(sizes["entries"], len(self.files))
        self.assertGreater(sizes["archive_bytes"], 0)
        self.assertAlmostEqual(sizes["ratio"],
                               sizes["live_bytes"] / sizes["archive_bytes"])


class StandardReaderArchiveTests(unittest.TestCase):
    """Standard work_metrics.waiting and mailbox.lookup_receipt on archive-only copies."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cold-standard-readers-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.private = Path(self.tmp) / "private"
        self.private.mkdir()
        self.src = self.private / "trial-run"
        self.files = cold_records.build_fixture(self.src)

    def _remove_originals(self, run_dir: Path) -> None:
        for sub in ("mailbox", "logs", "jobs"):
            target = run_dir / sub
            if target.exists():
                shutil.rmtree(target)

    def test_standard_waiting_and_lookup_match_live_after_removing_originals(self):
        from house import mailbox, mailbox_archive

        alias = "trial-alias-finish-1"
        alias_key = mailbox.alias_id(alias)
        alias_env = {
            "queued_at": 42.0,
            "response_ready_at": 45.0,
            "request": {"version": 1, "id": alias_key, "argv": ["say", "hi"]},
            "response": {"id": alias_key, "ok": True, "result": {"sequence": 1}},
        }
        (self.src / "mailbox" / f"{alias_key}.json").write_text(
            json.dumps(alias_env, sort_keys=True)
        )
        (self.src / "mailbox" / "stay.json").write_text(json.dumps({"refused": 1}))

        windows = [(0.0, 1000.0), (1.0, 15.0), (19.0, 46.0)]
        live_waiting = {w: work_metrics.waiting(self.private, "trial-run", *w) for w in windows}
        valid_keys = [format(i + 1, "064x") for i in range(6)] + [alias_key]
        live_receipts = {k: mailbox.lookup_receipt(self.private, "trial-run", k) for k in valid_keys}
        self.assertEqual(mailbox.lookup_receipt(self.private, "trial-run", alias), alias_env)
        self.assertEqual(
            mailbox.lookup_receipt(self.private, "trial-run", f"mailbox-trial-run-{alias_key}"),
            alias_env,
        )

        mailbox_archive.migrate_closed_run(self.src)
        self._remove_originals(self.src)

        for w in windows:
            self.assertEqual(work_metrics.waiting(self.private, "trial-run", *w), live_waiting[w])
        for k in valid_keys:
            self.assertEqual(mailbox.lookup_receipt(self.private, "trial-run", k), live_receipts[k])
        self.assertEqual(mailbox.lookup_receipt(self.private, "trial-run", alias), alias_env)
        self.assertEqual(
            mailbox.lookup_receipt(self.private, "trial-run", f"mailbox-trial-run-{alias_key}"),
            alias_env,
        )
        # Corrupt JSON receipt inside a verified archive raises ValueError (matching live read_json).
        with self.assertRaises(ValueError):
            mailbox.lookup_receipt(self.private, "trial-run", format(7, "064x"))
        # Absent receipt in a verified archive raises FileNotFoundError (matching live).
        with self.assertRaises(FileNotFoundError):
            mailbox.lookup_receipt(self.private, "trial-run", format(99, "064x"))

    def test_standard_readers_keep_live_primary_when_both_exist(self):
        from house import mailbox, mailbox_archive

        mailbox_archive.migrate_closed_run(self.src)
        extra_key = format(88, "064x")
        extra_env = {
            "queued_at": 100.0,
            "response_ready_at": 105.0,
            "request": {"argv": ["read"]},
            "response": {"ok": True},
        }
        (self.src / "mailbox" / f"{extra_key}.json").write_text(json.dumps(extra_env))
        live = work_metrics.waiting(self.private, "trial-run", 0.0, 200.0)
        archived = mailbox_archive.waiting_from_archive(
            self.src / mailbox_archive.ARCHIVE_DIR_NAME, "trial-run", 0.0, 200.0
        )
        self.assertEqual(live["measured_requests"], archived["measured_requests"] + 1)
        self.assertEqual(mailbox.lookup_receipt(self.private, "trial-run", extra_key), extra_env)

        # Removing one receipt from a still-present live mailbox/ does not silently read archive/.
        first_key = format(1, "064x")
        (self.src / "mailbox" / f"{first_key}.json").unlink()
        with self.assertRaises(FileNotFoundError):
            mailbox.lookup_receipt(self.private, "trial-run", first_key)

    def test_standard_readers_fail_loudly_on_interrupted_corrupt_and_symlink_archives(self):
        from house import mailbox, mailbox_archive

        expected = work_metrics.waiting(self.private, "trial-run", 0.0, 1000.0)
        rid = format(2, "064x")
        expected_receipt = mailbox.lookup_receipt(self.private, "trial-run", rid)

        # Interruption before locator: without originals, archive is loud until recovered.
        run_before = self.private / "crash-before"
        shutil.copytree(self.src, run_before)
        dest_before = mailbox_archive.archive_dir_for(run_before)
        with self.assertRaises(mailbox_archive.SimulatedCrash):
            mailbox_archive.pack_closed_run(run_before, dest_before, _crash_at="before_locator")
        self._remove_originals(run_before)
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            work_metrics.waiting(self.private, "crash-before", 0.0, 1000.0)
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            mailbox.lookup_receipt(self.private, "crash-before", rid)
        mailbox_archive.recover(dest_before)
        got = work_metrics.waiting(self.private, "crash-before", 0.0, 1000.0)
        self.assertEqual(got, {**expected, "run": "crash-before"})
        self.assertEqual(mailbox.lookup_receipt(self.private, "crash-before", rid), expected_receipt)

        # Interruption after locator: archive is already complete and readable without originals.
        run_after = self.private / "crash-after"
        shutil.copytree(self.src, run_after)
        dest_after = mailbox_archive.archive_dir_for(run_after)
        with self.assertRaises(mailbox_archive.SimulatedCrash):
            mailbox_archive.pack_closed_run(run_after, dest_after, _crash_at="after_locator")
        self._remove_originals(run_after)
        self.assertEqual(
            work_metrics.waiting(self.private, "crash-after", 0.0, 1000.0),
            {**expected, "run": "crash-after"},
        )
        self.assertEqual(mailbox.lookup_receipt(self.private, "crash-after", rid), expected_receipt)

        # Missing manifest raises corruption, never zero.
        (dest_after / mailbox_archive.MANIFEST_NAME).unlink()
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            work_metrics.waiting(self.private, "crash-after", 0.0, 1000.0)
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            mailbox.lookup_receipt(self.private, "crash-after", rid)

        # Regular file or symlink at archive path raises corruption, never zero.
        run_file = self.private / "archive-is-file"
        run_file.mkdir()
        (run_file / mailbox_archive.ARCHIVE_DIR_NAME).write_text("not a dir")
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            work_metrics.waiting(self.private, "archive-is-file", 0.0, 1000.0)
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            mailbox.lookup_receipt(self.private, "archive-is-file", rid)

        run_link = self.private / "archive-is-symlink"
        run_link.mkdir()
        os.symlink(dest_before, run_link / mailbox_archive.ARCHIVE_DIR_NAME)
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            work_metrics.waiting(self.private, "archive-is-symlink", 0.0, 1000.0)
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            mailbox.lookup_receipt(self.private, "archive-is-symlink", rid)

        # Genuinely absent run still returns zero accounting and FileNotFoundError on lookup.
        self.assertEqual(
            work_metrics.waiting(self.private, "never-existed", 0.0, 1000.0),
            {"run": "never-existed", "mailbox_seconds": 0.0, "voluntary_seconds": 0.0,
             "measured_requests": 0, "unmeasured_requests": 0,
             "rejection_seconds": 0.0, "rejection_successful_requests": 0,
             "rejection_failed_requests": 0, "rejection_unfinished_requests": 0,
             "rejection_unmeasured_requests": 0},
        )
        with self.assertRaises(FileNotFoundError):
            mailbox.lookup_receipt(self.private, "never-existed", rid)

        # Empty archive directory (e.g. partial mkdir) raises corruption, never zero.
        run_empty = self.private / "archive-is-empty"
        (run_empty / mailbox_archive.ARCHIVE_DIR_NAME).mkdir(parents=True)
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            work_metrics.waiting(self.private, "archive-is-empty", 0.0, 1000.0)
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            mailbox.lookup_receipt(self.private, "archive-is-empty", rid)

        # Invalid run IDs and empty request IDs are refused without traversal.
        for bad_run in ("", "../escape", "nested/run"):
            with self.assertRaises(ValueError):
                mailbox.lookup_receipt(self.private, bad_run, rid)
            with self.assertRaises(ValueError):
                mailbox.archive_dir_for_closed_run(self.private, bad_run)
        with self.assertRaises(ValueError):
            mailbox.lookup_receipt(self.private, "trial-run", "")

        # Non-dict JSON receipt inside a verified archive raises ValueError (matching live read_json).
        run_nondict = self.private / "nondict-receipt"
        (run_nondict / "mailbox").mkdir(parents=True)
        bad_key = format(11, "064x")
        (run_nondict / "mailbox" / f"{bad_key}.json").write_text("[1, 2, 3]")
        mailbox_archive.migrate_closed_run(run_nondict)
        self._remove_originals(run_nondict)
        with self.assertRaises(ValueError):
            mailbox.lookup_receipt(self.private, "nondict-receipt", bad_key)

    def test_standard_readers_work_from_house_only_runtime_archive(self):
        import subprocess
        import sys
        import zipfile

        room = Path(__file__).resolve().parents[1]
        pyz = Path(self.tmp) / "runtime.pyz"
        with zipfile.ZipFile(pyz, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for path in sorted((room / "house").rglob("*.py")):
                zf.write(path, path.relative_to(room).as_posix())
        probe = (
            "import json, pathlib, shutil, sys\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "from house import mailbox, mailbox_archive, work_metrics\n"
            "private = pathlib.Path(sys.argv[2])\n"
            "run_dir = private / 'trial-run'\n"
            "live = work_metrics.waiting(private, 'trial-run', 0.0, 1000.0)\n"
            "rid = format(2, '064x')\n"
            "live_rec = mailbox.lookup_receipt(private, 'trial-run', rid)\n"
            "mailbox_archive.migrate_closed_run(run_dir)\n"
            "shutil.rmtree(run_dir / 'mailbox')\n"
            "arc = work_metrics.waiting(private, 'trial-run', 0.0, 1000.0)\n"
            "arc_rec = mailbox.lookup_receipt(private, 'trial-run', rid)\n"
            "assert arc == live and arc_rec == live_rec\n"
            "p = run_dir / 'archive' / 'archive.zip'\n"
            "b = bytearray(p.read_bytes()); b[len(b)//2] ^= 0xff; p.write_bytes(bytes(b))\n"
            "corrupt_ok = False\n"
            "try:\n"
            "    work_metrics.waiting(private, 'trial-run', 0.0, 1000.0)\n"
            "except mailbox_archive.ArchiveCorruptionError:\n"
            "    corrupt_ok = True\n"
            "assert corrupt_ok\n"
            "print(json.dumps({'ok': True, 'measured': arc['measured_requests']}))\n"
        )
        empty = Path(self.tmp) / "elsewhere"
        empty.mkdir()
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-c", probe, str(pyz), str(self.private)],
            cwd=empty, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertTrue(out["ok"])
        self.assertGreater(out["measured"], 0)


if __name__ == "__main__":
    unittest.main()
