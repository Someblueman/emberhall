"""Renovations an owner upgrade delivered are recorded as installed by that upgrade."""
import copy
import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path

from house import course, renovation
from house.model import apply_event

CONTROLLER = "watch-keeper"
UPGRADE = "upgrade-20261128-parked-projects"


def sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def state(*, migrated=True, status="failed", enacted=40, upgrade_sequence=50, installed_home="b" * 64):
    migrations = {course.SCOPE: {"sequence": 1}, UPGRADE: {
        "sequence": upgrade_sequence, "source_head": "c" * 40, "runtime_sha256": "e" * 64, "test_count": 7,
        "protected_files": {"house/home.py": installed_home, "house/mailbox.py": "m" * 64}}}
    if migrated:
        migrations[renovation.DELIVERED] = {"sequence": 60}
    return {"sequence": 70, "at": 100.0, "maintenance": {"migrations": migrations},
            "proposals": {"reno-1": {"status": "enacted", "installation": status}},
            "council": {"rules": {"reno-1": {
                "mode": "renovation", "status": status, "enacted_sequence": enacted,
                "renovation": {"source_commit": "a" * 40, "summary": "s",
                               "files": {"house/home.py": "b" * 64, "house/mailbox.py": "m" * 64}}}}}}


def event(**data):
    return {"op": "renovation-delivered", "actor": CONTROLLER, "at": 101.0,
            "data": {"proposal": "reno-1", "owner_migration": UPGRADE} | data}


class ReducerTests(unittest.TestCase):
    def test_a_failed_renovation_becomes_installed_by_the_upgrade_and_names_changed_files(self):
        current = state(installed_home="9" * 64)
        renovation.apply(current, event())
        rule = current["council"]["rules"]["reno-1"]
        self.assertEqual("installed", rule["status"])
        self.assertEqual(UPGRADE, rule["delivered_by"])
        self.assertEqual(["house/home.py"], rule["changed_since"])
        self.assertEqual("installed", current["proposals"]["reno-1"]["installation"])
        self.assertEqual({"source_head": "c" * 40, "runtime_sha256": "e" * 64, "test_count": 7, "at": 101.0,
                          "sequence": 71, "owner_migration": UPGRADE, "changed_since": ["house/home.py"]},
                         current["maintenance"]["renovations"]["reno-1"])

    def test_an_awaiting_renovation_leaves_the_queue(self):
        current = state(status="approved")
        self.assertEqual(["reno-1"], renovation.pending(current))
        renovation.apply(current, event())
        self.assertEqual([], renovation.pending(current))
        self.assertEqual([], current["council"]["rules"]["reno-1"]["changed_since"])

    def test_refusals(self):
        cases = [
            (state(migrated=False), event(), "not installed yet"),
            (state(status="installed"), event(), "not awaiting"),
            (state(upgrade_sequence=30), event(), "came before"),
            (state(), event(owner_migration="course-correction-20261115"), "not an installed owner upgrade"),
            (state(), event(owner_migration="upgrade-20261201-missing"), "not an installed owner upgrade"),
            (state(), event(extra=1), "invalid council fields"),
            (state(), event() | {"actor": "resident-x"}, "coordinator"),
        ]
        for current, item, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                renovation.apply(current, item)

    def test_the_journal_routes_the_new_operation(self):
        current = state() | {"house_id": "h", "receipts": {}, "residents": {CONTROLLER: {"awake": True}}}
        current = apply_event(current, event() | {"id": "renovation-reno-1-delivered"})
        self.assertEqual("installed", current["council"]["rules"]["reno-1"]["status"])


class FakeRecord:
    def __init__(self, root: Path, value: dict):
        self.root, self.value, self.appended = root, value, []

    def read(self):
        return self.value, [], None

    def append(self, op, actor, data, request):
        item = {"op": op, "actor": actor, "at": 101.0, "data": data}
        renovation.apply(self.value, item)
        self.value["sequence"] += 1
        self.appended.append((op, actor, data, request))


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=T", "-c", "user.email=t@local",
                           "-c", "commit.gpgsign=false", *args],
                          check=True, capture_output=True, text=True).stdout.strip()


class RecordDeliveredTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        git(self.root, "init", "-q", "-b", "main")
        (self.root / "house").mkdir()
        (self.root / "house" / "home.py").write_text("base\n")
        git(self.root, "add", "-A"); git(self.root, "commit", "-qm", "base")
        self.base = git(self.root, "rev-parse", "HEAD")
        (self.root / "house" / "home.py").write_text("renovated\n")
        git(self.root, "commit", "-qam", "renovation")
        self.source = git(self.root, "rev-parse", "HEAD")
        (self.root / "house" / "home.py").write_text("renovated\nand later\n")
        git(self.root, "commit", "-qam", "later")
        self.head = git(self.root, "rev-parse", "HEAD")

    def value(self, *, source=None, enacted_hash=None, migrated=True):
        current = state(migrated=migrated)
        current["council"] = current["council"] | {"authorized_by": "keeper-01"}
        rule = current["council"]["rules"]["reno-1"]
        rule["renovation"] = {"source_commit": source or self.source, "summary": "s",
                              "files": {"house/home.py": enacted_hash or sha(b"renovated\n")}}
        current["maintenance"]["migrations"][UPGRADE].update(
            source_head=self.head, protected_files={"house/home.py": sha(b"renovated\nand later\n")})
        return current

    def test_records_a_renovation_the_running_upgrade_contains(self):
        record = FakeRecord(self.root, self.value())
        self.assertEqual([{"proposal": "reno-1", "owner_migration": UPGRADE}],
                         renovation.record_delivered(record)["delivered"])
        self.assertEqual("delivered-renovation-reno-1", record.appended[0][3])
        self.assertEqual(["house/home.py"], record.value["council"]["rules"]["reno-1"]["changed_since"])
        self.assertEqual({"delivered": [], "errors": {}}, renovation.record_delivered(record))

    def test_leaves_a_renovation_the_upgrade_does_not_contain(self):
        git(self.root, "checkout", "-q", "-b", "side", self.base)
        (self.root / "house" / "home.py").write_text("renovated on a side branch\n")
        git(self.root, "commit", "-qam", "side renovation")
        side = git(self.root, "rev-parse", "HEAD")
        record = FakeRecord(self.root, self.value(source=side, enacted_hash=sha(b"renovated on a side branch\n")))
        self.assertEqual([], renovation.record_delivered(record)["delivered"])
        self.assertEqual("failed", record.value["council"]["rules"]["reno-1"]["status"])

    def test_credits_an_upgrade_that_installed_the_exact_bytes_from_a_copied_commit(self):
        git(self.root, "checkout", "-q", "-b", "side", self.base)
        (self.root / "house" / "home.py").write_text("renovated\n")
        git(self.root, "commit", "-qam", "copied elsewhere")
        side = git(self.root, "rev-parse", "HEAD")
        value = self.value(source=side)
        value["maintenance"]["migrations"][UPGRADE]["protected_files"] = {"house/home.py": sha(b"renovated\n")}
        record = FakeRecord(self.root, value)
        self.assertEqual(1, len(renovation.record_delivered(record)["delivered"]))
        self.assertEqual([], record.value["council"]["rules"]["reno-1"]["changed_since"])

    def test_does_not_credit_an_upgrade_that_reverted_the_renovation(self):
        (self.root / "house" / "home.py").write_text("base\n")
        git(self.root, "commit", "-qam", "revert")
        value = self.value()
        value["maintenance"]["migrations"][UPGRADE].update(
            source_head=git(self.root, "rev-parse", "HEAD"), protected_files={"house/home.py": sha(b"base\n")})
        record = FakeRecord(self.root, value)
        self.assertEqual([], renovation.record_delivered(record)["delivered"])

    def test_leaves_a_renovation_whose_source_does_not_hold_its_enacted_files(self):
        record = FakeRecord(self.root, self.value(enacted_hash="0" * 64))
        self.assertEqual([], renovation.record_delivered(record)["delivered"])

    def test_one_refused_candidate_does_not_stop_the_others(self):
        value = self.value()
        second = copy.deepcopy(value["council"]["rules"]["reno-1"]) | {"enacted_sequence": 41}
        value["council"]["rules"]["reno-2"] = second
        value["proposals"]["reno-2"] = {"status": "enacted", "installation": "failed"}
        record = FakeRecord(self.root, value)
        original = record.append

        def append(op, actor, data, request):
            if data["proposal"] == "reno-1":
                raise ValueError("duplicate request id in journal")
            original(op, actor, data, request)
        record.append = append
        report = renovation.record_delivered(record)
        self.assertEqual(["reno-2"], [item["proposal"] for item in report["delivered"]])
        self.assertIn("reno-1", report["errors"])

    def test_does_nothing_before_the_migration(self):
        record = FakeRecord(self.root, self.value(migrated=False))
        self.assertEqual({"delivered": [], "errors": {}}, renovation.record_delivered(record))
        self.assertEqual([], record.appended)


if __name__ == "__main__":
    unittest.main()
