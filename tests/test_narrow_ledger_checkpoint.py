"""Exercise the bounded checkpoint replay on disposable Git journals."""
from unittest.mock import patch

from house import record_checkpoint
from house.record import ANCHOR, Record
from scripts.narrow_ledger_checkpoint import replay_tail
from tests.support import HouseCase


class NarrowLedgerCheckpointTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.checkpoint_dir = self.root / "sealed"
        self.checkpoint_dir.mkdir(mode=0o700)
        key = self.checkpoint_dir / record_checkpoint.KEY_NAME
        key.write_bytes(b"x" * 32)
        key.chmod(0o600)
        self.checkpoint = self.seal(self.record)
        self.reader = Record(self.repo, checkpoint_dir=None)

    def seal(self, record):
        state, _, head = record.read()
        return record_checkpoint.save_checkpoint(
            self.checkpoint_dir, record.ref(ANCHOR), head, state["sequence"], state,
        )

    def test_exact_tail_matches_stock_and_uses_a_bounded_git_walk(self):
        self.record.append("task", "alice", {
            "task": "next", "title": "Next", "description": "Compare both replays",
        })
        self.record.append("sleep", "bob", {"through": 2, "note": "Before sleep"})
        expected, _, head = Record(self.repo, checkpoint_dir=None).read()
        checkpoint_bytes = self.checkpoint.read_bytes()
        with patch.object(self.reader, "git", wraps=self.reader.git) as git:
            self.assertEqual(
                replay_tail(self.reader, self.checkpoint_dir, max_tail=2),
                (expected, head, 2),
            )
        walks = [call.args for call in git.call_args_list if call.args[0] == "rev-list"]
        self.assertEqual(walks, [("rev-list", "--first-parent", "--max-count=3", head)])
        self.assertEqual(self.checkpoint.read_bytes(), checkpoint_bytes)
        with self.assertRaisesRegex(ValueError, "outside the bounded"):
            replay_tail(self.reader, self.checkpoint_dir, max_tail=1)

    def test_already_at_checkpoint_needs_no_commit_walk(self):
        expected, _, head = self.record.read()
        with patch.object(self.reader, "git") as git:
            self.assertEqual(
                replay_tail(self.reader, self.checkpoint_dir, max_tail=0),
                (expected, head, 0),
            )
        git.assert_not_called()

    def test_ignores_damaged_prefix_event_but_rejects_damaged_tail_event(self):
        tail_head = self.record.append("say", "alice", {"text": "Tail"})["head"]
        expected, _, head = self.record.read()
        for commit in (self.record.ref(ANCHOR), tail_head):
            blob = self.record.git("rev-parse", f"{commit}:event.json").decode().strip()
            (self.record.common / "objects" / blob[:2] / blob[2:]).unlink()
            if commit != tail_head:
                self.assertEqual(
                    replay_tail(self.reader, self.checkpoint_dir, max_tail=2),
                    (expected, head, 1),
                )
        with self.assertRaisesRegex(ValueError, "missing journal object"):
            replay_tail(self.reader, self.checkpoint_dir, max_tail=2)

    def test_refuses_a_sealed_checkpoint_from_a_divergent_copy(self):
        bundle = self.root / "common.bundle"
        self.record.bundle(str(bundle))
        branch = Record(self.new_repo("branch"), checkpoint_dir=None)
        branch.restore(str(bundle), self.record.ref(ANCHOR))
        branch.append("say", "alice", {"text": "Only on the branch"})
        self.seal(branch)
        self.record.append("say", "alice", {"text": "Only on the original"})
        with self.assertRaisesRegex(ValueError, "outside the bounded"):
            replay_tail(self.reader, self.checkpoint_dir, max_tail=8)

    def test_refuses_an_unsealed_base_before_fetching_commits(self):
        original = self.checkpoint.read_bytes()
        self.checkpoint.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        with patch.object(self.reader, "git") as git:
            with self.assertRaisesRegex(ValueError, "no authenticated checkpoint"):
                replay_tail(self.reader, self.checkpoint_dir, max_tail=8)
        git.assert_not_called()

    def test_refuses_a_reducer_that_requires_the_archived_prefix(self):
        self.record.append("say", "alice", {"text": "Tail"})

        def history_dependent_reducer(state, event, *, prior_events):
            len(prior_events)
            self.fail("the reducer must never see a partial history")

        with patch("scripts.narrow_ledger_checkpoint.apply_event", history_dependent_reducer):
            with self.assertRaisesRegex(ValueError, "needs earlier journal events"):
                replay_tail(self.reader, self.checkpoint_dir, max_tail=8)
