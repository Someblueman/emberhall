"""Publishing while the history rebuilds (29 November): an upgrade no longer stops the public page."""
from __future__ import annotations

import marshal
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from house import publish as publisher
from tests.support import HouseCase


class PublishWhileRebuildingTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.private = Path(tempfile.mkdtemp(dir=self.root))
        for number in range(6):
            self.record.append("say", "alice", {"text": f"before the upgrade {number}"})

    def build(self, identity, private=None, notes=None):
        with patch("house.publish.code_identity", return_value=identity):
            return publisher._history_with_cache(self.record, private or self.private, 1_800_000_000.0, notes=notes)

    def rebuild(self, identity, seconds):
        with patch("house.publish.code_identity", return_value=identity):
            return publisher.advance_rebuild(self.record, self.private, time.monotonic() + seconds)

    def cached_code(self, name=publisher.HISTORY_CACHE):
        return marshal.loads((self.private / name).read_bytes())["code"]

    def test_new_events_publish_at_once_after_an_upgrade_and_the_rebuild_takes_over(self):
        self.build("old-code")
        for number in range(4):
            self.record.append("say", "bob", {"text": f"after the upgrade {number}"})
        events = len(self.record.read()[1])
        notes = {}
        _, summary, _, _ = self.build("new-code", notes=notes)
        self.assertTrue(notes["stale"])
        self.assertEqual(events, summary["seq"], "the new events are published straight away")
        self.assertEqual("mixed:old-code", self.cached_code(),
                         "the served cache still names the code that began it, and that newer code added to it")

        self.assertFalse(self.rebuild("new-code", -1)["promoted"], "no time left: the rebuild waits")
        self.assertEqual("mixed:old-code", self.cached_code())
        self.assertEqual({"replayed": events, "events": events, "promoted": True}, self.rebuild("new-code", 60))
        self.assertEqual("new-code", self.cached_code())
        self.assertFalse((self.private / publisher.REBUILD_CACHE).exists())

        notes = {}
        body, summary, parts, _ = self.build("new-code", notes=notes)
        self.assertFalse(notes["stale"])
        fresh = Path(tempfile.mkdtemp(dir=self.root))
        expected = self.build("new-code", private=fresh)
        self.assertEqual((expected[0], expected[1], expected[2]), (body, summary, parts),
                         "once promoted, the history is byte for byte a fresh build")

    def test_a_rebuild_begun_by_replaced_code_starts_again(self):
        self.build("old-code")
        self.record.append("say", "bob", {"text": "one more"})
        self.build("second-code")
        with patch("house.publish.extend_cache", wraps=publisher.extend_cache) as extend:
            self.rebuild("second-code", 60)
        self.assertEqual("second-code", self.cached_code())
        self.record.append("say", "bob", {"text": "and another"})
        (self.private / publisher.REBUILD_CACHE).write_bytes(marshal.dumps(
            publisher.new_cache("second-code") | {"head": "x"}))
        with patch("house.publish.code_identity", return_value="third-code"):
            cache = publisher.load_cache(self.record, self.private / publisher.REBUILD_CACHE,
                                         len(self.record.read()[1]), self.record.read()[2])
        self.assertIsNone(cache, "an empty or foreign rebuild is never resumed")
        self.assertEqual(1, extend.call_count)

    def test_an_old_cache_the_new_code_cannot_extend_stays_whole_and_the_rebuild_still_moves(self):
        self.build("old-code")
        served = (self.private / publisher.HISTORY_CACHE).read_bytes()
        self.record.append("say", "bob", {"text": "after"})
        (self.record.common / "house-home").mkdir(exist_ok=True)
        real = publisher.extend_cache

        def refuse_old(cache, events, **options):
            if cache["code"].endswith("old-code"):
                raise KeyError("context field the new code expects")
            return real(cache, events, **options)

        private = self.record.common / "house-home"
        private.joinpath(publisher.HISTORY_CACHE).write_bytes(served)
        with patch("house.publish.code_identity", return_value="new-code"), \
                patch("house.publish.extend_cache", side_effect=refuse_old), \
                patch("house.publish.advance_rebuild", wraps=publisher.advance_rebuild) as advance:
            with self.assertRaises(KeyError):
                publisher.publish(self.record, rebuild_budget=60)
        advance.assert_called_once()
        from house.history_writer_store import WriterStore

        with WriterStore(private, private / publisher.HISTORY_CACHE) as writer:
            self.assertEqual("new-code", writer.load()["code"],
                             "the finished rebuild replaced the cache the new code could not extend")

    def test_publish_advances_the_rebuild_only_after_serving_an_old_cache(self):
        (self.record.common / "house-home").mkdir(exist_ok=True)

        def served(stale):
            def fake(record, *, push, notes):
                notes["stale"] = stale
                return {"changed": True}
            return fake

        with patch("house.publish._publish", side_effect=served(False)), \
                patch("house.publish.advance_rebuild") as advance:
            self.assertEqual({"changed": True}, publisher.publish(self.record))
        advance.assert_not_called()
        with patch("house.publish._publish", side_effect=served(True)), \
                patch("house.publish.advance_rebuild", return_value={"promoted": False}) as advance:
            before = time.monotonic()
            result = publisher.publish(self.record, rebuild_budget=100)
        self.assertEqual({"changed": True, "rebuild": {"promoted": False}}, result)
        deadline = advance.call_args.args[2]
        self.assertTrue(before + 100 <= deadline <= time.monotonic() + 100)
