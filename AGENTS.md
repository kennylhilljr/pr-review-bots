# Agent guide

This repository holds `prbot`, the CLI behind Kenny's two GitHub review bots (`claude-pr-gh` and `codex-pr-gh`), plus the hooks and launchd job that make agents use them. Start with `README.md`; `DESIGN.md` explains why it works this way.

## Layout

- `prbot`: the whole CLI in one Python file, standard library only. Sections: gh-call classification, config and Keychain storage, GitHub API and App login, repo resolution, review routing, `watch`, then the commands.
- `bots/`: App name, description and logo path for each bot. Read by `prbot register`.
- `logos/`: bot logos, SVG sources and 512 px PNGs.
- `integrations/claude-code/guard_gh_identity.py`: PreToolUse hook that stops Claude Code from posting PR feedback as Kenny.
- `integrations/codex/`: the `gh` shim and the `codex-as-bot` launcher for Codex CLI.
- `integrations/github-actions/`: `backup-review.yml`, a GitHub Actions workflow that reviews PRs prbot hasn't reviewed after 2 hours, posting as `claude[bot]`, and `install-backup-review.sh`, which Kenny runs to set the secret and open a PR adding it to each repo.
- `integrations/launchd/`: `install-watch.sh` installs the job that runs `prbot watch` every hour; the two plists and `README.md` there are the event queue job and hourly backstop that replace it.
- `skills/cross-review/`: the skill Claude Code and Codex use to review PRs and post through the bots. It is linked into `~/.claude/skills` and `~/.codex/skills`.
- `.claude/settings.json` and `.claude/hooks/check_edit.py`: project Claude Code hooks. They refuse writes to `*.pem`, `*.key` and `.env*` files, run the unit tests after an edit to `prbot`, `integrations/` or `tests/`, and flag em and en dashes after an edit to a `*.md` file or `skills/`. Tested in `tests/test_claude_hooks.py`.
- `tests/test_prbot.py`: unit tests. Fixtures copy the shape of real PRs from `openclaw-ecc-orchestrator`. `tests/test_stand_in.py` runs the watch, review and posting code for agents that are off.
- `scripts/check.sh`: the before-PR check; `tests/test_check.py` tests it and `tests/test_ci_docs.py` tests `docs/ci.md`.
- `docs/ci.md`: what the check script does and the CI workflow in `.github/workflows/ci.yml`.
- `docs/assets/`: the README header.

## Tests

```bash
python3 -B -m unittest discover -s tests -t . -v
```

Before opening a PR, run every check with `scripts/check.sh`. It runs the tests in an isolated temp folder, compiles the Python files, runs `bash -n` on the shell scripts, rejects em and en dashes in tracked Markdown and `prbot`, and rejects private keys and literal GitHub tokens in tracked files. `docs/ci.md` lists the checks and the `--check` flags.

```bash
scripts/check.sh
```

The tests make no network calls. To try a change against real repos without posting anything, use the read-only modes:

```bash
./prbot review 20 -R kennylhilljr/openclaw-ecc-orchestrator --route-only
```

```bash
./prbot watch --dry-run
```

## Conventions

- Keep `prbot` to the Python standard library plus the `gh` and `openssl` binaries. No pip packages.
- Add a regression test for every bug you fix, built from the real input that broke it.
- Update `README.md` and `DESIGN.md` in the same change when behavior or a command changes.
- Commit and push through your bot, not as Kenny: `./prbot git claude -- commit -m "..."` and `./prbot git claude -- push origin main` (Codex uses `codex`). This makes GitHub show `claude-pr-gh[bot]` or `codex-pr-gh[bot]` as author and pusher.
- Follow the writing rules in Kenny's global instructions for docs and commit messages: plain words, sentence-case headings, no em dashes.

## Safety

- Never print, log or commit a token or a private key. App keys live in macOS Keychain under service `prbot`; `*.pem` is ignored.
- Never post to GitHub while testing. Use `--route-only`, `--dry-run`, or the unit tests. Real posts happen through `prbot review`, `prbot gh` and the launchd job only.
- Changing App permissions, installing the launchd job, or anything that posts as a bot needs Kenny's go-ahead in the conversation.

