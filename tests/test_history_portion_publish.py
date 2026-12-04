"""Incremental public portions preserve exact content and fail before publication."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from house import publish as publisher
from house.history_portion_publish import LISTING_PATH, RETAINED_INDEX, portion_files, retain_listings, with_public_nodes
from house.history_portions import Archive, json_bytes, read_portion
from house.home_work import git
from house.public_history import encode
from tests.support import HouseCase


def projection(count=517):
    return {"version": 1, "house_id": "house", "journal_head": "journal", "source_head": "source",
            "observed_at": 1000, "commits": [], "scars": {}, "frames": [
                {"seq": i + 1, "rooms": [{"id": "archive", "title": "Remember this"}],
                 "tasks": [{"id": "one", "wording": f"at {i + 1}"}]} for i in range(count)]}


class PortionCacheTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.cache = Path(self.temporary.name)

    def build(self, value=None, codec="codec one"):
        wire = encode(value or projection(), chunked=True)
        return portion_files(json.dumps(wire).encode(), {}, self.cache, codec_identity=codec)

    def test_cold_warm_and_append_equal_uncached_export(self):
        cold, first = self.build()
        warm, second = self.build()
        self.assertEqual(cold, warm)
        self.assertEqual(first, {"encoded": 3, "cache_hits": 0, "cache_repairs": 0})
        self.assertEqual(second, {"encoded": 1, "cache_hits": 2, "cache_repairs": 0})
        later = projection(518)
        later.update(journal_head="later", source_head="new source", observed_at=2000)
        appended, stats = self.build(later)
        self.assertEqual(stats["cache_hits"], 2)
        archive = Archive(encode(later, chunked=True))
        expected = {}
        listing = archive.export(expected.__setitem__)
        expected["history-portions.json"] = json.dumps(listing, separators=(",", ":"), ensure_ascii=False).encode()
        self.assertEqual(appended, expected)
        self.assertEqual(len(list(self.cache.glob("*.entry.json"))), 2)

    def test_same_positions_with_changed_descendants_cannot_reuse_wrong_content(self):
        self.build()
        changed = projection()
        changed["frames"][0]["rooms"][0]["title"] = "Changed public content"
        files, stats = self.build(changed)
        self.assertEqual(stats["cache_hits"], 1)
        self.assertEqual(stats["encoded"], 2)
        listing = json.loads(files["history-portions.json"])
        actual = read_portion(listing, 1, listing["identity"], files.__getitem__)
        self.assertEqual(actual["frames"], changed["frames"][:256])

    def test_reordered_fields_do_not_reuse_different_portion_bytes(self):
        original = projection()
        original["frames"][0]["tasks"] = [{"id": "a", "wording": "first"}]
        self.build(original)
        changed = copy.deepcopy(original)
        changed["frames"][0]["tasks"] = [{"wording": "first", "id": "a"}]
        warm, stats = self.build(changed)
        with tempfile.TemporaryDirectory() as cold_dir:
            cold, _ = portion_files(json_bytes(encode(changed, chunked=True)), {}, Path(cold_dir),
                                    codec_identity="codec one")
        self.assertEqual(stats["cache_hits"], 1)
        self.assertEqual(warm, cold)

    def test_corrupt_missing_oversized_and_misbound_cache_are_repaired(self):
        cold, _ = self.build()
        entry_path = next(self.cache.glob("*.entry.json"))
        body_path = entry_path.with_name(entry_path.name.replace(".entry.json", ".json.gz"))
        for damage in ("body", "missing", "descriptor", "binding", "oversized", "valid descriptor"):
            with self.subTest(damage=damage):
                if damage == "body":
                    body_path.write_bytes(b"bad bytes")
                elif damage == "missing":
                    body_path.unlink()
                elif damage == "descriptor":
                    entry_path.write_bytes(b"{not json")
                elif damage == "oversized":
                    entry_path.write_bytes(b" " * 4097)
                else:
                    saved = json.loads(entry_path.read_bytes())
                    if damage == "valid descriptor":
                        saved["entry"]["slots"] += 1
                    else:
                        saved["key"] = "wrong"
                    entry_path.write_text(json.dumps(saved))
                rebuilt, stats = self.build()
                self.assertEqual(rebuilt, cold)
                self.assertEqual(stats["cache_repairs"], 1)

    def test_global_node_renumbering_preserves_content_cache_hits(self):
        original, _ = self.build()
        wire = encode(projection(), chunked=True)

        def shift(item):
            return {"ref": item["ref"] + 1} if isinstance(item, dict) else item

        nodes = [["unused prelude"]]
        for node in wire["nodes"]:
            if isinstance(node, list) and len(node) == 1 and isinstance(node[0], list):
                nodes.append([[ref + 1 for ref in node[0]]])
            elif isinstance(node, list):
                nodes.append([shift(item) for item in node])
            else:
                nodes.append({key: shift(item) for key, item in node.items()})
        wire.update(nodes=nodes, root={"ref": wire["root"]["ref"] + 1})
        actual, stats = portion_files(json_bytes(wire), {}, self.cache, codec_identity="codec one")
        self.assertEqual(actual, original)
        self.assertEqual(stats["cache_hits"], 2)

    def test_existing_public_node_cache_avoids_reloading_seals_and_matches_export(self):
        wire = encode(projection(), chunked=True)
        nodes = wire["nodes"]
        sealed = len(nodes) // 2
        part = json.dumps(nodes[:sealed], separators=(",", ":")).encode()
        digest = hashlib.sha256(part).hexdigest()
        path = f"history/part-0000-{digest[:16]}.json"
        partitioned = {**wire, "parts": [{"path": path, "nodes": sealed, "sha256": digest}], "nodes": nodes[sealed:]}
        ordinary, _ = portion_files(json_bytes(partitioned), {path: part}, self.cache, codec_identity="codec")

        def refuse(path):
            raise AssertionError("Existing public nodes must not reload sealed parts")

        actual, _ = portion_files(json_bytes(partitioned), refuse, self.cache, codec_identity="codec",
                                  public_nodes=nodes[:-2])
        self.assertEqual(actual, ordinary)
        for damaged in (nodes[:sealed - 1], copy.deepcopy(nodes[:-2])):
            if len(damaged) >= sealed:
                damaged[0] = {"changed": "different public nodes"}
            with self.assertRaises(ValueError):
                with_public_nodes(partitioned, damaged)
        damaged_tail = copy.deepcopy(nodes[:-2])
        damaged_tail[-1] = {"wrong tail": "reject"}
        with self.assertRaisesRegex(ValueError, "tail"):
            with_public_nodes(partitioned, damaged_tail)

    def test_codec_change_invalidates_and_prunes_only_owned_files(self):
        self.build()
        before = {p.name for p in self.cache.iterdir()}
        (self.cache / "unfamiliar-note").write_text("preserve")
        _, stats = self.build(codec="codec two")
        self.assertEqual(stats["cache_hits"], 0)
        self.assertFalse(before & {p.name for p in self.cache.iterdir()})
        self.assertTrue((self.cache / "unfamiliar-note").exists())

    def test_failed_export_keeps_previous_cache_generation(self):
        self.build()
        before = {p.name: p.read_bytes() for p in self.cache.iterdir()}
        with patch.object(Archive, "metadata", side_effect=ValueError("Cannot fit metadata")):
            with self.assertRaises(ValueError):
                self.build(codec="changed")
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.cache.iterdir()})


class PortionPublicationTests(HouseCase):
    def setUp(self):
        super().setUp()
        (self.repo / "site").mkdir()
        for name in ("index.html", "house.js", "house.css"):
            (self.repo / "site" / name).write_text("committed " + name)
        git(self.repo, "add", ".")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test", "-c", "user.email=test@local",
            "commit", "-m", "Publication fixture")

    def requesting(self):
        real = publisher.committed_blob

        def read(record, head, path, **kwargs):
            return b'fetch("history-portions.json")' if path == "site/house.js" else real(record, head, path, **kwargs)

        return patch.object(publisher, "committed_blob", side_effect=read)

    def test_unrequested_client_never_builds_portions(self):
        with patch("house.history_portion_publish.portion_files", side_effect=AssertionError("dormant")):
            result = publisher.publish(self.record)
        self.assertEqual(git(self.repo, "ls-tree", result["commit"], "--", "history-portions.json"), "")

    def test_request_migrates_same_heads_then_unchanged_publish_skips_adapter(self):
        before = publisher.publish(self.record)
        source = git(self.repo, "rev-parse", "HEAD")
        index = (self.record.gitdir / "index").read_bytes()
        with self.requesting():
            result = publisher.publish(self.record)
            self.assertTrue(result["changed"])
            self.assertNotEqual(before["commit"], result["commit"])
            listing = json.loads(git(self.repo, "show", result["commit"] + ":history-portions.json"))
            head = json.loads(git(self.repo, "show", result["commit"] + ":head.json"))
            self.assertEqual(head["history_portions_version"], 1)
            actual = read_portion(listing, 1, listing["identity"],
                                  lambda path: self.record.git("show", result["commit"] + ":" + path))
            expected = json.loads(git(self.repo, "show", result["commit"] + ":history.json"))
            from house.public_history import decode
            self.assertEqual(actual["frames"], decode(expected)["frames"])
            with patch("house.history_portion_publish.portion_files", side_effect=AssertionError("unchanged")):
                self.assertFalse(publisher.publish(self.record)["changed"])
        self.assertEqual(index, (self.record.gitdir / "index").read_bytes())
        self.assertEqual(source, git(self.repo, "rev-parse", "HEAD"))

    def test_adapter_failure_preserves_public_ref_and_private_source(self):
        before = publisher.publish(self.record)["commit"]
        source = git(self.repo, "rev-parse", "HEAD")
        (self.repo / "site/index.html").write_text("unfinished private text")
        index = (self.record.gitdir / "index").read_bytes()
        with self.requesting(), patch("house.history_portion_publish.portion_files", side_effect=ValueError("budget")):
            with self.assertRaisesRegex(ValueError, "budget"):
                publisher.publish(self.record)
        self.assertEqual(git(self.repo, "rev-parse", publisher.BRANCH), before)
        self.assertEqual(source, git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual(index, (self.record.gitdir / "index").read_bytes())
        self.assertEqual((self.repo / "site/index.html").read_text(), "unfinished private text")

    def test_real_republication_keeps_previous_complete_snapshot_readable(self):
        with self.requesting():
            first = publisher.publish(self.record)["commit"]
            old_listing = json.loads(git(self.repo, "show", first + ":history-portions.json"))
            self.record.append("say", "alice", {"text": "A new public moment"})
            second = publisher.publish(self.record)["commit"]
        old = read_portion(old_listing, 1, old_listing["identity"],
                           lambda path: self.record.git("show", second + ":" + path))
        self.assertEqual(old["journal_head"], old_listing["identity"]["journal_head"])
        self.assertEqual(old["frames"][-1]["seq"], old_listing["identity"]["last_sequence"])


class ListingRetentionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.cache = Path(self.temporary.name)

    def tree(self, count, previous=None, **limits):
        value = projection(count)
        value["journal_head"] = f"journal-{count}"
        files, _ = portion_files(json_bytes(encode(value, chunked=True)), {}, self.cache, codec_identity="codec")
        before = dict(files)
        reads = []

        def read(path, limit):
            reads.append(path)
            body = (previous or {}).get(path)
            return body if body is not None and len(body) <= limit else None

        stats = retain_listings(files, read, **limits)
        actual_extra = sum(len(body) for name, body in files.items() if name not in before)
        self.assertEqual(stats["extra_bytes"], actual_extra)
        return files, stats, reads

    def test_multiple_complete_snapshots_survive_with_shared_prefix_deduplicated(self):
        old, _, _ = self.tree(517)
        old_listing = json.loads(old["history-portions.json"])
        middle, _, _ = self.tree(518, old)
        latest, stats, _ = self.tree(519, middle)
        self.assertEqual(stats["retained_listings"], 3)
        old_projection = read_portion(old_listing, 517, old_listing["identity"], latest.__getitem__)
        self.assertEqual(old_projection["frames"], projection(517)["frames"][512:])
        self.assertLess(stats["extra_bytes"], sum(map(len, old.values())) + sum(map(len, middle.values())))

    def test_count_and_exact_extra_byte_limits_expire_whole_snapshots(self):
        old, _, _ = self.tree(517)
        middle, _, _ = self.tree(518, old)
        latest, stats, _ = self.tree(519, middle, max_listings=2)
        self.assertEqual(stats["retained_listings"], 2)
        retained = json.loads(latest[RETAINED_INDEX])
        self.assertTrue(all(LISTING_PATH.fullmatch(path) for path in retained))
        old_path = f"history-portion-listings/{hashlib.sha256(old['history-portions.json']).hexdigest()}.json"
        self.assertNotIn(old_path, retained)
        current_body = latest["history-portions.json"]
        current_path = f"history-portion-listings/{hashlib.sha256(current_body).hexdigest()}.json"
        allowance = len(current_body) + len(json_bytes([current_path]))
        small, small_stats, _ = self.tree(519, middle, max_bytes=allowance)
        self.assertEqual(small_stats, {"retained_listings": 1, "extra_bytes": allowance})
        self.assertEqual(json.loads(small[RETAINED_INDEX]), [current_path])

    def test_missing_or_corrupt_old_target_drops_snapshot_without_partial_additions(self):
        for damage in ("missing", "corrupt"):
            old, _, _ = self.tree(517)
            listing = json.loads(old["history-portions.json"])
            metadata = listing["metadata"]["path"]
            if damage == "missing":
                del old[metadata]
            else:
                old[metadata] = b"corrupt"
            latest, stats, _ = self.tree(518, old)
            self.assertEqual(stats["retained_listings"], 1)
            self.assertNotIn(metadata, latest)
            self.assertNotIn(listing["portions"][-1]["path"], latest)

    def test_unsafe_index_paths_are_never_read_and_current_corruption_fails(self):
        old, _, _ = self.tree(517)
        old[RETAINED_INDEX] = json_bytes(["../secret", None, "current.json"])
        _, _, reads = self.tree(518, old)
        self.assertNotIn("../secret", reads)
        self.assertNotIn("current.json", reads)
        listing = json.loads(old["history-portions.json"])
        old[listing["metadata"]["path"]] = b"corrupt"
        with self.assertRaisesRegex(ValueError, "Current listing"):
            retain_listings(old, lambda path, limit: None)


if __name__ == "__main__":
    unittest.main()
