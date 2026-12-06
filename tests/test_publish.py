"""Public snapshots use an independent index and preserve the source checkout."""
import hashlib
import json
import subprocess
import time
from unittest.mock import patch

from house import publish as publisher
from house.body import export, export_inputs
from house.home_work import git
from house.publish import BRANCH, publish
from house.public_history import decode, encode
from tests.support import HouseCase


class PublishTests(HouseCase):
    def pages_remote(self):
        remote = self.root / "pages.git"
        subprocess.run(["git", "init", "--bare", str(remote)], capture_output=True, check=True)
        git(self.repo, "remote", "add", "origin", str(remote))
        return remote, "refs/heads/" + BRANCH

    def commit_public_fixture(self):
        (self.repo / "site").mkdir()
        for name in ("index.html", "house.js", "house.css"):
            (self.repo / "site" / name).write_text("public " + name)
        git(self.repo, "add", ".")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test",
            "-c", "user.email=test@local", "commit", "-m", "Fixture")

    def fixed_observation(self):
        observed_at = time.time()

        def inputs(record, _=None, **kwargs):
            return export_inputs(record, observed_at, **kwargs)

        return patch.object(publisher, "export_inputs", side_effect=inputs)

    def test_publication_preserves_dirty_source_and_does_not_repeat_unchanged_views(self):
        (self.repo / "site").mkdir()
        for name in ("index.html", "house.js", "house.css"):
            (self.repo / "site" / name).write_text("committed " + name)
        git(self.repo, "add", ".")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test", "-c", "user.email=test@local",
            "commit", "-m", "Public fixture")
        (self.repo / "site/index.html").write_text("unfinished private edit")
        git(self.repo, "add", "site/index.html")
        before_index = (self.record.gitdir / "index").read_bytes()
        before_source = git(self.repo, "rev-parse", "HEAD")
        first = publish(self.record)
        second = publish(self.record)
        self.assertTrue(first["changed"])
        self.assertFalse(second["changed"])
        self.assertEqual(before_index, (self.record.gitdir / "index").read_bytes())
        self.assertEqual(before_source, git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual(git(self.repo, "show", BRANCH + ":index.html"), "committed index.html")
        public = decode(json.loads(git(self.repo, "show", BRANCH + ":history.json")))
        self.assertEqual(public["journal_head"], self.record.read()[2])

    def test_rejected_legacy_chain_is_preserved_and_replaced_by_a_clean_root(self):
        self.commit_public_fixture()
        remote, ref = self.pages_remote()
        first = publish(self.record, push=True)['commit']
        # Existing v1 snapshot and oversized ancestor, followed by a small tip.
        # Recovery must inspect all unpublished blobs, not only the latest tree.
        projection = decode(json.loads(git(self.repo, 'show', ref + ':history.json')))
        blob = self.record.git('hash-object', '-w', '--stdin', data=json.dumps(projection).encode()).decode().strip()
        huge = self.record.git('hash-object', '-w', '--stdin', data=b'x' * 120000).decode().strip()
        tree = self.record.git('mktree', data=f'100644 blob {blob}\thistory.json\n100644 blob {huge}\toversized\n'.encode()).decode().strip()
        bad = self.record.git('commit-tree', tree, '-p', first, data=b'rejected snapshot').decode().strip()
        small_tree = self.record.git('mktree', data=f'100644 blob {blob}\thistory.json\n'.encode()).decode().strip()
        tip = self.record.git('commit-tree', small_tree, '-p', bad, data=b'later unpublished snapshot').decode().strip()
        self.record.git('update-ref', ref, tip, first)
        before_index = (self.record.gitdir / 'index').read_bytes()
        before_source = git(self.repo, 'rev-parse', 'HEAD')
        before_ledger = self.record.read()[2]
        with patch('house.publish.MAX_PUBLIC_BLOB', 100000):
            fixed = publish(self.record, push=True)
        self.assertEqual(git(remote, 'rev-list', '--parents', ref), fixed['commit'])
        self.assertEqual(git(self.repo, 'rev-parse', 'refs/house-publication-recovery/' + tip), tip)
        self.assertEqual(git(remote, 'rev-parse', ref), fixed['commit'])
        with self.assertRaises(subprocess.CalledProcessError):
            git(remote, 'cat-file', '-e', huge)
        self.assertEqual(decode(json.loads(git(self.repo, 'show', ref + ':history.json')))['frames'], projection['frames'])
        self.assertEqual(before_index, (self.record.gitdir / 'index').read_bytes())
        self.assertEqual(before_source, git(self.repo, 'rev-parse', 'HEAD'))
        self.assertEqual(before_ledger, self.record.read()[2])
        self.assertFalse(publish(self.record, push=True)['changed'])
        # A rejected upload preserves the candidate and retries that exact commit.
        self.record.append('say', 'alice', {'text': 'A later public event'})
        hook = remote / 'hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n')
        hook.chmod(0o700)
        with self.assertRaises(subprocess.CalledProcessError):
            publish(self.record, push=True)
        retry_head = git(self.repo, 'rev-parse', ref)
        self.assertNotEqual(retry_head, fixed['commit'])
        self.assertEqual(git(remote, 'rev-parse', ref), fixed['commit'])
        hook.unlink()
        fixed = publish(self.record, push=True)
        self.assertFalse(fixed['changed'])
        self.assertEqual(fixed['commit'], retry_head)
        self.assertEqual(git(remote, 'rev-parse', ref), retry_head)
        # Oversized output fails before any publication ref can change.
        with patch('house.publish.MAX_PUBLIC_BLOB', 1), self.assertRaises(ValueError):
            publish(self.record, push=True)
        self.assertEqual(git(self.repo, 'rev-parse', ref), fixed['commit'])

    def test_unexpected_remote_tip_is_refused_by_both_push_paths(self):
        self.commit_public_fixture()
        remote, ref = self.pages_remote()
        first = publish(self.record, push=True)["commit"]
        tree = git(remote, "rev-parse", ref + "^{tree}")
        other = git(remote, "-c", "user.name=Test", "-c", "user.email=test@local",
                    "commit-tree", tree, "-m", "Unexpected remote tip")

        def move_after_read(record, name):
            self.assertEqual(name, ref)
            head = read_remote(record, name)
            self.assertEqual(head, first)
            git(remote, "update-ref", ref, other, first)
            return head

        read_remote = publisher.remote_pages_head
        for changed in (False, True):
            with self.subTest(changed=changed):
                if changed:
                    self.record.append("say", "alice", {"text": "New public content"})
                with patch.object(publisher, "remote_pages_head", side_effect=move_after_read):
                    with self.assertRaises(subprocess.CalledProcessError) as rejected:
                        publish(self.record, push=True)
                self.assertIn("--force-with-lease=" + ref + ":" + first, rejected.exception.cmd)
                self.assertIn(b"stale info", rejected.exception.stderr)
                self.assertEqual(git(remote, "rev-parse", ref), other)
                self.assertEqual(self.record.ref(publisher.VERIFIED_REMOTE_REF), first)
                with self.assertRaisesRegex(ValueError, "Pages branch diverged remotely"):
                    publish(self.record, push=True)
                self.assertEqual(git(remote, "rev-parse", ref), other)
                git(remote, "update-ref", ref, first, other)

    def test_matching_legacy_deployment_is_migrated_on_an_unchanged_view(self):
        self.commit_public_fixture()
        remote, ref = self.pages_remote()
        with self.fixed_observation():
            first = publish(self.record)["commit"]
            tree = git(self.repo, "rev-parse", first + "^{tree}")
            legacy = self.record.git("commit-tree", tree, "-p", first, data=b"Legacy deployment").decode().strip()
            self.record.git("update-ref", ref, legacy, first)
            git(self.repo, "push", "origin", ref)
            result = publish(self.record, push=True)
        self.assertTrue(result["changed"])
        self.assertEqual(git(remote, "rev-list", "--parents", ref), result["commit"])
        self.assertEqual(git(remote, "rev-parse", ref + "^{tree}"), tree)

    def test_push_without_post_push_confirmation_can_be_verified_on_retry(self):
        self.commit_public_fixture()
        remote, ref = self.pages_remote()
        first = publish(self.record, push=True)["commit"]
        self.record.append("say", "alice", {"text": "Upload before verification was interrupted"})

        with patch.object(publisher, "remote_pages_head", side_effect=[first, None]):
            with self.assertRaisesRegex(ValueError, "remote Pages commit not verified"):
                publish(self.record, push=True)
        local = self.record.ref(ref)
        self.assertNotEqual(local, first)
        self.assertEqual(git(remote, "rev-parse", ref), local)
        self.assertEqual(self.record.ref(publisher.VERIFIED_REMOTE_REF), first)

        self.assertEqual(publish(self.record, push=True),
                         {"changed": False, "commit": local, "pushed": True})
        self.assertEqual(self.record.ref(publisher.VERIFIED_REMOTE_REF), local)

    def test_unchanged_tree_uploads_a_local_candidate_without_cached_proof(self):
        self.commit_public_fixture()
        remote, ref = self.pages_remote()
        publish(self.record, push=True)
        self.record.append("say", "alice", {"text": "Built locally before upload"})
        with self.fixed_observation():
            local = publish(self.record)["commit"]
            (self.record.common / "house-home" / publisher.VERIFIED_TREE).unlink()
            result = publish(self.record, push=True)
        self.assertEqual(result, {"changed": False, "commit": local, "pushed": True})
        self.assertEqual(git(remote, "rev-list", "--parents", ref), local)


