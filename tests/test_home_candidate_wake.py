"""Disposable journal tests for the controller's single candidate admission."""
import base64
import hashlib
import os
from types import SimpleNamespace
from unittest.mock import patch

from house import home, life, shelf, wake_policy
from house.maintenance import KEEP_MOVING_SCOPE
from house.record import Record
from house.wake_policy import active_policy as real_policy
from tests.support import HouseCase


class CandidateWakeTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record.append("arrive", life.CONTROLLER, {"name": "Watch keeper"})
        self.content = b"inert candidate fixture"
        self.digest = hashlib.sha256(self.content).hexdigest()
        self.artifact = {"sha256": self.digest, "base64": base64.b64encode(self.content).decode()}
        self.policy = {"revision": "fixture-policy", "envelope_sha256": "1" * 64}
        for target, value in [
            ("house.life.SLIM_DOOR_SHA256", self.digest),
            ("house.wake_policy.active_policy", lambda _: self.policy),
            ("house.home.active_policy", lambda _: self.policy),
        ]:
            mock = patch(target, value)
            mock.start()
            self.addCleanup(mock.stop)
        self.file_candidate("slim-door-measure-and-trial", "alice")
        self.queue_witness()

    def file_candidate(self, task, owner):
        self.record.append("task", owner, {"task": task, "title": "Candidate filing",
                                           "description": "Keep the candidate fixture"})
        self.record.append("claim", owner, {"task": task, "expect": 0, "token": "filing", "seconds": 300})
        self.record.append("finish", owner, {"task": task, "token": "filing", "result": "Filed",
            "artifacts": {life.SLIM_DOOR_PATCH: self.artifact}})

    def queue_witness(self):
        self.record.append("task", "bob", {"task": life.SLIM_DOOR_WITNESS, "title": "Witness",
            "description": "Witness the candidate wake", "ready": True})

    def coordinator(self):
        runtime = self.root / "runtime.pyz"
        runtime.touch()
        coordinator = home.Coordinator(self.record, runtime)
        self.addCleanup(coordinator.close)
        return coordinator

    def request(self, **changes):
        candidate = {"sha256": self.digest, "generation": 0, "policy_revision": self.policy["revision"]}
        return {"kind": "help", "request": "rehearse", "reason": "Witness the shorter welcome",
                "task": life.SLIM_DOOR_WITNESS, "candidate_wake": candidate | changes}

    def admission(self, request, run="candidate"):
        return {"kind": "run-start", "run": run, "agent": "codex", "model": "gpt-6.1-sol",
                "resident": "witness", "workspace": f"residents/{run}", "source_head": "a" * 40,
                "mode": "work", "policy_revision": self.policy["revision"],
                "help_request": request["request"], "candidate_wake": request["candidate_wake"]}

    def test_requires_independent_filing_and_rejects_untyped_overrides(self):
        self.rejected("life", "bob", self.request(), "matching immutable filing")
        self.file_candidate("slim-door-bind-protected-envelope", "bob")
        self.rejected("life", "bob", self.request(sha256="2" * 64), "unknown candidate")
        self.rejected("life", "bob", self.request(prompt="override"), "invalid life fields")
        self.rejected("life", "bob", self.request(generation=False), "task changed")
        self.rejected("life", "bob", self.request(policy_revision="old"), "policy changed")
        self.record.append("life", "bob", self.request())

    def test_same_author_cannot_supply_the_independent_filing(self):
        self.file_candidate("slim-door-bind-protected-envelope", "alice")
        self.rejected("life", "bob", self.request(), "independent review")

    def test_stale_generation_cannot_turn_into_an_ordinary_help_wake(self):
        self.file_candidate("slim-door-bind-protected-envelope", "bob")
        request = self.request()
        self.record.append("life", "bob", request)
        admission = self.admission(request)
        self.rejected("life", life.CONTROLLER, {key: value for key, value in admission.items()
                                                if key != "candidate_wake"}, "admission mismatch")
        self.record.append("claim", "bob", {"task": life.SLIM_DOOR_WITNESS, "expect": 0,
                                           "token": "other-claim", "seconds": 300})
        self.rejected("life", life.CONTROLLER, admission, "task changed")
        coordinator = self.coordinator()
        coordinator.resolve_completed_help()
        self.assertEqual("resolved", self.record.read_state()["life"]["requests"]["rehearse"]["status"])

    def test_admission_and_launch_observation_survive_a_fresh_reader(self):
        self.file_candidate("slim-door-bind-protected-envelope", "bob")
        request = self.request()
        self.record.append("life", "bob", request)
        self.record.append("life", life.CONTROLLER, self.admission(request))
        launch = {"kind": "run-launched", "run": "candidate", "pgid": 123}
        self.rejected("life", life.CONTROLLER, launch, "prompt missing")
        observation = {"kind": "candidate-wake-prompt", "run": "candidate", "prompt_sha256": "3" * 64,
                       "prompt_bytes": 5000, "envelope_sha256": self.policy["envelope_sha256"]}
        self.rejected("life", life.CONTROLLER, observation | {"envelope_sha256": "0" * 64}, "policy changed")
        self.record.append("life", life.CONTROLLER, observation)
        self.record.append("life", life.CONTROLLER, launch)
        self.record.append("arrive", "witness", {"name": "Witness"})
        self.record.append("claim", "witness", {"task": life.SLIM_DOOR_WITNESS, "expect": 0, "token": "trial",
                                               "seconds": 300})
        finish = self.record.append("finish", "witness", {"task": life.SLIM_DOOR_WITNESS, "token": "trial",
            "result": "Witnessed", "artifacts": {"witness.md": self.artifact}})
        self.record.append("life", life.CONTROLLER, {"kind": "run-finish", "run": "candidate",
            "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})
        run = Record(self.repo).read_state()["life"]["runs"]["candidate"]
        self.assertEqual("codex", run["agent"])
        self.assertEqual("3" * 64, run["candidate_prompt"]["prompt_sha256"])
        self.assertEqual(finish["sequence"], run["candidate_assignment"]["finished_at"])
        self.rejected("life", life.CONTROLLER, self.admission(request, "again") | {"resident": "another"},
                      "already consumed")

    def test_stale_assignment_between_render_and_launch_stays_gated(self):
        self.file_candidate("slim-door-bind-protected-envelope", "bob")
        request = self.request()
        self.record.append("life", "bob", request)
        self.record.append("life", life.CONTROLLER, self.admission(request))
        self.record.append("life", life.CONTROLLER, {"kind": "candidate-wake-prompt", "run": "candidate",
            "prompt_sha256": "3" * 64, "prompt_bytes": 5000, "envelope_sha256": self.policy["envelope_sha256"]})
        self.record.append("claim", "bob", {"task": life.SLIM_DOOR_WITNESS, "expect": 0,
                                           "token": "other-claim", "seconds": 300})
        self.rejected("life", life.CONTROLLER, {"kind": "run-launched", "run": "candidate", "pgid": 123},
                      "task changed")

    def test_interrupted_admission_still_consumes_the_rehearsal(self):
        self.file_candidate("slim-door-bind-protected-envelope", "bob")
        request = self.request()
        self.record.append("life", "bob", request)
        self.record.append("life", life.CONTROLLER, self.admission(request))
        self.record = Record(self.repo)
        self.record.append("life", life.CONTROLLER, {"kind": "run-finish", "run": "candidate",
            "outcome": "interrupted", "exit_code": None, "usage": {}, "elapsed_seconds": 0})
        self.rejected("life", "bob", request | {"request": "another"}, "already consumed")

    def test_controller_records_exact_provider_input_including_opencode_suffix(self):
        self.file_candidate("slim-door-bind-protected-envelope", "bob")
        request = self.request()
        self.record.append("life", "bob", request)
        coordinator = self.coordinator()
        provider_input = []
        read_gate = []

        def launch_stub(*args, stdin, pass_fds, **kwargs):
            read_gate.append(os.dup(pass_fds[0]))
            self.addCleanup(os.close, read_gate[-1])
            provider_input.append(stdin.read())
            return SimpleNamespace(pid=123456)

        real_popen = home.subprocess.Popen

        def only_native(*args, **kwargs):
            if "_exec" in args[0]:
                return launch_stub(*args, **kwargs)
            return real_popen(*args, **kwargs)

        with (patch.object(coordinator, "refresh_runtime"),
              patch("house.home.source_head", return_value="a" * 40),
              patch("house.home.home_work.room", return_value=self.repo),
              patch("house.home.home_work.client", return_value=self.repo / ".house-client"),
              patch("house.home.active_prompt", return_value="Pinned envelope\n"),
              patch("house.home.providers.command", return_value=(["inert-fixture"], {})) as provider,
              patch("house.home.subprocess.Popen", side_effect=only_native)):
            run_id = coordinator.start("opencode", request["request"])
        coordinator.running.clear()
        self.assertEqual(b"go", os.read(read_gate[0], 2))
        provider.assert_called_once()
        self.assertEqual("opencode", provider.call_args.args[0])
        self.assertEqual(coordinator.runtime, provider.call_args.kwargs["runtime"])
        self.assertTrue(provider_input[0].endswith(
            b"Pinned envelope\n\nUse house_journal({argv: [...]}) for the fixed resident commands; "
            b"shell execution is unavailable.\n"))
        run = self.record.read_state()["life"]["runs"][run_id]
        self.assertEqual(hashlib.sha256(provider_input[0]).hexdigest(), run["candidate_prompt"]["prompt_sha256"])
        self.assertEqual(len(provider_input[0]), run["candidate_prompt"]["prompt_bytes"])
        self.assertIn(b"Suggested task: slim-door-independent-candidate-witness; generation 0;", provider_input[0])

    def test_rendered_candidate_trims_prose_and_keeps_the_assignment_and_envelope(self):
        coordinator = self.coordinator()
        state, events, head = self.record.read()
        state["maintenance"] = {"migrations": {scope: {"at": state["at"]} for scope in (
            shelf.WHO_ASKED, shelf.HIGHER, shelf.WORTH_BUILDING, shelf.DEEP_RUNS, shelf.LONE,
            shelf.OPEN_RESEARCH, KEEP_MOVING_SCOPE)}}
        state["wake_policy"] = {"authorized_sequence": 1, "source_sha256": wake_policy.APPROVED_SOURCE_SHA256,
                                "envelope_sha256": wake_policy.ENVELOPE_SHA256}
        state["council"] = {"rules": {}}
        request = self.request()
        assigned = self.admission(request) | {"task": life.SLIM_DOOR_WITNESS, "task_generation": 0}
        state["life"] = life.empty()
        state["life"]["runs"]["candidate"] = assigned
        args = state, "candidate", "witness", self.repo, self.repo / ".house-client", request
        with (patch.object(self.record, "read", return_value=(state, events, head)),
              patch.object(wake_policy, "active_policy", real_policy),
              patch("house.course.enabled", return_value=True)):
            envelope = wake_policy.active_prompt(state)
            short = coordinator.prompt(*args)
            assigned.pop("candidate_wake")
            baseline = coordinator.prompt(*args)
        self.assertLessEqual(3 * len(short.encode()), 2 * len(baseline.encode()))
        self.assertTrue(short.endswith(envelope))
        self.assertTrue(baseline.endswith(envelope))
        for expected in ("Suggested task: slim-door-independent-candidate-witness; generation 0;",
                         "Full task: Witness the candidate wake", "Shared request: Witness the shorter welcome",
                         str(self.repo / ".house-client")):
            self.assertIn(expected, short)
            self.assertIn(expected, baseline)
