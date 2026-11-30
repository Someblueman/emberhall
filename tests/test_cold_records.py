"""Copy-only cold-records archive trial: byte-exact, crash-safe, loud on corrupt."""
import hashlib
import json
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


if __name__ == "__main__":
    unittest.main()