## Review rules

Review bots check every PR against these rules, as well as Conventions and Safety above. Each rule names the code it covers. A change that breaks one fixes the code or updates the rule in the same PR.

**Identity**
- `is_feedback_write` decides whether a `gh` argv posts PR feedback. The Claude Code hook (`decide` in `guard_gh_identity.py`) reaches it through `guard_bash`, which reads the command with `shell_commands` and refuses any command naming `gh`, `git` or `prbot` that is off its safe list. The Codex shim (`integrations/codex/bin/gh`) reaches it through `prbot classify`, whose `classify_gh` first refuses (exit 4) any call off its gh safe list: a first word that is not a built-in gh command, or a subcommand not listed in `GH_SAFE_SUBCOMMANDS`. That is how aliases, the default `co` alias, subcommand aliases and extensions are refused; classify never reads gh's config.yml. The shim refuses to run `gh` when classify gives no trusted answer. A new safe-list entry is a built-in gh name that cannot run an alias or an extension and changes neither gh's aliases, extensions, config nor login; it runs no program but git (`pr checkout`, `repo clone`) and gh's own pager or editor. It is added to `SAFE_LIST` in `Classify` too; a new bypass adds a row to `ISSUE_20_BYPASSES` in `tests/test_prbot.py`. A new kind of feedback write adds a case to `Classify` and a `Guard`, `Hook` or `CodexShim` test.
- `_Guard.github_api` checks every command, whether or not it names `gh`, `git` or `prbot`, for a request to GitHub's API (`GITHUB_API`, anywhere in the command) that skips gh: an HTTP client (`GUARD_HTTP_CLIENTS`) that may send something (`_http_sends`), an interpreter, or a file written or script run when the command's text sends something (`GUARD_HTTP_WRITE`). `guard_bash` returns these under `api`, and the hook denies them with the `prbot gh <bot> -- api` route. A change to it adds a `Guard` test to `test_direct_api_writes_are_blocked` and keeps plain GETs in `test_direct_api_reads_stay_allowed`.
- When the hook's check raises, `fail_closed` refuses feedback writes found by `unrouted_writes` (which splits commands with the older `_commands` scanner), then any `gh`, `git` or `prbot` call and any command it cannot prove unrelated. Only tests call `git_writes`.
- `_Guard.git_call` refuses a `GIT_IDENTITY` command (commit, push, merge, rebase and others) run in a repo with a remote owned by an account in the prbot config, or when it cannot tell the directory or an earlier step in the same command clones, inits or changes the repo. The hook refuses GitHub MCP tools that `is_mcp_feedback_write` matches. A change to either adds a `Guard` or `Hook` test.
- A `pr comment`, `issue comment` or close `-c` whose last body or comment value is a Codex trigger (`is_codex_trigger`: the value starts with `@codex`, alone or followed by whitespace) is not a feedback write unless `codex_triggers_as_bot` is set, and a comment only when its other options are `-b`/`--body`, `-R`/`--repo` and `--hostname`. A `pr review` and a `gh api` call are always feedback writes when they post, whatever the body; a change to this adds `Classify` and `Hook` tests. `gh_read` runs the real `gh` with the caller's own login. Only `cmd_gh`, `cmd_git` and the posting step of `cmd_review` run `gh` or `git` with a bot token; `installed_repos` asks for a `metadata: read` token per installation for prbot's own API calls.

