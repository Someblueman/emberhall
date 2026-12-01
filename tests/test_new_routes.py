"""The Steward's routes of 30 November: Sol 6.2, cheap OpenCode models, Gemini 4 Neon."""
import unittest

from house import course, providers
from house.life import RETIRED, lived, model_available, open_models, requested, targeted_pending_eligible


def state(*scopes, runs=None, budgets=None) -> dict:
    return {"at": 1000.0, "sequence": 10, "residents": {}, "tasks": {},
            "maintenance": {"migrations": {scope: {"sequence": 1} for scope in scopes}},
            "life": {"runs": runs or {}, "model_budgets": budgets or {}}}


BEFORE = state(RETIRED)
AFTER = state(RETIRED, providers.ROUTES)


class NewRoutesTests(unittest.TestCase):
    def test_nothing_changes_before_the_migration(self):
        for kind in providers.ROTATION:
            self.assertEqual(providers.ROTATION[kind], providers.rotation(BEFORE, kind))
            self.assertEqual(providers.STRONG[kind], providers.strong(BEFORE, kind))
            self.assertEqual(providers.DEFAULTS[kind], providers.default(BEFORE, kind))
            self.assertEqual([model for model in providers.ROTATION[kind] if model != "gpt-6.2-astra"],
                             open_models(BEFORE, kind, 1000.0), "only Astra 6.2 was retired before")
        self.assertEqual("gpt-6.1-sol", lived(BEFORE, "codex", "gpt-6.1-sol"))
        self.assertEqual("gpt-6.1-sol", lived(BEFORE, "codex", "gpt-6.2-astra"))
        self.assertEqual("opencode-go/kimi-k3.1-pro", lived(BEFORE, "opencode", "opencode-go/kimi-k3.1-pro"))
        self.assertTrue(model_available(BEFORE, "agy", "gemini-4-argon-high", 1000.0))

    def test_the_routes_the_steward_chose(self):
        self.assertEqual(("gpt-6.2-sol",), providers.rotation(AFTER, "codex"))
        self.assertEqual(("opencode-go/deepseek-v4.1-flash", "opencode-go/mimo-v2.6-flash",
                          "opencode-go/minimax-m3.1-flash"), providers.rotation(AFTER, "opencode"))
        self.assertEqual(("gemini-4-neon-high",), providers.rotation(AFTER, "agy"))
        self.assertEqual(("muse-ember-1.0-xhigh",), providers.rotation(AFTER, "muse"))
        self.assertEqual("muse-ember-1.0-xhigh", providers.strong(AFTER, "muse"))
        self.assertEqual("gpt-6.2-sol", providers.strong(AFTER, "codex"))
        self.assertEqual("opencode-go/deepseek-v4.1-flash", providers.strong(AFTER, "opencode"))
        self.assertEqual("gemini-4-neon-high", providers.strong(AFTER, "agy"))
        for kind in providers.ROTATION:
            providers.validate_model(kind, providers.default(AFTER, kind))
            providers.validate_model(kind, providers.strong(AFTER, kind))
            for model in providers.rotation(AFTER, kind):
                providers.validate_model(kind, model)
                self.assertEqual(model, lived(AFTER, kind, model), "a current route is never retired")

    def test_old_models_stay_valid_so_the_journal_replays(self):
        for kind, models in {"codex": ("gpt-6.1-sol", "gpt-6.2-astra"),
                             "opencode": ("opencode-go/kimi-k3.1-pro",),
                             "agy": ("gemini-4-hydrogen-high", "gemini-4-argon-max")}.items():
            for model in models:
                providers.validate_model(kind, model)

    def test_residents_of_retired_routes_return_on_their_successor(self):
        self.assertEqual("gpt-6.2-sol", lived(AFTER, "codex", "gpt-6.1-sol"))
        self.assertEqual("gpt-6.2-sol", lived(AFTER, "codex", "gpt-6.2-astra"), "Astra 6.2 to Sol 6.1 to Sol 6.2")
        self.assertEqual("opencode-go/deepseek-v4.1-flash", lived(AFTER, "opencode", "opencode-go/kimi-k3.1-pro"))
        self.assertEqual("opencode-go/minimax-m3.1-flash", lived(AFTER, "opencode", "opencode-go/minimax-m3.1-flash"))
        for model in providers.MODELS["agy"]:
            self.assertEqual("gemini-4-neon-high", lived(AFTER, "agy", model))
        self.assertEqual("muse-ember-1.0-xhigh", lived(AFTER, "muse", "muse-ember-1.0"))
        self.assertEqual("muse-ember-1.0-xhigh", lived(AFTER, "muse", "muse-wonder-full-1.0"))
        self.assertEqual("gpt-6-luna", lived(AFTER, "codex", "gpt-6-luna"), "helper routes are untouched")
        # Without the Astra migration the new retirements still apply.
        self.assertEqual("gpt-6.2-sol", lived(state(providers.ROUTES), "codex", "gpt-6.1-sol"))

    def test_nothing_starts_on_a_retired_route(self):
        for kind, model in (("codex", "gpt-6.1-sol"), ("opencode", "opencode-go/kimi-k3.1-pro"),
                            ("agy", "gemini-4-hydrogen-high"), ("agy", "gemini-4-argon-high")):
            self.assertFalse(model_available(AFTER, kind, model, 1000.0))
        for kind in providers.ROTATION:
            self.assertEqual(list(providers.rotation(AFTER, kind)), open_models(AFTER, kind, 1000.0))

    def test_the_route_chooser_uses_only_the_new_routes(self):
        runs = {f"r{i}": {"agent": "opencode", "model": model, "resident": f"p{i}", "started_sequence": i,
                          "status": "completed"}
                for i, model in enumerate(["opencode-go/kimi-k3.1-pro"] * 5 + ["opencode-go/deepseek-v4.1-flash"])}
        current = state(RETIRED, providers.ROUTES, runs=runs)
        chosen = {course.route(current, kind, at=1000.0) for kind in ("codex", "agy", "muse")}
        self.assertEqual({"gpt-6.2-sol", "gemini-4-neon-high", "muse-ember-1.0-xhigh"}, chosen)
        self.assertEqual("opencode-go/mimo-v2.6-flash", course.route(current, "opencode", at=1000.0))
        self.assertEqual("opencode-go/deepseek-v4.1-flash", course.route(current, "opencode", at=1000.0, strong=True))
        self.assertEqual("gpt-6.2-sol", course.route(current, "codex", at=1000.0, strong=True))

    def test_a_resting_strong_route_falls_back_to_the_ordinary_ones(self):
        budgets = {"opencode": {"opencode-go/deepseek-v4.1-flash": {"until": 2000.0}}}
        current = state(RETIRED, providers.ROUTES, budgets=budgets)
        self.assertIn(course.route(current, "opencode", at=1000.0, strong=True),
                      {"opencode-go/mimo-v2.6-flash", "opencode-go/minimax-m3.1-flash"})

    def test_added_routes_start_nothing_before_the_migration(self):
        for kind, model in (("codex", "gpt-6.2-sol"), ("opencode", "opencode-go/mimo-v2.6-flash"),
                            ("agy", "gemini-4-neon-high"), ("muse", "muse-ember-1.0-xhigh")):
            self.assertFalse(model_available(BEFORE, kind, model, 1000.0))
            self.assertTrue(model_available(AFTER, kind, model, 1000.0))

    def test_a_request_naming_a_retired_route_asks_for_its_successor(self):
        self.assertEqual("opencode-go/kimi-k3.1-pro", requested(BEFORE, "opencode", "opencode-go/kimi-k3.1-pro"))
        self.assertEqual("opencode-go/deepseek-v4.1-flash", requested(AFTER, "opencode", "opencode-go/kimi-k3.1-pro"))
        self.assertEqual("gpt-6.2-sol", requested(AFTER, "codex", "gpt-6.2-astra"))
        self.assertIsNone(requested(AFTER, "codex", None))

    def test_targeted_help_for_a_resident_of_a_retired_route_is_still_served(self):
        def house(*scopes):
            current = state(*scopes, runs={"r1": {"agent": "opencode", "model": "opencode-go/kimi-k3.1-pro",
                                                  "resident": "kim", "started_sequence": 1, "ended_sequence": 2,
                                                  "status": "completed"}})
            current["residents"]["kim"] = {"awake": False, "agent": "opencode", "model": "opencode-go/kimi-k3.1-pro"}
            current["maintenance"]["resident_returns"] = True
            return current
        request = {"status": "pending", "target_resident": "kim", "agent": "opencode",
                   "model": "opencode-go/kimi-k3.1-pro", "task": "t1"}
        self.assertTrue(targeted_pending_eligible(house(RETIRED), request, 1000.0))
        self.assertTrue(targeted_pending_eligible(house(RETIRED, providers.ROUTES), request, 1000.0))

    def test_the_muse_route_runs_ember_at_xhigh(self):
        import shutil, tempfile
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as room, patch.object(shutil, "which", return_value="/bin/muse"):
            private = Path(room)
            (private / "prompt.txt").write_text("hello")
            argv, _ = providers.command("muse", "muse-ember-1.0-xhigh", private, private, private)
            self.assertEqual(["--model", "muse-ember-1.0", "--reasoning-effort", "xhigh"],
                             argv[argv.index("--model"):argv.index("--model") + 4])
            argv, _ = providers.command("muse", "muse-ember-1.0", private, private, private)
            self.assertNotIn("--reasoning-effort", argv)
            self.assertEqual("muse-ember-1.0", argv[argv.index("--model") + 1])


if __name__ == "__main__":
    unittest.main()
