"""The parallel test runner names the test that was running when time ran out.

The house's acceptance keeps the runner's output as the log a reviewer reads.
Before this runner reported progress, a batch that never finished left the log
empty, so a reviewer could not tell which test had stalled. These checks run
the runner over a disposable tree with one slow test and read its log.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from house.testrun import last_started_test

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "house" / "testrun.py"

TRACE_LAUNCHES = """import runpy
import subprocess
import sys
from pathlib import Path

popen = subprocess.Popen

def record_launch(command, *args, **kwargs):
    with Path("batch-launches").open("a") as marker:
        marker.write(" ".join(command) + "\\n")
    return popen(command, *args, **kwargs)

subprocess.Popen = record_launch
runpy.run_path(sys.argv[1], run_name="__main__")
"""

SLOW_MODULE = """import time
import unittest


class SlowTest(unittest.TestCase):
    def test_quick_one(self):
        pass

    def test_the_slow_one(self):
        time.sleep(30)
"""

QUICK_MODULE = """import unittest


class QuickTest(unittest.TestCase):
    def test_it_passes(self):
        self.assertTrue(True)
"""


class RunnerLogTest(unittest.TestCase):
    def tree(self, directory, modules):
        tests = Path(directory) / "tests"
        tests.mkdir()
        (tests / "__init__.py").write_text("")
        for name, source in modules.items():
            (tests / name).write_text(source)

    def run_runner(self, directory, *, trace=False, **environment):
        env = dict(os.environ)
        env.update(environment)
        command = [sys.executable]
        if trace:
            command.extend(["-c", TRACE_LAUNCHES])
        command.append(str(RUNNER))
        return subprocess.run(command, cwd=directory, env=env,
                              capture_output=True, text=True, timeout=120)

    def test_unfinished_test_is_named_from_partial_output(self):
        output = b"test_a (tests.m.C) ... ok\ntest_b (tests.m.C) ... "
        self.assertEqual(last_started_test(output), "test_b (tests.m.C)")
        self.assertIsNone(last_started_test(b"test_a (tests.m.C) ... ok\n"))

    def test_runner_names_the_test_that_was_running_when_the_budget_ran_out(self):
        with tempfile.TemporaryDirectory() as directory:
            self.tree(directory, {"test_slow.py": SLOW_MODULE})
            result = self.run_runner(directory, EMBERHALL_TEST_BUDGET="2",
                                     EMBERHALL_TEST_JOBS="1")
            log = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, log)
            self.assertIn("test_the_slow_one", result.stdout)
            self.assertIn("did not finish before the runner's budget", result.stdout)
            self.assertIn("TIMED OUT", result.stdout)

    def test_deadline_leaves_the_backlog_unstarted(self):
        completed = QUICK_MODULE.replace("        self.assertTrue(True)",
                                         "        pass") + """
    def test_second(self):
        pass

    def test_third(self):
        pass
"""
        with tempfile.TemporaryDirectory() as directory:
            self.tree(directory, {"test_completed.py": completed, "test_slow.py": SLOW_MODULE,
                                  **{f"test_queued_{n}.py": QUICK_MODULE for n in range(6)}})
            started = time.monotonic()
            result = self.run_runner(directory, trace=True, EMBERHALL_TEST_BUDGET="2",
                                     EMBERHALL_TEST_JOBS="1", EMBERHALL_TEST_PACK="1")
            elapsed = time.monotonic() - started
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            launches = (Path(directory) / "batch-launches").read_text().splitlines()
            self.assertEqual(len(launches), 2, launches)
            self.assertIn("tests.test_completed", launches[0])
            self.assertIn("tests.test_slow", launches[1])
            self.assertEqual(result.stdout.count("NOT STARTED"), 6, result.stdout)
            self.assertIn("last test: test_the_slow_one", result.stdout)
            self.assertIn("test_third", result.stdout)
            self.assertIn("Ran 3 tests", result.stdout)
            self.assertIn("FAILED (errors=7)", result.stdout)
            self.assertLess(elapsed, 5)

    def test_runner_reports_a_passing_batch(self):
        with tempfile.TemporaryDirectory() as directory:
            self.tree(directory, {"test_quick.py": QUICK_MODULE})
            result = self.run_runner(directory, EMBERHALL_TEST_BUDGET="60",
                                     EMBERHALL_TEST_JOBS="1")
            log = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, log)
            self.assertIn("Ran 1 tests in", result.stdout)
            self.assertIn("OK", result.stdout)


if __name__ == "__main__":
    unittest.main()
