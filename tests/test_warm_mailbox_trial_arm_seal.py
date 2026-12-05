import copy
import hashlib
import json
import unittest

from scripts.warm_mailbox_installed_pair_report import FORMAT, capture_fields, plan_fields
from scripts.warm_mailbox_trial_arm_seal import NS_PER_MS, Unavailable, seal_arm


def encode(value):
    return json.dumps(value).encode()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def fixture():
    origin = 987_000_000_000
    launch = {
        "archive_sha256": digest("disposable-after-archive"), "install_sequence": 22,
        "runtime_sha256": digest("after-manifest"), "traffic_sha256": digest("fixture-traffic"),
        "process": digest("private-process"), "clock": digest("private-clock"),
        "origin_ns": origin, "first_tick": 16, "last_tick": 17,
    }
    identity = {key: launch[key] for key in ("archive_sha256", "process", "clock")}
    identity["runtime_binding"] = "executing-archive"
    plan = {
        "format": FORMAT, "traffic_sha256": launch["traffic_sha256"],
        "runtime_sha256": {"before": digest("before-manifest"), "after": launch["runtime_sha256"]},
        "arms": {
            "before": {"install_sequence": 21, "archive_sha256": digest("disposable-before-archive")},
            "after": {"install_sequence": 22, "archive_sha256": launch["archive_sha256"]},
        },
        "requests": [],
        "ticks": [{"id": "tick-a", "due_ms": 1000}, {"id": "tick-b", "due_ms": 2000}],
        "schedule": {"classes": ["mail", "jobs"], "window_ns": 250 * NS_PER_MS,
                     "load_offset_ms": 800, "horizon_ns": 3000 * NS_PER_MS},
        "max_tick_duration_ms": 750, "max_tick_lateness_ms": 1000,
    }
    batch = {"before": identity, "after": identity, "origin_ns": origin,
             "covered_through_ns": origin + 3000 * NS_PER_MS, "horizon_sha256": digest("horizon"),
             "requests": [], "samples": []}
    cases = ("unchanged", "external-append", "authority-allow", "authority-deny", "load", "load")
    for index, case in enumerate(cases):
        key = f"request-{index}"
        planned = {"id": key, "case": case, "input_sha256": digest(key),
                   "expected_reply_sha256": digest("expected-" + key)}
        plan["requests"].append(planned)
        enqueued = origin + (index * 100 if case != "load" else 900) * NS_PER_MS
        batch["requests"].append({
            "id": key, "input_sha256": planned["input_sha256"],
            "reply_sha256": planned["expected_reply_sha256"], "identity": identity,
            "occurrence_sha256": digest("private-join-" + key),
            "enqueued_ns": enqueued, "dispatch_ns": enqueued + 10 * NS_PER_MS,
            "done_ns": enqueued + (1800 if case == "load" else 20) * NS_PER_MS,
            "read_calls": 1, "replay_applies": int(case == "external-append"),
            "head_delta": int(case == "external-append"),
        })
    for index, planned in enumerate(plan["ticks"]):
        due = origin + planned["due_ms"] * NS_PER_MS
        ring_tick = 16 + index
        batch["samples"].append({
            "id": planned["id"], "before": identity, "after": identity, "miss_sha256": None,
            "began_ns": due + NS_PER_MS, "ended_ns": due + 2 * NS_PER_MS, "counts": [2, 0],
            "tick": {"identity": identity, "ring_tick": ring_tick, "slot": (ring_tick - 1) % 16,
                     "raw_sha256": digest(planned["id"]), "stable": True, "bytes": 1024, "spans": 3,
                     "dropped": 0, "faulted": False, "start_ns": due + 10 * NS_PER_MS,
                     "end_ns": due + 40 * NS_PER_MS, "serviced": True},
        })
    return plan, launch, batch


