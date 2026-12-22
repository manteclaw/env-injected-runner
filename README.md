# env-injected-runner

Run a command with secrets that **never touch disk**: fetch only the
named secrets from a secret manager at runtime, inject them into the
child process's environment, and exit with the child's exit code. Plus
a `--check` mode that reports only whether each named secret is
*present* (true/false) — never its value.

```bash
# Is everything I need actually in the manager?
python3 run-with-secrets.py --config config.json --check
# EXAMPLE_API_KEY present: true
# STORAGE_ACCESS_KEY_ID present: true
# STORAGE_SECRET_ACCESS_KEY present: false     <- exit code 2

# Run the job. The secrets exist only in the child's environment,
# for the length of this one run.
python3 run-with-secrets.py --config config.json -- ./my-backup.sh
echo $?   # <- the child's exit code, propagated
```

## How it works

The secret source is **any command that prints a JSON object on
stdout** — a secret-manager CLI's export command, a small wrapper
script, whatever you already use. Nothing about a specific manager is
baked in. Two value shapes are accepted, because real managers differ:

```json
{"NAME": "flat-value"}
{"NAME": {"computed": "nested-value"}}
{"NAME": {"raw": "nested-value"}}
```

A JSON config file maps source names to the environment variable
names the child should see (see `config.example.json`):

```json
{
  "source_command": ["your-secret-manager-cli", "export", "--format", "json"],
  "secrets": {
    "SOURCE_NAME_ONE": "CHILD_ENV_ONE",
    "SOURCE_NAME_TWO": "CHILD_ENV_TWO"
  }
}
```

Only the names listed in the config are injected; the rest of the
source's output is read, used for those names, and dropped. If any
mapped secret is missing, the child is **not** run and the exit code
is 2, with the missing *names* (never values) on stderr.

## The contract, stated plainly

- Secrets are never written to a file by this tool.
- Secrets are never printed by this tool — not in `--check`, not in
  errors, not in any mode. Errors name missing secrets; they never
  quote source output.
- The child gets the secrets through its environment, which is the
  delivery mechanism most tools already read (`os.environ`,
  `$VAR`). What the child does with them afterwards is the child's
  business — if the child echoes its environment, that's on it.

## Honest limits

- Environment variables are visible to the same user via
  `/proc/<pid>/environ` while the child runs. This tool removes the
  *at-rest* copy (the plaintext `.env` sitting on disk forever, in
  backups, in tarballs); it does not make a running process's memory
  unreadable to its own owner. That trade is the right one for
  cron-driven jobs on a single-operator box, which is the use case.
- The source command runs with your privileges. Point it at a tool
  you trust; this runner adds no sandboxing around it.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

The suite uses a stand-in source command and proves the headline
properties: `--check` reports presence only, values never appear in
the runner's stdout/stderr in any mode, the child receives values via
its environment, the child's exit code propagates, a missing secret
blocks the run, and the shipped source contains no manager-specific
names or paths.

## Why this exists

A plaintext credential file on disk is a permanent liability: it gets
backed up, tarballed, snapshotted and forgotten. Fetching the handful
of secrets a job needs at the moment it runs — env-only, never
printed, never written — removes that whole class of accident. This
pattern replaced an email-based key-retrieval route in production
after the email route became unreliable; the keys now live in the
manager and nowhere else.

## License

MIT — see `LICENSE`.

---
<!-- manteclaw-funnel -->
**More from Manteclaw:** free MCP server with 100 tools (no API key) — add `https://manteclaw-mcp-lite.fly.dev/mcp` to your MCP client. Paid per-call x402 APIs (signed receipts, five chains): https://manteclaw-x402.fly.dev/ · Offline dev-tool bundles: [Signatures, Hashes & Encoding Toolkit](https://payhip.com/b/jqvT4) and more at https://payhip.com/Manteclaw