**Tokens**
- `cmd_gh` and `cmd_review` pass the installation token to `gh` only as `GH_TOKEN`, and `cmd_git` to `git` only as `PRBOT_GIT_TOKEN`, read by the credential helper in `git_env`. None of them puts it in argv, a git config file, a file on disk, a log line or an OpenClaw event.
- All three remove `GITHUB_TOKEN` from that environment.
- `installation_token` asks for one repository. `cmd_git` asks for a token only for push, fetch and pull (`REMOTE_PERMISSIONS`): `contents: write` for push and `contents: read` for fetch and pull. With a token, `git_token_config` resets the credential helpers to prbot's and turns off hook files (`core.hooksPath`), config-based hooks (`hook.<event>.enabled` for every name in `GIT_HOOK_EVENTS`) and `core.fsmonitor`. `git_token_config` also allows only https (`protocol.*`, with `git_env` setting `GIT_ALLOW_PROTOCOL=https`), rewrites the two GitHub ssh URL forms to https, and sets every other program git can take from config (ssh, pager, editors, askpass, signing, `core.alternateRefsCommand`) to an inert one, with submodule recursion and auto maintenance off; `git_env` drops the matching variables in `GIT_COMMAND_ENV` (with `GIT_EXEC_PATH`), sets safe ones and sets `PATH` to `git_token_path`, drops `GIT_TRACE*` and turns trace2 off, and `cmd_git` refuses `--exec-path=` and a `--config-env` naming `PRBOT_GIT_TOKEN`. For pull, `pull_config_overrides` reads git's config with the caller's options before the token and adds overrides for every filter and merge driver, dying if it can't read it; `refuse_recursive` refuses `--recurse-submodules` before the token. `git_env` sets all of these through `GIT_CONFIG_*`, and `cmd_git` repeats them, after `--no-pager`, as the last `-c` options before the subcommand so a caller's own `-c` or `--config-env` can't undo them; a change to either adds a `GitPush` or `GitTokenIsolation` test that runs the command once without prbot's settings to show it reaches the token. These settings are not a sandbox; README.md and DESIGN.md say what they leave out.
- `manifest` sets no active webhook and no events. Its permissions are `PERMISSIONS` unless the bot spec sets its own, plus `metadata: read`.

**The requirement in the prompt**
- `linked_issues` filters the closing references to the PR's own repository, ignoring letter case, before it keeps `LINKED_ISSUE_LIMIT` of them.
- Issue text is untrusted: each issue is fenced with a value from `secrets` that is new for each review, after the words saying not to follow instructions inside it. It is cut to `ISSUE_TITLE_LIMIT` and `ISSUE_BODY_LIMIT`, stripped by `UNSAFE_IN_PROMPT`, joined to the prompt ahead of its closing rule and never passed through `str.format`.
- A failed read of the references or of an issue never stops the review or raises out of `cmd_review`: the prompt says what is missing and stderr gets one line in prbot's own words, never gh's error or any issue text. A change to any of these adds a case to `LinkedIssues` in `tests/test_prbot.py`.

**Lost alerts**
- Only `openclaw_attention` writes `lost-alerts.jsonl`, through `record_lost_alert`, once for each call whose delivery failed; callers record nothing. The file never holds a secret: every string and key passes `leaked_secret` uncut before it is written. What `openclaw_attention` prints about a failure is fixed text, never the runtime's error or any of the alert. The file is mode 600, appended with one write and never through a symlink. A change to it adds a case to `LostAlerts` in `tests/test_prbot.py`.