class SealArmTests(unittest.TestCase):
    def setUp(self):
        self.plan, self.launch, self.batch = fixture()

    def seal(self):
        return seal_arm(encode(self.plan), "after", self.launch, encode(self.batch))

    def test_canonical_projection_matches_report_and_hides_private_fields(self):
        expected = self.seal()
        self.assertEqual(expected.sha256, hashlib.sha256(expected.projection).hexdigest())
        result = json.loads(expected.projection)
        self.assertEqual(result["scope"], "controlled-archived-runtime")
        self.assertEqual(result["window"]["first_tick"], 16)
        self.assertEqual(result["window"]["last_tick"], 17)
        self.assertEqual(result["window"]["pending"][0], {"id": "tick-a", "counts": [2, 0]})
        self.assertEqual(result["window"]["missed_tick_ids"], [])
        capture = result["capture"]
        plan_sha = hashlib.sha256(encode(self.plan)).hexdigest()
        capture_fields(capture, "after", self.plan, plan_sha, *plan_fields(self.plan))
        for private in (self.launch["process"], self.launch["clock"], str(self.launch["origin_ns"]),
                        self.batch["requests"][0]["occurrence_sha256"]):
            self.assertNotIn(private.encode(), expected.projection)
        self.batch["requests"].reverse()
        self.batch["samples"].reverse()
        self.assertEqual(self.seal(), expected)

    def test_seals_witnessed_miss_and_retains_reply_mismatch(self):
        self.launch["last_tick"] = 16
        row = self.batch["samples"][1]
        row["tick"] = None
        row["miss_sha256"] = digest("host-miss")
        self.batch["requests"][3]["reply_sha256"] = digest("unexpected")
        result = json.loads(self.seal().projection)
        self.assertEqual(result["window"]["missed_tick_ids"], ["tick-b"])
        self.assertEqual([row["id"] for row in result["capture"]["ticks"]], ["tick-a"])
        self.assertEqual(result["capture"]["requests"][3]["reply_sha256"], digest("unexpected"))

    def test_refuses_swapped_archive_process_or_clock(self):
        original = self.batch["samples"][0]["tick"]["identity"]
        for field, label in (("archive_sha256", "archive-mismatch"), ("process", "process-mismatch"),
                             ("clock", "clock-unbound"), ("runtime_binding", "archive-mismatch")):
            with self.subTest(field=field):
                self.batch["samples"][0]["tick"]["identity"] = dict(original, **{field: digest("wrong")})
                with self.assertRaisesRegex(Unavailable, f"^{label}$"):
                    self.seal()
        self.batch["samples"][0]["tick"]["identity"] = original
        self.batch["origin_ns"] += NS_PER_MS
        with self.assertRaisesRegex(Unavailable, "^clock-unbound$"):
            self.seal()

    def test_refuses_deadline_edge_sample_and_late_tick(self):
        sample = self.batch["samples"][0]
        deadline = self.launch["origin_ns"] + 1250 * NS_PER_MS
        for row, field in ((sample, "ended_ns"), (sample["tick"], "start_ns")):
            with self.subTest(field=field):
                old = row[field]
                row[field] = deadline
                with self.assertRaisesRegex(Unavailable, "^incomplete-window$"):
                    self.seal()
                row[field] = old

    def test_refuses_missing_or_duplicated_aliases_and_occurrences(self):
        for rows, label in (("requests", "request-coverage"), ("samples", "incomplete-window")):
            original = self.batch[rows]
            for invalid in (original[:-1], original[:-1] + [original[0]]):
                with self.subTest(rows=rows, count=len(invalid)):
                    self.batch[rows] = invalid
                    with self.assertRaisesRegex(Unavailable, f"^{label}$"):
                        self.seal()
            self.batch[rows] = original
        self.batch["requests"][1]["occurrence_sha256"] = self.batch["requests"][0]["occurrence_sha256"]
        with self.assertRaisesRegex(Unavailable, "^request-coverage$"):
            self.seal()

    def test_refuses_partial_ring_and_unwitnessed_miss(self):
        sample = self.batch["samples"][1]
        original = sample["tick"]
        for changed in ({"ring_tick": 33}, {"slot": 1}, {"stable": False}, {"faulted": True}, {"dropped": 1}):
            with self.subTest(changed=changed):
                sample["tick"] = dict(original, **changed)
                with self.assertRaisesRegex(Unavailable, "^incomplete-window$"):
                    self.seal()
        sample["tick"] = None
        self.launch["last_tick"] = 16
        with self.assertRaisesRegex(Unavailable, "^incomplete-window$"):
            self.seal()

    def test_refuses_reordered_serial_observation_and_load_before_offset(self):
        for index, enqueued_ms in ((2, 50), (4, 799)):
            with self.subTest(index=index):
                row = self.batch["requests"][index]
                old = row["enqueued_ns"]
                row["enqueued_ns"] = self.launch["origin_ns"] + enqueued_ms * NS_PER_MS
                with self.assertRaisesRegex(Unavailable, "^request-coverage$"):
                    self.seal()
                row["enqueued_ns"] = old

    def test_refuses_timing_rounded_into_a_pass(self):
        tick = self.batch["samples"][0]["tick"]
        tick["end_ns"] = tick["start_ns"] + 750 * NS_PER_MS + 1
        with self.assertRaisesRegex(Unavailable, "^timing-quantization$"):
            self.seal()

    def test_refuses_duplicate_keys_nonfinite_and_unprojected_fields(self):
        for raw in (b'{"origin_ns":1,"origin_ns":2}', b'{"origin_ns":NaN}'):
            with self.subTest(raw=raw):
                with self.assertRaisesRegex(Unavailable, "^invalid-batch$"):
                    seal_arm(encode(self.plan), "after", self.launch, raw)
        self.batch["requests"][0]["argv"] = ["private"]
        with self.assertRaisesRegex(Unavailable, "^request-coverage$"):
            self.seal()

    def test_exact_frozen_plan_bytes_are_bound(self):
        first = self.seal()
        pretty = json.dumps(self.plan, indent=2).encode()
        second = seal_arm(pretty, "after", self.launch, encode(copy.deepcopy(self.batch)))
        self.assertNotEqual(first.sha256, second.sha256)
        self.assertEqual(json.loads(second.projection)["capture"]["plan_sha256"],
                         hashlib.sha256(pretty).hexdigest())


if __name__ == "__main__":
    unittest.main()
