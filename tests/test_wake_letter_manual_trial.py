"""Exercise trial dispatch with real mailbox framing and verified disposable records."""
import json
from unittest.mock import patch

from house import council, mailbox, wake_policy, windows
from house.record import Record
from house.governance import canonical
from scripts import wake_letter_manual_trial as trial
from tests.test_council import approval as council_approval
from tests.test_mailbox import MailboxCase
from tests.test_wake_policy import approval as wake_approval


EXPECTED_LIMITS = {**wake_policy.OWNER_LIMITS, **windows.LIMITS}
FULL_TEXT = "Full corrected letter fixture. Read the rules and route help through the controller."


class ManualTrialTests(MailboxCase):
    def setUp(self):
        append = Record.append

        def launch(record, op, actor, data, *args, **kwargs):
            if op == "life" and data["kind"] == "run-start":
                # Limit the synthetic authorization to this disposable house.
                self.enterContext(patch.object(council, "APPROVED_HOUSE", record.read_state()["house_id"]))
                append(record, "council-authorize", "alice", council_approval())
                append(record, "council-wake-authorize", "alice", wake_approval())
                data = {**data, "policy_revision": wake_policy.active_policy(record.read_state())["revision"]}
            return append(record, op, actor, data, *args, **kwargs)

        self.enterContext(patch.object(windows, "enabled", return_value=True))
        with patch.object(Record, "append", launch):
            super().setUp()
        self.arrive()
        self.state = self.record.read_state()
        self.policy = wake_policy.active_policy(self.state)
        self.rules_revision = self.state["rule_revision"]

    def get_manual(self, role, *, actor=None, wake=None, rules=None, revision=None,
                   full_text=FULL_TEXT, expected_text=None):
        _, expected = trial.build_manual(
            self.state, self.policy, role, full_text if expected_text is None else expected_text
        )
        argv = trial.command_arguments(
            actor or self.resident, wake or self.policy["revision"],
            rules or self.rules_revision, revision or expected
        )
        def parse(args, repo, workspace, assigned_actor):
            return trial.parse_command(args, assigned_actor)

        def dispatch(args, *, record):
            return trial.retrieve(
                record, resident=args.actor, run_id=self.run, role=role, full_text=full_text,
                policy_revision=args.wake_revision, rules_revision=args.rules_revision,
                manual_revision=args.manual_revision
            )

        key = self.raw(argv)
        with patch.object(mailbox, "parse", parse), patch.object(mailbox, "dispatch", dispatch):
            self.assertEqual(mailbox.service(self.record, self.private, self.run), 1)
        return json.loads((self.responses / (key + ".json")).read_text())

    def test_roles_deliver_full_letter_and_every_protected_limit(self):
        for role, duty in (("builder", "milestone"), ("reviewer", "independent"),
                           ("explorer", "house work only")):
            with self.subTest(role=role):
                answer = self.get_manual(role)["result"]
                self.assertEqual(answer["resident"], self.resident)
                self.assertEqual(answer["run"], self.run)
                manual = answer["manual"]
                self.assertEqual(manual["full_text"], FULL_TEXT)
                self.assertEqual(manual["protected_limits"], EXPECTED_LIMITS)
                self.assertEqual(manual["charter"], "Initial rules")
                self.assertIn(duty, manual["role_duties"])
                self.assertIn("assigned identity", manual["shared_duties"][0])
                self.assertIn("fresh token", manual["shared_duties"][1])
                self.assertIn("controller", manual["shared_duties"][2])
                self.assertLessEqual(len(canonical(answer)), trial.MAX_MANUAL_BYTES)

    def test_stale_revisions_and_changed_content_return_no_manual(self):
        cases = (
            ({"wake": "0" * 64}, "wake policy changed"),
            ({"rules": "0" * 64}, "active rules changed"),
            ({"full_text": "Changed", "expected_text": FULL_TEXT}, "manual revision changed"),
        )
        for overrides, reason in cases:
            with self.subTest(reason=reason):
                answer = self.get_manual("builder", **overrides)["result"]
                self.assertEqual(answer, {"status": "stale", "reason": reason})

    def test_foreign_actor_cannot_read_manual(self):
        answer = self.get_manual("reviewer", actor="bob")
        self.assertFalse(answer["ok"])
        self.assertIn("belongs to another resident", answer["error"])
        self.assertNotIn("result", answer)

    def test_current_claims_omit_foreign_claims_and_tokens(self):
        for task, actor in (("ours", self.resident), ("theirs", "bob")):
            self.record.append("task", actor, {"task": task, "title": task, "description": task})
            self.record.append("claim", actor, {"task": task, "expect": 0,
                                               "token": task + "-token", "seconds": 60})
        head = self.record.read()[2]
        answer = self.get_manual("builder")["result"]
        self.assertEqual([(c["task"], c["generation"]) for c in answer["claims"]], [("ours", 1)])
        self.assertNotIn("ours-token", json.dumps(answer))
        self.assertEqual(self.record.read()[2], head)

    def test_large_body_is_rejected_without_partial_manual(self):
        answer = self.get_manual("explorer", full_text="é" * trial.MAX_MANUAL_BYTES)["result"]
        self.assertEqual(answer["status"], "too_large")
        self.assertNotIn("manual", answer)

    def test_client_cannot_choose_a_role_or_supply_a_file(self):
        argv = trial.command_arguments(
            self.resident, self.policy["revision"], self.rules_revision, "0" * 64
        )
        for extra in (["--role", "reviewer"], ["--path", "file.md"]):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "invalid manual request"):
                trial.parse_command(argv + extra, self.resident)
