# Runner configuration

The launcher accepts a JSON configuration via `--config FILE`. `prepare` prints
the generated configuration path. Its `runtime` names a prepared bundle under
`~/.local/share/evaluator/runtimes/`. Keep credentials in host files, never command
arguments. The launcher checks the sandbox before starting the model and has no
unsandboxed fallback.

## Codex

Default launch uses `codex exec --json` with the exact prompt on stdin and the
registered model. For full tool permission inside the mandatory evaluator
Bubblewrap boundary, set this command explicitly:

```json
{
  "runtime": "REPLACE_WITH_PREPARED_RUNTIME",
  "credentials": [".magnus/config.json", ".codex/auth.json"],
  "command": ["codex", "exec", "--skip-git-repo-check", "--json", "--dangerously-bypass-approvals-and-sandbox", "--model", "{model}", "-"],
  "prompt_delivery": "stdin"
}
```

This disables Codex's inner sandbox and approvals. Use it only with the evaluator's
outer boundary active; nested namespaces may fail on some WSL2 installations.
No reasoning override is added automatically. Record explicit overrides in `command`.

## MiniMax Code

Authenticate on the host using `mcode login --region cn` or `--region global`.
If credentials retain an old expiry, finish active runs, log out and log in again.
Preflight and launch require at least four hours of remaining access-token validity;
there is no token refresh during the timed run.

The tested MCode 0.7.9 configuration is:

```json
{
  "runtime": "REPLACE_WITH_PREPARED_RUNTIME",
  "credentials": [".magnus/config.json", ".minimax/auth/prod/cn/mcode-public/auth.json", ".minimax/auth/prod/cn/mcode-public/auth-state.json"],
  "command": ["mcode", "exec", "--permission", "full", "--output-format", "json", "--model", "{model}", "{prompt}"],
  "prompt_delivery": "argument",
  "minimax_first_event_timeout_ms": 1200000,
  "minimax_retry": {"max_retries": 2}
}
```

For a global login, use the `en` credential directory. Check the syntax against the
installed executable when using another runner version. Each attempt has fresh state.

`minimax_first_event_timeout_ms` accepts integers from 1 to 3600000 and controls
first-response waiting per request, not total attempt duration or stream-idle waits.
It is set inside the sandbox; host environment variables are cleared.

The optional retry wrapper accepts one or two retries across the runner process,
for model-endpoint HTTP 502/503/504 responses only. It resends identical request
bytes after 5 seconds and then 20 seconds, preserving the session and completed
tool results. Authentication errors and failures after a successful stream begins
follow native error handling. `retry-events.jsonl` and `launch.json` record observed
retries and waits; a successful run without retries does not validate interception.

## Custom commands and isolation

`command` is an argument vector, never shell text. `{model}` selects the registered
model. `prompt_delivery` is `stdin`, `argument`, or `file`; the latter two use a
standalone `{prompt}` argument. Supplying `credentials` replaces the default list.
Use `--exec PROGRAM ARG ...` as the last CLI option to override the command.

The sandbox exposes approved committed agent files read-only, the output directory
writable, fresh HOME/temp directories, and approved runtime/system paths. It hides
host home, other attempts, Git credentials and evaluator references. Runtime bundles
are prepared from the committed dependency lock. Authentication files are mounted
read-only. No host Docker socket is exposed.

Internet access and shared Magnus backend history remain available. Bubblewrap
provides a local filesystem boundary, not isolation from remote public material
or previous backend jobs. Keep backend access and runner configuration consistent.
