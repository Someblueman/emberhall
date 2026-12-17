"""Rehearse a disk-full error before a scoped finish can enter the journal."""
import argparse
import base64
import errno
import hashlib
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BODY = b"Still in the room after the refused filing.\n"


def exercise(archive, expected):
    archive_bytes = archive.read_bytes()
    actual = hashlib.sha256(archive_bytes).hexdigest()
    if actual != expected:
        raise ValueError("archive SHA-256 differs from expected pin")
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(archive), str(ROOT)]
    from house import mailbox
    from tests.test_mailbox import MailboxCase

    if not Path(mailbox.__file__).is_relative_to(archive):
        raise AssertionError("mailbox did not load from pinned archive")

    case = MailboxCase()
    try:
        case.setUp()
        # The test fixture generates a local package. Replace its bytes before
        # any client starts so both ends execute the same installed code.
        case.runtime.write_bytes(archive_bytes)
        case.arrive()
        actor = ("--as", case.resident)
        case.call("task", "owned", *actor, "--title", "File artifact",
                  "--description", "File the finished artifact from the private room.")
        case.call("claim", "owned", *actor, "--expect", "0", "--token", "fixture-token",
                  "--seconds", "600")
        artifact_file = case.workspace / "source.txt"
        artifact_file.write_bytes(BODY)
        before, _, head = case.record.read()
        token = ("--token", "fixture-token")
        finish = ("finish", "owned", *actor, *token, "--result", "Filed after recovery",
                  "--artifact", "source.txt")
        refused = (*finish, "--request", "finish-before-recovery")
        commit = case.record.commit
        failed = []

        def precommit(event, parent):
            if event["op"] == "finish":
                failed.append(event["id"])
                raise OSError(errno.ENOSPC, "fixture journal object write")
            return commit(event, parent)

        with patch.object(case.record, "commit", side_effect=precommit):
            error = case.collect(case.start(*refused), success=False)

        state, _, rejected_head = case.record.read()
        case.assertIn("OSError: [Errno 28] fixture journal object write", error)
        case.assertEqual(len(failed), 1)
        case.assertEqual(head, rejected_head)
        case.assertNotIn(failed[0], state["receipts"])
        case.assertEqual(state["tasks"]["owned"], before["tasks"]["owned"])
        case.assertEqual(state["tasks"]["owned"]["status"], "claimed")
        case.assertGreater(state["tasks"]["owned"]["until"], time.time())
        case.assertEqual(artifact_file.read_bytes(), BODY)

        replay = case.collect(case.start(*refused), success=False)
        case.assertEqual(error, replay)
        case.assertEqual(case.record.read()[2], head)
        recovered = case.call(*finish, "--request", "finish-after-recovery")
        state, events, _ = case.record.read()
        task = state["tasks"]["owned"]
        case.assertEqual(task["status"], "done")
        case.assertEqual(state["receipts"][recovered["request"]], recovered["sequence"])
        case.assertEqual([event["id"] for event in events if event["op"] == "finish"],
                         [recovered["request"]])
        artifact = task["artifacts"]["source.txt"]
        finish_artifact = events[task["finished_at"] - 1]["data"]["artifacts"]["source.txt"]
        case.assertEqual(base64.b64decode(finish_artifact["base64"], validate=True), BODY)
        case.assertEqual(artifact["sha256"], hashlib.sha256(BODY).hexdigest())
        case.assertEqual((case.repo / "source.txt").read_bytes(), b"base\n")
        print(f"archive: {archive} SHA-256 {actual}")
        print("ENOSPC before journal object write: no accepted receipt; live claim and room bytes retained")
        print("After recovery: original request replayed the refusal; a fresh request filed exactly once")
        print(f"frozen artifact SHA-256 {artifact['sha256']}")
    finally:
        case.doCleanups()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="installed runtime path from its activation receipt")
    parser.add_argument("sha256", help="expected archive SHA-256 from that receipt")
    args = parser.parse_args()
    exercise(args.archive.resolve(strict=True), args.sha256)
