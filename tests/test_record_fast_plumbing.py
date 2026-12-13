"""Strict spawn-count tests for Record Git plumbing: init, ref, load, commit.

These tests count real ``git`` subprocess invocations through
``subprocess.run`` while the implementation still uses the stock Git paths,
so each test fails until the matching fast path lands. Fallback tests pin
the stock behaviour when loose state is absent or hooks are overridden.
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
from unittest import mock

from house.record import ANCHOR, Record
from tests.support import HouseCase


class _SpawnCounter:
    """Wrap subprocess.run, recording every Git invocation, calling through."""

    def __init__(self):
        self.calls: list[list[str]] = []
        self.real = subprocess.run

    def __call__(self, argv, *args, **kwargs):
        if isinstance(argv, (list, tuple)) and argv and argv[0] == "git":
            self.calls.append(list(argv))
        return self.real(argv, *args, **kwargs)

    def subcommands(self, name: str) -> list[list[str]]:
        # argv is ["git", "-C", <path>, <subcommand>, ...]
        return [call for call in self.calls if len(call) > 3 and call[3] == name]


def _counting():
    counter = _SpawnCounter()
    return counter, mock.patch("house.record.subprocess.run", counter)


class FastPlumbingTests(HouseCase):
    def fresh_repo(self, name="plain"):
        path = self.root / name
        path.mkdir()
        subprocess.run(["git", "init", "-q", str(path)], check=True,
                       capture_output=True)
        return path

    def test_init_uses_one_git_process(self):
        repo = self.fresh_repo()
        counter, patch = _counting()
        with patch:
            Record(repo)
        self.assertEqual(1, len(counter.calls), counter.calls)

    def test_ref_reads_loose_ref_without_git(self):
        expected = self.record.ref(ANCHOR)
        counter, patch = _counting()
        with patch:
            value = self.record.ref(ANCHOR)
        self.assertEqual(expected, value)
        self.assertEqual([], counter.calls)

    def test_ref_falls_back_to_git_for_packed_refs(self):
        subprocess.run(["git", "-C", str(self.repo), "pack-refs", "--all",
                        "--prune"], check=True, capture_output=True)
        self.assertFalse((self.repo / ".git" / ANCHOR).exists())
        expected = subprocess.run(
            ["git", "-C", str(self.repo), "show-ref", "--verify", "--hash",
             ANCHOR], capture_output=True, check=True).stdout.decode().strip()
        counter, patch = _counting()
        with patch:
            value = self.record.ref(ANCHOR)
        self.assertEqual(expected, value)
        self.assertGreaterEqual(len(counter.subcommands("show-ref")), 1)

    def test_load_chain_reuses_unchanged_head(self):
        self.record._load_chain()
        counter, patch = _counting()
        with patch:
            self.record._load_chain()
            self.record._load_chain()
        self.assertEqual([], counter.subcommands("rev-list"))
        # A different Record over the same repo still reports the same chain.
        other = Record(self.record.root)
        self.assertEqual(self.record._load_chain()[2], other._load_chain()[2])

    def test_append_uses_few_git_processes(self):
        counter, patch = _counting()
        with patch:
            self.record.append("say", "alice", {"text": "counted"})
        self.assertEqual([], counter.subcommands("hash-object"))
        self.assertEqual([], counter.subcommands("mktree"))
        self.assertEqual([], counter.subcommands("commit-tree"))
        self.assertEqual([], counter.subcommands("cat-file"))
        self.assertGreaterEqual(len(counter.subcommands("update-ref")), 1)
        self.assertLessEqual(len(counter.calls), 2, counter.calls)

    def test_commit_writes_loose_objects_without_object_git(self):
        event = {"id": "fast-commit-1", "op": "say", "actor": "alice",
                 "at": 1111111111.0, "data": {"text": "loose"}}
        head = self.record.read()[2]
        counter, patch = _counting()
        with patch:
            oid = self.record.commit(event, head)
        self.assertEqual([], counter.calls)
        show = self.record.journal_git("cat-file", "-p", oid).decode()
        self.assertIn("\nauthor House journal <house@local> ", "\n" + show)
        self.assertIn("\ncommitter House journal <house@local> ", "\n" + show)
        body = self.record.journal_git("show", f"{oid}:event.json")
        import json
        from house.governance import canonical
        self.assertEqual(canonical(event), body)
        fsck = subprocess.run(["git", "-C", str(self.repo), "fsck", "--strict"],
                              capture_output=True, text=True)
        self.assertEqual(0, fsck.returncode, fsck.stderr)

    def test_commit_uses_git_when_author_env_is_override(self):
        event = {"id": "fast-commit-2", "op": "say", "actor": "alice",
                 "at": 1111111111.0, "data": {"text": "outer"}}
        counter, patch = _counting()
        with patch, mock.patch.dict(os.environ, {"GIT_AUTHOR_NAME": "Outer"}):
            self.record.commit(event, self.record.read()[2])
        self.assertGreaterEqual(len(counter.subcommands("hash-object")), 1)

    def test_commit_uses_git_when_journal_git_is_mocked(self):
        real_git = self.record.journal_git
        called = []

        def fake_git(*args, data=None):
            called.append(args)
            return real_git(*args, data=data)

        event = {"id": "fast-commit-3", "op": "say", "actor": "alice",
                 "at": 1111111111.0, "data": {"text": "mocked"}}
        self.record.journal_git = fake_git
        try:
            self.record.commit(event, self.record.read()[2])
        finally:
            self.record.journal_git = real_git
        self.assertTrue(any(args[:1] == ("hash-object",) for args in called))

    def test_verified_read_uses_loose_objects_without_cat_file(self):
        counter, patch = _counting()

        def guard(argv, *args, **kwargs):
            if isinstance(argv, (list, tuple)) and len(argv) > 3 \
                    and argv[3] == "cat-file":
                raise AssertionError("cat-file must not run for looseobjects")
            return counter(argv, *args, **kwargs)

        with mock.patch("house.record.subprocess.run", side_effect=guard):
            state, events, _ = Record(self.repo).read()
        self.assertEqual(3, len(events))

    def test_verified_read_falls_back_to_cat_file_when_packed(self):
        subprocess.run(["git", "-C", str(self.repo), "repack", "-a", "-d",
                        "-q"], check=True, capture_output=True)
        counter, patch = _counting()
        with patch:
            _, events, _ = Record(self.repo).read()
        self.assertEqual(3, len(events))
        self.assertGreaterEqual(len(counter.subcommands("cat-file")), 1)
