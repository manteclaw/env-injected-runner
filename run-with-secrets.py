#!/usr/bin/env python3
"""run-with-secrets.py — run a command with secrets injected into its
environment at runtime, fetched from a secret source, never written to
disk and never printed.

The secret source is ANY command that prints a JSON object on stdout.
Two value shapes are accepted, per secret name:

  flat:   {"MY_API_KEY": "the-value"}
  nested: {"MY_API_KEY": {"computed": "the-value"}}
          {"MY_API_KEY": {"raw": "the-value"}}

A JSON config file maps source names to the environment variable names
the child process should see:

  {
    "source_command": ["my-secret-tool", "export", "--format", "json"],
    "secrets": {
      "SOURCE_NAME_ONE": "CHILD_ENV_ONE",
      "SOURCE_NAME_TWO": "CHILD_ENV_TWO"
    }
  }

Usage:
  run-with-secrets.py --config secrets.json --check
  run-with-secrets.py --config secrets.json -- <command> [args...]

--check prints one line per secret: "<ENV_NAME> present: true/false".
It never prints a value. Exit code is 0 when every mapped secret is
present, 2 otherwise. In run mode the exit code is the child's.
"""

import argparse
import json
import os
import subprocess
import sys


def extract_value(entry):
    """Pull the secret string out of a flat or nested source entry."""
    if isinstance(entry, dict):
        for key in ("computed", "raw", "value"):
            v = entry.get(key)
            if isinstance(v, str) and v:
                return v
        return None
    if isinstance(entry, str) and entry:
        return entry
    return None


def fetch_secrets(source_command):
    """Run the source command and return {source_name: value-or-None}.

    Raises RuntimeError (message contains no secret material) on any
    failure: non-zero exit, non-JSON output, or a non-object document.
    """
    proc = subprocess.run(source_command, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            "secret source command failed (exit %d)" % proc.returncode)
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        raise RuntimeError("secret source did not return JSON")
    if not isinstance(data, dict):
        raise RuntimeError("secret source JSON was not an object")
    return {name: extract_value(entry) for name, entry in data.items()}


def load_config(path):
    with open(path, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)
    cmd = cfg.get("source_command")
    mapping = cfg.get("secrets")
    if not isinstance(cmd, list) or not cmd:
        raise RuntimeError("config: 'source_command' must be a non-empty list")
    if not isinstance(mapping, dict) or not mapping:
        raise RuntimeError("config: 'secrets' must be a non-empty object")
    return cmd, mapping


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run a command with runtime-fetched secrets in its env.")
    parser.add_argument("--config", required=True,
                        help="path to the JSON config file")
    parser.add_argument("--check", action="store_true",
                        help="report presence (true/false) only, run nothing")
    parser.add_argument("child", nargs=argparse.REMAINDER,
                        help="command to run, after --")
    args = parser.parse_args(argv)

    try:
        source_command, mapping = load_config(args.config)
        found = fetch_secrets(source_command)
    except (OSError, RuntimeError) as exc:
        print("run-with-secrets: %s" % exc, file=sys.stderr)
        return 2

    present = {src: (found.get(src) is not None) for src in mapping}

    if args.check:
        for src, env_name in mapping.items():
            print("%s present: %s"
                  % (env_name, "true" if present[src] else "false"))
        return 0 if all(present.values()) else 2

    missing = [mapping[src] for src in mapping if not present[src]]
    if missing:
        print("run-with-secrets: missing secrets: %s"
              % ", ".join(sorted(missing)), file=sys.stderr)
        return 2

    child = list(args.child)
    if child and child[0] == "--":
        child = child[1:]
    if not child:
        print("run-with-secrets: no command given (use -- <command>)",
              file=sys.stderr)
        return 2

    env = dict(os.environ)
    for src, env_name in mapping.items():
        env[env_name] = found[src]
    return subprocess.run(child, env=env).returncode


if __name__ == "__main__":
    sys.exit(main())
