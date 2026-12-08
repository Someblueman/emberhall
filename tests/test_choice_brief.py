import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "choice_brief.py"
sys.path.insert(0, str(ROOT / "scripts"))
import choice_brief  # noqa: E402

CHOICE = {
    "event": {
        "sequence": 7,
        "data": {
            "kind": "choice-open",
            "choice": "house-choice-demo",
            "slot": "house",
            "milestones": {
                "alpha": {"milestone": "Ship the alpha outcome."},
                "beta": {"milestone": "Ship the beta outcome."},
            },
        },
    }
}


def idea_doc(idea_id, title, plain, benefit, first_version, asked, revision, checks):
    return {
        "idea_id": idea_id,
        "brief_revision": revision,
        "idea": {
            "title": title,
            "plain": plain,
            "brief": {
                "benefit": benefit,
                "first_version": first_version,
                "asked": asked,
            },
            "seconds": checks,
        },
    }


ALPHA = idea_doc(
    "alpha",
    "Alpha Thing",
    "A plain alpha promise.",
    "Saves alpha time " + "x " * 200,
    "Alpha first usable version.",
    [{"who": "Steward", "where": "docs/STEWARD_ORDERS.md", "said": "alpha evidence"}],
    42,
    [{"sequence": 10, "author": "resident-aaaaaaaa00000000", "kind": "muse", "brief": 42, "finding": "ok"},
     {"sequence": 9, "author": "resident-bbbbbbbb11111111", "kind": "codex", "brief": 41, "finding": "old"}],
)
BETA = idea_doc(
    "beta",
    "Beta Thing",
    "A plain beta promise.",
    "Saves beta time.",
    "Beta first usable version.",
    [{"who": "House", "where": "docs/SHELF.md", "said": "beta evidence"}],
    7,
    [{"sequence": 11, "author": "resident-cccccccc22222222", "kind": "agy", "brief": 7, "finding": "ok"}],
)

class ChoiceBriefTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.choice_path = root / "choice.json"
        self.alpha_path = root / "idea-alpha.json"
        self.beta_path = root / "idea-beta.json"
        self.choice_path.write_text(json.dumps(CHOICE))
        self.alpha_path.write_text(json.dumps(ALPHA))
        self.beta_path.write_text(json.dumps(BETA))

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args],
                              capture_output=True, text=True)

    def test_roster_promises_evidence_and_line_bound(self):
        out = choice_brief.comparison(CHOICE, str(self.choice_path),
                                      [(ALPHA, str(self.alpha_path)), (BETA, str(self.beta_path))])
        self.assertLess(len(out.splitlines()), choice_brief.MAX_LINES)
        for key, title, milestone in (
                ("alpha", "Alpha Thing", "Ship the alpha outcome."),
                ("beta", "Beta Thing", "Ship the beta outcome.")):
            self.assertIn(key, out)
            self.assertIn(title, out)
            self.assertIn(milestone, out)
        self.assertIn("plain:", out)
        self.assertIn("benefit:", out)
        self.assertIn("first_version:", out)
        self.assertIn("docs/STEWARD_ORDERS.md", out)
        self.assertIn("docs/SHELF.md", out)

    def test_check_state_and_recover_markers(self):
        out = choice_brief.comparison(CHOICE, str(self.choice_path),
                                      [(ALPHA, str(self.alpha_path)), (BETA, str(self.beta_path))])
        self.assertIn("checks: 1 on current brief 42 (2 total)", out)
        self.assertIn("checks: 1 on current brief 7 (1 total)", out)
        self.assertIn("recover:", out)
        self.assertIn("--full benefit", out)

    def test_replay_label_and_single_candidate(self):
        single = {"event": {"sequence": 3, "data": {
            "kind": "choice-open", "choice": "solo", "slot": "house",
            "milestones": {"alpha": {"milestone": "Only alpha."}}}}}
        out = choice_brief.comparison(single, "c.json", [(ALPHA, str(self.alpha_path))], replay=True)
        self.assertIn("solo | 1 candidate(s) | replay", out)
        self.assertIn("[1/1] alpha", out)

    def test_missing_duplicate_extra_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing reply for beta"):
            choice_brief.comparison(CHOICE, str(self.choice_path), [(ALPHA, str(self.alpha_path))])
        with self.assertRaisesRegex(ValueError, "duplicate reply for"):
            choice_brief.comparison(CHOICE, str(self.choice_path),
                                    [(ALPHA, "a.json"), (ALPHA, "b.json"), (BETA, str(self.beta_path))])
        extra = idea_doc("gamma", "Gamma", "p", "b", "f", [], 1, [])
        with self.assertRaisesRegex(ValueError, "extra reply for gamma"):
            choice_brief.comparison(CHOICE, str(self.choice_path),
                                    [(ALPHA, str(self.alpha_path)), (BETA, str(self.beta_path)),
                                     (extra, "g.json")])

    def test_cli_expansion_commands_are_working(self):
        choice_path = self.choice_path.with_name("choice $ballot's long name.json")
        alpha_path = self.alpha_path.with_name("idea $alpha's saved brief.json")
        choice = json.loads(self.choice_path.read_text())
        milestone = "Make the alpha outcome usable. " + "One more detail. " * 24 + "Final detail."
        choice["event"]["data"]["milestones"]["alpha"]["milestone"] = milestone
        choice_path.write_text(json.dumps(choice))
        alpha_path.write_text(self.alpha_path.read_text())

        run = self.run_cli(str(choice_path), str(alpha_path), str(self.beta_path), "--replay")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("replay", run.stdout)

        prefixes = ("recover: ", "expand: ", "full benefit: ")
        commands = []
        for line in run.stdout.splitlines():
            for prefix in prefixes:
                if prefix in line:
                    commands.append(line.split(prefix, 1)[1])
                    break
        self.assertEqual(len(commands), 6)
        outputs = []
        for command in commands:
            expand = subprocess.run(["sh", "-c", command], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(expand.returncode, 0, expand.stderr)
            outputs.append(expand.stdout.rstrip())
        self.assertIn(milestone, outputs)
        self.assertIn(ALPHA["idea"]["brief"]["benefit"].rstrip(), outputs)
        self.assertIn(BETA["idea"]["brief"]["benefit"], outputs)

    def test_full_house_ballot_keeps_every_candidate_and_evidence_source(self):
        choice = json.loads(self.choice_path.read_text())
        plans = choice["event"]["data"]["milestones"]
        plans.clear()
        briefs = {}
        for number in range(1, 7):
            key = f"candidate-{number}"
            milestone = f"Publish result {number} with a repeatable example. " + "Verify the output. " * 30
            plans[key] = {"milestone": milestone.strip()}
            evidence = [
                {"who": "Resident", "where": f"docs/SHELF.md#{key}-note-{source}",
                 "said": "This note records what the house tried and why the present workflow fell short. " * 3}
                for source in range(1, 9)
            ]
            brief = idea_doc(
                key, f"Proposal {number}", "A result the house can use and verify. " * 5,
                "Keep the change close to the people using it. " * 9,
                "Run the example and compare the outputs. " * 9, evidence, 42, [],
            )
            path = self.choice_path.with_name(f"{key}'s $saved brief.json")
            path.write_text(json.dumps(brief))
            briefs[key] = path
        self.choice_path.write_text(json.dumps(choice))

        run = self.run_cli(str(self.choice_path), *map(str, reversed(briefs.values())))
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertLessEqual(len(run.stdout.splitlines()), choice_brief.MAX_LINES)
        rows = run.stdout.split("\n[")[1:]
        self.assertEqual(len(rows), len(briefs))
        for number, (key, row) in enumerate(zip(briefs, rows), 1):
            with self.subTest(candidate=key):
                self.assertTrue(row.startswith(f"{number}/6] {key} | Proposal {number}"))
                self.assertIn(f"milestone: Publish result {number}", row)
                for source in range(1, 9):
                    self.assertIn(f"[docs/SHELF.md#{key}-note-{source}] This note records", row)
                expand = next(line.split("expand: ", 1)[1] for line in row.splitlines() if "expand: " in line)
                recovered = subprocess.run(["sh", "-c", expand], cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(recovered.returncode, 0, recovered.stderr)
                self.assertIn(f"Proposal {number}", recovered.stdout)
                recover = next(line.split("recover: ", 1)[1] for line in row.splitlines() if "recover: " in line)
                full_milestone = subprocess.run(["sh", "-c", recover], cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(full_milestone.returncode, 0, full_milestone.stderr)
                self.assertEqual(full_milestone.stdout.strip(), plans[key]["milestone"])

    def test_cli_bad_shapes_fail_clearly(self):
        bad = self.run_cli(str(self.choice_path), str(self.alpha_path))
        self.assertEqual(bad.returncode, 2)
        self.assertIn("missing reply", bad.stderr)
        missing = self.run_cli(str(self.choice_path), "--help")
        self.assertIn("--replay", missing.stdout)


if __name__ == "__main__":
    unittest.main()
