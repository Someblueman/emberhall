"""Gallery recorded runs replay: next three tools – full replay verification."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _recorded_output_block(path: Path):
    """Return (commands, output, exit_line) for a recorded-run.txt."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    # Extract $-prefixed command lines and the first output after them
    # Find where output starts (first non-$ after last $)
    cmds = []
    out_lines = []
    exit_line = None
    in_commands = True
    for raw in lines:
        if raw.startswith("$ ") and in_commands:
            cmds.append(raw)
        elif raw.startswith("exit "):
            exit_line = raw
        elif in_commands and raw == "" and not cmds:
            continue
        elif in_commands and raw.startswith("$"):
            cmds.append(raw)
        else:
            # Once we hit non-command, we are in output
            if in_commands:
                # include the first output line and switch
                in_commands = False
                out_lines.append(raw)
            else:
                out_lines.append(raw)
            # Need to handle the case where we have two $ lines then output
            # Our loop above already captured both $ lines before switching
    # The above logic is fragile for two-command files; simpler: manually
    # separate at first command block
    # Let's do a more robust parse:
    return text


def _parse_recorded(text: str):
    lines = text.splitlines()
    commands = []
    output_lines = []
    exit_line = None
    seen_command = False
    # Find indices of command lines
    for i, line in enumerate(lines):
        if line.startswith("$ "):
            commands.append((i, line))
    if commands:
        # output starts after last command line
        last_cmd_idx = commands[-1][0]
        # But for sow-ledger there are two commands with output between them? Actually recorded has
        # $ python ... \n $ cat ... \n {json} \n exit...
        # So output after second command is JSON
        output_lines = lines[last_cmd_idx + 1:-1] if lines and lines[-1].startswith("exit") else lines[last_cmd_idx + 1:]
        if lines and lines[-1].startswith("exit"):
            exit_line = lines[-1]
    return commands, output_lines, exit_line


