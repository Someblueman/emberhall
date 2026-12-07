import contextlib
import io
import json
import subprocess
import unittest
from unittest.mock import patch

import ask


TASK = "narrow-ledger-select-cut"
FINISH = {
    "op": "finish",
    "fields": {"task": TASK},
    "sequence": 100932,
    "id": "canonical-finish-receipt",
    "at": 1796634418.482893,
}


class AskTests(unittest.TestCase):
    def run_question(self, *rows, task=TASK):
        trace = {
            "selector": {"task": task},
            "summary_at_head": {"status": "done"},
            "page": {"omitted_earlier": 5},
            "events": rows,
        }
        output = io.StringIO()
        with patch("ask.subprocess.run") as run, contextlib.redirect_stdout(output):
            run.return_value.stdout = json.dumps(trace).encode()
            code = ask.main([f"When was task {task} finished?"])
            run.assert_called_once_with(
                [str(ask.ROOM / ".house-client"), "lens", f"--task={task}",
                 "--limit", "12"],
                cwd=ask.ROOM, capture_output=True, check=True, timeout=ask.CLIENT_TIMEOUT,
            )
        return code, output.getvalue()

    def test_cites_finish_row(self):
        code, output = self.run_question(FINISH, dict(FINISH, op="say"))
        self.assertEqual(code, 0)
        self.assertEqual(output, f"Task {TASK} finished at 2026-12-07T09:06:58+00:00.\n"
                         "Journal sequence 100932 · receipt canonical-finish-receipt\n")

    def test_empty_page_is_unanswered(self):
        code, output = self.run_question()
        self.assertEqual(code, 1)
        self.assertIn("cannot answer", output)
        self.assertNotIn("receipt", output)

    def test_ignores_reports_and_finishes_for_other_tasks(self):
        code, output = self.run_question(
            dict(FINISH, op="say", detail="I finished it"),
            dict(FINISH, fields={"task": "other-task"}),
        )
        self.assertEqual(code, 1)
        self.assertIn("cannot answer", output)

    def test_task_is_one_literal_argument(self):
        code, _ = self.run_question(task="--example; echo hi")
        self.assertEqual(code, 1)

    def test_invalid_question_does_not_dispatch(self):
        with patch("ask.subprocess.run") as run, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                ask.main(["Which task finished first?"])
        self.assertEqual(error.exception.code, 2)
        run.assert_not_called()

    def test_source_errors_are_distinct_from_unanswered(self):
        responses = (
            subprocess.TimeoutExpired(".house-client", ask.CLIENT_TIMEOUT),
            subprocess.CalledProcessError(2, ".house-client"),
            b"not JSON",
            b'{"selector":{"task":"wrong-task"},"events":[]}',
            json.dumps({"selector": {"task": TASK}, "events": [dict(FINISH, at=None)]}).encode(),
        )
        for response in responses:
            with self.subTest(response=response):
                output, errors = io.StringIO(), io.StringIO()
                with (patch("ask.subprocess.run") as run, contextlib.redirect_stdout(output),
                      contextlib.redirect_stderr(errors)):
                    if isinstance(response, Exception):
                        run.side_effect = response
                    else:
                        run.return_value.stdout = response
                    self.assertEqual(ask.main([f"When was task {TASK} finished?"]), 3)
                self.assertEqual(output.getvalue(), "")
                self.assertIn("Could not read a verified result", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
