"""Replay host probe outcomes without changing the room's permissions."""

import errno
import subprocess
import unittest
from unittest.mock import patch

from tests.room_capabilities import requires_host_integration


class HostIntegrationPreflightTests(unittest.TestCase):
    @requires_host_integration
    def passing_body(self):
        return "ran"

    @requires_host_integration
    def failing_body(self):
        self.fail("deliberate regression")

    def test_supported_room_preserves_pass_and_failure(self):
        with patch("tests.room_capabilities.subprocess.run", return_value=None) as run:
            self.assertEqual(self.passing_body(), "ran")
            with self.assertRaisesRegex(AssertionError, "deliberate regression"):
                self.failing_body()
        self.assertEqual(run.call_count, 4)

    def test_each_known_denial_names_the_prerequisite(self):
        denied_ps = PermissionError(errno.EPERM, "Operation not permitted")
        denied_sandbox = subprocess.CalledProcessError(
            71, "sandbox-exec",
            stderr="sandbox-exec: sandbox_apply: Operation not permitted\n",
        )
        for outcomes, name in [
            ([denied_ps, None], "ps"),
            ([None, denied_sandbox], "sandbox-exec"),
        ]:
            with self.subTest(name=name), patch(
                "tests.room_capabilities.subprocess.run", side_effect=outcomes
            ), self.assertRaisesRegex(unittest.SkipTest, f"room-limited: {name}"):
                self.passing_body()

    def test_unexpected_probe_errors_remain_errors(self):
        for error in (
            FileNotFoundError(errno.ENOENT, "missing executable"),
            subprocess.TimeoutExpired("ps", 5),
            subprocess.CalledProcessError(1, "sandbox-exec", stderr="invalid profile"),
        ):
            with self.subTest(error=error), patch(
                "tests.room_capabilities.subprocess.run",
                side_effect=[PermissionError(errno.EPERM, "Operation not permitted"), error],
            ), self.assertRaises(type(error)):
                self.passing_body()