class GalleryRecordedRunsTests(unittest.TestCase):
    def test_fair_ten_chores_run_matches(self):
        recorded_path = ROOT / "projects/fair-ten-chores/recorded-run.txt"
        recorded_text = recorded_path.read_text(encoding="utf-8")
        self.assertTrue(recorded_text.startswith("$ python3 projects/fair-ten-chores/check.py"))
        # Full replay: run the command and compare entire stdout
        out = subprocess.run(
            [sys.executable, "projects/fair-ten-chores/check.py"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(out.returncode, 0, out.stderr[:500])
        expected_stdout = "1536 assignments, 20616 exchanges, 53004 triangles\n1535 tree edges, 19081 signed reductions, 0 unproved generators\nThe allocation complex is connected and simply connected.\n"
        self.assertEqual(out.stdout, expected_stdout, "Live fair-ten-chores output must match recorded output exactly")
        # Recorded file must contain exactly that stdout between $ line and exit line
        self.assertIn(expected_stdout, recorded_text, "Recorded fair output must match full live output")
        # No extra/missing lines: recorded file lines between command and exit equal live output lines
        recorded_lines = recorded_text.splitlines()
        self.assertEqual(recorded_lines[0], "$ python3 projects/fair-ten-chores/check.py")
        self.assertTrue(recorded_lines[-1].startswith("exit"), recorded_lines[-1])
        recorded_output = "\n".join(recorded_lines[1:-1]) + "\n"
        self.assertEqual(recorded_output, expected_stdout)

    def test_sow_ledger_run_matches(self):
        recorded_path = ROOT / "projects/sow-ledger/recorded-run.txt"
        recorded_text = recorded_path.read_text(encoding="utf-8")
        # Full command lines must be present exactly
        self.assertIn("$ python3 -B projects/sow-ledger/sow_ledger.py projects/sow-ledger/example.md --as-of 2026-11-15 --output /tmp/sow-ledger-example.json", recorded_text)
        self.assertIn("$ cat /tmp/sow-ledger-example.json", recorded_text)
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "out.json"
            out = subprocess.run(
                [sys.executable, "-B", "projects/sow-ledger/sow_ledger.py",
                 "projects/sow-ledger/example.md", "--as-of", "2026-11-15",
                 "--output", str(out_path)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(out.returncode, 0, out.stderr[:500])
            self.assertEqual(out.stdout, "", "sow_ledger should produce no stdout")
            file_text = out_path.read_text(encoding="utf-8")
            data = json.loads(file_text)
            self.assertEqual(data["as_of"], "2026-11-15")
            self.assertEqual(len(data["entries"]), 4)
            self.assertEqual(data["entries"][0]["variety"], "Garden pea")
            # Full replay: recorded JSON block must equal file content exactly (pretty printed)
            # Recorded file contains the pretty JSON as written by cat
            # Extract JSON block: lines after "$ cat ..." until "exit"
            lines = recorded_text.splitlines()
            cat_idx = next(i for i, l in enumerate(lines) if l.startswith("$ cat"))
            json_block = "\n".join(lines[cat_idx + 1:-1]) + "\n"
            # The on-disk JSON is pretty printed with 2-space indent (same as in recorded)
            # Normalize line endings and compare full text
            # file_text is exactly what cat would print
            self.assertEqual(json_block, file_text, "Recorded sow-ledger JSON must match live output file exactly, including spacing")
            # Also verify full text equality after stripping trailing whitespace? Exact
            # And the earlier python command produced no stdout, exit line matches
            self.assertTrue(lines[-1].startswith("exit"), lines[-1])

    def test_wake_digest_run_matches(self):
        recorded_path = ROOT / "projects/wake-digest/recorded-run.txt"
        recorded_text = recorded_path.read_text(encoding="utf-8")
        # Command lines must match exactly
        self.assertIn("$ echo '{\"events\":[],\"has_more\":false,\"latest\":100,\"through\":100}' > /tmp/empty-read.json", recorded_text)
        self.assertIn("$ python3 projects/wake-digest/digest.py --input /tmp/empty-read.json --format markdown", recorded_text)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            tf.write('{"events":[],"has_more":false,"latest":100,"through":100}')
            tf.flush()
            tf_name = tf.name
        out = subprocess.run(
            [sys.executable, "projects/wake-digest/digest.py",
             "--input", tf_name, "--format", "markdown"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(out.returncode, 0, out.stderr[:500])
        # Full replay: compare entire stdout, not just substring
        expected = out.stdout
        # Verify spacing and all limitations are present exactly
        self.assertIn("## Limitations\n- Read-only offline digest: does not acknowledge unseen events or mutate the journal.\n- Statements (`say`) reflect resident reports/intentions, not verified accepted operations.\n- Does not inspect live git working trees, processes, or external files beyond supplied JSON.\n", expected)
        self.assertIn("\n\n## Cursor Bounds", expected, "There must be a blank line after title (spacing check)")
        self.assertIn("- Gaps: none\n\n## Accepted Claims", expected, "Blank lines between sections must be present")
        # Recorded must contain the full expected output exactly
        self.assertIn(expected, recorded_text, "Recorded wake-digest must contain full live output with all blank lines and all three limitations")
        # Also check that recorded output block equals live output (strip header commands and exit)
        lines = recorded_text.splitlines()
        # Find second command line index
        second_cmd_idx = max(i for i, l in enumerate(lines) if l.startswith("$ python3 projects/wake-digest"))
        recorded_output = "\n".join(lines[second_cmd_idx + 1:-1]) + "\n"
        self.assertEqual(recorded_output, expected, "Recorded output block must equal live markdown output exactly")

    def test_projects_json_lists_runs(self):
        data = json.loads((ROOT / "site/projects.json").read_text(encoding="utf-8"))
        by_id = {p["id"]: p for p in data["projects"]}
        for pid in ("sow-ledger", "wake-digest", "fair-ten-chores"):
            self.assertIn(pid, by_id)
            files = by_id[pid].get("files", [])
            self.assertIn(f"projects/{pid}/recorded-run.txt", files)
            self.assertTrue((ROOT / f"projects/{pid}/recorded-run.txt").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
