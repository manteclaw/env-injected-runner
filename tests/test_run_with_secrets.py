#!/usr/bin/env python3
"""Tests for run-with-secrets.py.

The headline property: a secret VALUE never appears in the runner's
own stdout or stderr, in either --check or run mode. The child process
receives the value through its environment only.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNNER = HERE.parent / "run-with-secrets.py"

SECRET_A = "TEST-SECRET-VALUE-aaa-12345"
SECRET_B = "TEST-SECRET-VALUE-bbb-67890"


def source_cmd(payload):
    """A stand-in secret source: a command printing `payload` as JSON."""
    return [sys.executable, "-c",
            "import json,sys; sys.stdout.write(json.dumps(%r))"
            % (payload,)]


def write_config(d, payload, mapping):
    cfg = {"source_command": source_cmd(payload), "secrets": mapping}
    path = Path(d) / "config.json"
    path.write_text(json.dumps(cfg))
    return str(path)


def run_runner(*argv):
    return subprocess.run([sys.executable, str(RUNNER), *argv],
                          capture_output=True, text=True)


class CheckModeTests(unittest.TestCase):
    def test_check_reports_presence_only_flat(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = write_config(d, {"KEY_ONE": SECRET_A},
                               {"KEY_ONE": "CHILD_KEY_ONE"})
            proc = run_runner("--config", cfg, "--check")
            self.assertEqual(proc.returncode, 0)
            self.assertIn("CHILD_KEY_ONE present: true", proc.stdout)
            self.assertNotIn(SECRET_A, proc.stdout)
            self.assertNotIn(SECRET_A, proc.stderr)

    def test_check_nested_shapes(self):
        payload = {"K1": {"computed": SECRET_A}, "K2": {"raw": SECRET_B}}
        with tempfile.TemporaryDirectory() as d:
            cfg = write_config(d, payload, {"K1": "E1", "K2": "E2"})
            proc = run_runner("--config", cfg, "--check")
            self.assertEqual(proc.returncode, 0)
            self.assertIn("E1 present: true", proc.stdout)
            self.assertIn("E2 present: true", proc.stdout)
            self.assertNotIn(SECRET_A, proc.stdout + proc.stderr)
            self.assertNotIn(SECRET_B, proc.stdout + proc.stderr)

    def test_check_missing_secret_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = write_config(d, {"OTHER": SECRET_A},
                               {"WANTED": "CHILD_WANTED"})
            proc = run_runner("--config", cfg, "--check")
            self.assertEqual(proc.returncode, 2)
            self.assertIn("CHILD_WANTED present: false", proc.stdout)
            self.assertNotIn(SECRET_A, proc.stdout + proc.stderr)


class RunModeTests(unittest.TestCase):
    def test_child_receives_secret_via_env(self):
        with tempfile.TemporaryDirectory() as d:
            out_file = Path(d) / "child-saw.txt"
            cfg = write_config(d, {"KEY_ONE": SECRET_A},
                               {"KEY_ONE": "CHILD_KEY_ONE"})
            child = [sys.executable, "-c",
                     "import os,sys; open(sys.argv[1],'w').write("
                     "os.environ.get('CHILD_KEY_ONE',''))", str(out_file)]
            proc = run_runner("--config", cfg, "--", *child)
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(out_file.read_text(), SECRET_A)
            # The runner itself printed nothing containing the value.
            self.assertNotIn(SECRET_A, proc.stdout)
            self.assertNotIn(SECRET_A, proc.stderr)

    def test_child_exit_code_propagates(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = write_config(d, {"K": SECRET_A}, {"K": "E"})
            child = [sys.executable, "-c", "import sys; sys.exit(7)"]
            proc = run_runner("--config", cfg, "--", *child)
            self.assertEqual(proc.returncode, 7)

    def test_missing_secret_blocks_run(self):
        with tempfile.TemporaryDirectory() as d:
            marker = Path(d) / "child-ran.txt"
            cfg = write_config(d, {}, {"WANTED": "CHILD_WANTED"})
            child = [sys.executable, "-c",
                     "import sys; open(sys.argv[1],'w').write('ran')",
                     str(marker)]
            proc = run_runner("--config", cfg, "--", *child)
            self.assertEqual(proc.returncode, 2)
            self.assertFalse(marker.exists())
            self.assertIn("CHILD_WANTED", proc.stderr)

    def test_failing_source_is_a_clean_error(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "config.json"
            cfg.write_text(json.dumps({
                "source_command": [sys.executable, "-c",
                                   "import sys; sys.exit(3)"],
                "secrets": {"K": "E"}}))
            proc = run_runner("--config", str(cfg), "--check")
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn(SECRET_A, proc.stdout + proc.stderr)


class SourceHygieneTests(unittest.TestCase):
    def test_no_hardcoded_manager_specifics(self):
        src = RUNNER.read_text()
        for banned in ("doppler", "Doppler", "FILONE", "manteclaw",
                       "filecoin", "custom-connectors"):
            self.assertNotIn(banned, src)


if __name__ == "__main__":
    unittest.main()