class PublishInPartsTests(HouseCase):
    def setUp(self):
        super().setUp()
        (self.repo / "site").mkdir()
        for name in ("index.html", "house.js", "house.css"):
            (self.repo / "site" / name).write_text("committed " + name)
        git(self.repo, "add", ".")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test", "-c", "user.email=test@local",
            "commit", "-m", "Public fixture")
        self.private = self.record.common / "house-home"

    def tree(self):
        return {path: blob for _, _, blob, path in (line.replace("\t", " ").split(" ", 3)
                for line in git(self.repo, "ls-tree", "-r", BRANCH).splitlines())}

    def shown(self, path):
        return self.record.git("show", BRANCH + ":" + path)

    def speak(self, count, start=0):
        for number in range(start, start + count):
            self.record.append("say", "alice", {"text": f"A distinct public remark number {number}"})

    def test_parts_are_sealed_stable_and_decode_to_the_full_projection(self):
        self.speak(12)
        with patch("house.publish.PART_TARGET", 800), patch("house.public_history.CHUNK", 4):
            self.assertTrue(publish(self.record)["changed"])
            first_tree, wire = self.tree(), json.loads(self.shown("history.json"))
            self.assertEqual(wire["version"], 4)
            self.assertEqual(json.loads(self.shown("head.json"))["history_version"], 4)
            everything = wire["nodes"] + [node for part in wire["parts"] for node in json.loads(self.shown(part["path"]))]
            self.assertTrue(any(len(node) == 1 and isinstance(node[0], list) for node in everything if isinstance(node, list)))
            self.assertGreaterEqual(len(wire["parts"]), 3)
            self.assertEqual(sorted(path for path in first_tree if path.startswith("history/")),
                             sorted(part["path"] for part in wire["parts"]))
            for number, part in enumerate(wire["parts"]):
                data = self.shown(part["path"])
                self.assertEqual(part["sha256"], hashlib.sha256(data).hexdigest())
                self.assertEqual(part["path"], f"history/part-{number:04d}-{part['sha256'][:16]}.json")
                self.assertEqual(part["nodes"], len(json.loads(data)))
                self.assertGreaterEqual(len(data), 800)
                self.assertEqual(data, json.dumps(json.loads(data), separators=(",", ":")).encode())
            head = json.loads(self.shown("head.json"))
            public = decode(wire, lambda path: self.shown(path))
            self.assertEqual(public, export(self.record, public["observed_at"]))
            self.assertEqual(head["journal_head"], public["journal_head"])
            # A later publication keeps every earlier part, byte for byte, and only appends.
            self.speak(12, 12)
            self.assertTrue(publish(self.record)["changed"])
            second_tree, later = self.tree(), json.loads(self.shown("history.json"))
            self.assertGreater(len(later["parts"]), len(wire["parts"]))
            self.assertEqual(later["parts"][:len(wire["parts"])], wire["parts"])
            for part in wire["parts"]:
                self.assertEqual(second_tree[part["path"]], first_tree[part["path"]])
            self.assertEqual(decode(later, lambda path: self.shown(path)),
                             export(self.record, decode(later, lambda path: self.shown(path))["observed_at"]))
            # Lost private part files are rebuilt from the cache with the same bytes.
            for file in (self.private / publisher.PARTS_DIR).iterdir():
                file.unlink()
            self.speak(1, 24)
            publish(self.record)
            for part in later["parts"]:
                self.assertEqual(self.tree()[part["path"]], second_tree[part["path"]])
            files = list((self.private / publisher.PARTS_DIR).iterdir())
            self.assertEqual(len(files), len(json.loads(self.shown("history.json"))["parts"]))
            self.assertTrue(all(file.stat().st_mode & 0o777 == 0o600 for file in files))
            # An unchanged record is not published again.
            self.assertFalse(publish(self.record)["changed"])

    def test_a_cache_without_parts_gets_boundaries_once_and_an_oversized_part_is_refused(self):
        from house.history_writer_store import WriterStore

        self.speak(12)
        with patch("house.publish.PART_TARGET", 800):
            publisher.history(self.record, self.private)
            with WriterStore(self.private) as writer:
                cache = writer.load()
                names = [part["path"] for part in cache.pop("parts")]
                writer.save(cache)
            with patch("house.publish.replay_context", side_effect=AssertionError("full replay")):
                publisher.history(self.record, self.private)
            with WriterStore(self.private) as writer:
                self.assertEqual([part["path"] for part in writer.load()["parts"]], names)
            self.speak(1, 99)
            with patch("house.publish.MAX_PUBLIC_BLOB", 700), self.assertRaises(ValueError):
                publish(self.record)

    def test_writer_resegments_a_legacy_part_over_the_structural_ceiling(self):
        from house import history_companion_publish as source
        from house.public_history import Encoder

        sample = {"x": "x" * 24}
        count = (publisher.PART_TARGET + 32) // 33
        encoder = Encoder([sample] * count, chunked=True)
        frame = encoder.intern({"seq": 1})
        root = encoder.intern({"version": 1, "house_id": "house", "journal_head": "journal",
                               "source_head": "source", "frames": encoder.sequence([frame])})
        cache = {"nodes": encoder.nodes, "parts": [{"nodes": count}]}
        self.assertGreater(count, source.MAX_PART_NODES)
        private = self.record.common / "house-home"
        body, files, changed = publisher.seal_history_parts(private, cache, encoder.nodes, count+1, root)
        self.assertTrue(changed)
        self.assertEqual(cache["parts"][0]["nodes"], source.MAX_PART_NODES)
        self.assertTrue(all(len(blob) <= source.MAX_PART_BYTES for blob in files.values()))
        same_body, same_files, changed = publisher.seal_history_parts(private, cache, encoder.nodes, count+1, root)
        self.assertFalse(changed)
        self.assertEqual((same_body, same_files), (body, files))
        self.assertEqual(source.PublicViews(body, files, segmented=True).frame_count, 1)

    def test_writer_includes_the_inline_tail_when_cutting_on_slots(self):
        from house import history_companion_publish as source
        from house.public_history import Encoder

        encoder = Encoder(chunked=True)
        encoder.intern([0] * 10)
        frame = encoder.intern({"seq": 1})
        persistent = len(encoder.nodes)
        root = encoder.intern({"version": 1, "house_id": "house", "journal_head": "journal",
                               "source_head": "source", "frames": encoder.sequence([frame])})
        cache = {"nodes": encoder.nodes}
        with patch.object(source, "MAX_PART_SLOTS", 12):
            body, parts, _ = publisher.seal_history_parts(
                self.record.common / "house-home", cache, encoder.nodes, persistent, root)
            self.assertEqual(cache["part_slots"], [])
            self.assertEqual(len(parts), 1)
            self.assertEqual(source.PublicViews(body, parts, segmented=True).frame_count, 1)

    def test_a_temporary_inline_tail_does_not_change_future_seals(self):
        from house import history_companion_publish as source

        private = self.record.common / "house-home"
        cache = {}
        first = [[0] * 3 for _ in range(2)] + [[0] * 5]
        final = [[0] * 3 for _ in range(3)] + [[0] * 5]
        with patch.object(source, "MAX_PART_SLOTS", 10):
            body, parts, _ = publisher.seal_history_parts(private / "warm", cache, first, 2, {"ref": 2})
            self.assertEqual(json.loads(body)["parts"][0]["nodes"], 2)
            self.assertEqual(len(parts), 1)
            self.assertFalse(cache["parts"])
            warm = publisher.seal_history_parts(private / "warm", cache, final, 3, {"ref": 3})
            cold = publisher.seal_history_parts(private / "cold", {}, final, 3, {"ref": 3})
        self.assertEqual(warm[:2], cold[:2])
        self.assertEqual(json.loads(warm[0])["parts"][0]["nodes"], 3)

    def test_a_previous_version_two_or_three_publication_is_replaced_and_decodes_without_parts(self):
        self.speak(3)
        publish(self.record)
        public = decode(json.loads(self.shown("history.json")), lambda path: self.shown(path))
        head = json.loads(self.shown("head.json"))
        entries = {name: self.shown(name) for name in self.tree() if "/" not in name}
        ref = "refs/heads/" + BRANCH
        for version, with_head in ((2, True), (2, False), (3, True), (3, False)):
            old = encode(public) | ({"version": 3, "parts": []} if version == 3 else {})
            entries["history.json"] = json.dumps(old, separators=(",", ":")).encode()
            entries["head.json"] = json.dumps({**head, "history_version": version} if version == 3 else
                                              {key: head[key] for key in head if key != "history_version"}).encode()
            if not with_head:
                del entries["head.json"]
            listing = "".join("100644 blob " + self.record.git("hash-object", "-w", "--stdin", data=body).decode().strip()
                              + "\t" + name + "\n" for name, body in entries.items())
            tree = self.record.git("mktree", data=listing.encode()).decode().strip()
            old = self.record.git("commit-tree", tree, data=b"version two").decode().strip()
            self.record.git("update-ref", ref, old)
            self.assertEqual(decode(json.loads(self.shown("history.json"))), public)
            result = publish(self.record)
            self.assertTrue(result["changed"])
            self.assertEqual(json.loads(self.shown("history.json"))["version"], 4)
            again = decode(json.loads(self.shown("history.json")), lambda path: self.shown(path))
            self.assertEqual(again["frames"], public["frames"])
            self.assertFalse(publish(self.record)["changed"])