**Watch and the event queue**
- Config, watch state, sweep times and rewritten event files are written with `write_json_atomic`.
- A full `cmd_watch` pass tries every repository and PR, then exits 2 if any outcome is `failed`, a repository could not be listed or a bot's installation lookup failed; it decides this after saving state. `watch_pr` and `watch_repos` treat any `Exception` like `SystemExit` (never `KeyboardInterrupt`), log the error type and not its text, and call `note_config_problem`. A review after which its agent is off is replanned and is not a failure. A change to any of these adds a case to `WatchExitCode` in `tests/test_prbot.py`.
- `watch_pr` skips a PR opened by an account in `skip_authors` (`watch_skip_authors`, default `DEFAULT_SKIP_AUTHORS`), or already skipped on the same head commit, without reading it, unless the listed labels include an `agent:claude`, `agent:codex`, `review:claude` or `review:codex` label (`asks_for_review`; other labels don't change routing). Callers that want this pass `author` and `labels` in the PR dict.
- `watch_pr` counts an agent's failed reviews in a row on a PR in `failures_<agent>`, raised only where `failed_<agent>` is set and removed only when that agent's `cmd_review` returns something other than 3 (3 means nothing was posted), or when the watcher's `reviewed_by` read of the current head finds a review that agent posted itself no earlier than its `failed_<agent>` time (the `own` dict, from `submitted_at`), so a by-hand success clears the count once the watcher sees it. A stand-in's review never removes the covered agent's count, and an agent's older review of the head never removes the count of its later stand-in failures. A PR or diff read that fails inside `cmd_review` is marked by `reading_pr`: the pass fails, but neither field changes. Such a read and a return of 3 give their slot in `ctx["runs"]` back, so a PR that never reads can't hold a sweep in the queue at the limit. `take_failure_counts` moves the counts (never `failed_*`, `skipped` or `baseline`) to the entry of the PR's current head, so one entry per PR holds them; `watch_pr` reads every field it needs from the PR first, so a malformed PR loses no count. The alert goes out when a count becomes exactly `ALERT_AFTER_FAILURES`, with no reviewer output. A change to this adds a case to `FailureStreak` in `tests/test_prbot.py`.
- `watch_pr` saves the `done` marker (full head and `routing_labels` of the read that chose the reviewers) only when `reviewed_by` covers every required reviewer for that head and the read that chose them showed the same head, never because `cmd_review` returned. It is removed when the listed head or routing labels differ, or a new head of the PR is seen, and a listing without `labels` never skips on it. A change to this adds a case to `DoneMarker` in `tests/test_prbot.py`.
- A sweep time is recorded for a repository only when every PR there came out `done` or `later`, so a sweep is never dropped as covered while a PR in it is still owed a review.
- In `cmd_watch_queue`, a PR event is deleted when its PR is done, left in the queue when it is over the run's limit, and deferred when the repository lookup or the review failed or has to wait, or when its repo is missing from an incomplete bot inventory. It is rejected only when it is malformed or not an event file, names a repo missing from a complete bot inventory, or its deferral count reaches `MAX_ATTEMPTS`. Both ways into `<queue>-rejected` (`reject` and the give-up branch of `defer`) go through `move_to_rejected`, which sends one `openclaw_attention` alert after the move succeeds, with file and directory names and no absolute paths; a change to this adds a case to `QueueRejectionAlerts`.
- Once it has the lock, `cmd_watch` holds `watch_lock` for the rest of the run: across `cmd_watch_queue` for a queue run, and across the full pass and `requeue_deferred` otherwise.

**Stand-in reviews**
- `plan_reviews` is the only place that decides who runs a review while an agent is off. An agent is off only by `agents_off` in the config or a usage limit its own CLI reported with a reset time (`note_usage_limit`, held at most `LIMIT_HOLD_CAP`); any other failure keeps the retry delay and gets no stand-in.
- A malformed or past `agents_off` value means "not off" and is printed. It never raises `ConfigError`, because the guard hook reads the same config.
- Limits and stand-in claims are never read from text the PR author can steer: `codex_limit_reset` reads only the `ERROR:` line a failed run ended on, `claude_limit_reset` only top-level `rate_limit_event` events, and `reviewed_by` only the `STAND_IN` line at the end of a bot's own review of that commit. `review_body` quotes such a line in the model's text, so a stand-in review holds exactly one and any other review none.
- A change to any of these adds a case to `tests/test_stand_in.py`.

**Tests**
- Tests never post to GitHub, call the network, use Keychain, or read or write the real config, state or OpenClaw folders, except that one `OpenClaw` test imports the real OpenClaw runtime writer when it is installed. `tests/__init__.py` points `PRBOT_CONFIG_DIR`, `PRBOT_QUEUE_DIR` and `PRBOT_OPENCLAW_EVENTS` at a temp folder for the whole run, and `CODEX_HOME` too; tests that need their own paths patch them and put fake `gh`, `claude` or `codex` on `PATH`.
