![pr-review-bots: claude-pr-gh and codex-pr-gh reviewing a pull request, with claude-dev-gh, codex-dev-gh, skills-bump and openclaw-ops-assist alongside](docs/assets/readme-header.webp)

<p align="center">
  <img alt="Python 3.9+" src="https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="Runtime dependencies: Python standard library" src="https://img.shields.io/badge/runtime%20dependencies-standard%20library-0F172A?style=flat-square">
  <img alt="Tests: unittest" src="https://img.shields.io/badge/tests-unittest-22C55E?style=flat-square">
  <img alt="Bots: claude-pr-gh and codex-pr-gh, with claude-dev-gh, codex-dev-gh, skills-bump and openclaw-ops-assist" src="https://img.shields.io/badge/bots-claude--pr--gh%20%C2%B7%20codex--pr--gh%20%C2%B7%20claude--dev--gh%20%C2%B7%20codex--dev--gh%20%C2%B7%20skills--bump%20%C2%B7%20openclaw--ops--assist-5F72F6?style=flat-square">
</p>

# pr-review-bots

Two GitHub Apps, and the tooling around them, so that PR feedback written by Claude or Codex is posted as `claude-pr-gh[bot]` or `codex-pr-gh[bot]` instead of under Kenny's own account. A reader of any PR can then tell at a glance which comments a person wrote and which ones an agent wrote.

Everything runs locally through one command, `prbot`. It signs in as the right App, gets a token that lasts one hour and works on one repository, and runs `gh` with it. It also routes reviews: Codex reviews what Claude wrote, and Claude reviews what Codex wrote, unless you say otherwise. While one of them is off or out of usage, the other stands in for it. [`DESIGN.md`](DESIGN.md) explains the reasoning behind each choice.

The tool is for one operator, Kenny, who runs Claude Code and Codex against his own repositories. It is a single-user setup on a Mac, not a service others can sign up for. The code is MIT licensed.

## Where it fits

This repository covers one job in a wider agent platform: review and attribution on GitHub. Around it:

- [`openclaw-ecc-orchestrator`](https://github.com/kennylhilljr/openclaw-ecc-orchestrator) is the agent runtime. Its GitHub event router feeds the `prbot watch --from-queue` job, and `prbot` writes `attention.required` events into it when a review finds P1 or P2 problems.
- [`issue-worker-bots`](https://github.com/kennylhilljr/issue-worker-bots) works issues and opens PRs, which these reviewers then read.
- [`skills-catalog`](https://github.com/kennylhilljr/skills-catalog) supplies the shared skills mounted as a submodule at `.agents/skills/shared`.
- [`agent-control-plane-infra`](https://github.com/kennylhilljr/agent-control-plane-infra) holds the migration plan for the platform. It is one of the six repos that carry the backup review workflow.

## Project status

Both Apps are registered and installed on all of `kennylhilljr`'s repositories, and both have posted through `prbot` on [openclaw-ecc-orchestrator](https://github.com/kennylhilljr/openclaw-ecc-orchestrator).

| Piece | Status |
| --- | --- |
| `claude-pr-gh` and `codex-pr-gh` Apps | Live. Keys in macOS Keychain. |
| `prbot gh` (post as a bot) | Working. |
| `prbot review` with Claude reviewing | Working; posted a review on PR 20. |
| `prbot review` with Codex reviewing | Built, but not yet seen end to end. The first run stopped at a Codex usage limit. |
| Claude Code guard hook | Installed and blocking direct posts. |
| Codex CLI `gh` shim | Built and tested locally; not yet used in a live Codex session. |
| `prbot watch` (automatic reviews) | Live: launchd runs the full pass every hour as a backstop across all 21 repos. |
| `prbot watch --from-queue` (event-driven reviews) | Live: the queue job in `integrations/launchd/` runs it whenever the event router queues a file. |
| `cross-review` skill | Linked into `~/.claude/skills` and `~/.codex/skills`. |
| `prbot git` (push as a bot) | Live for both bots, with Contents write. |
| OpenClaw | Reviews with P1 or P2 findings appear in OpenClaw as `attention.required` under the `github` run, written through the orchestrator runtime's event writer. Each reason starts with the bot it comes from, such as `[claude-pr-gh] review findings: owner/repo#20`, because all bots share one Slack identity; a reason without such a tag gets `[prbot]`. If the runtime is not installed, nothing is printed and the alert is kept in `lost-alerts.jsonl` (see [Review new commits automatically](#review-new-commits-automatically)). |
| Backup review (GitHub Actions) | Installed on the six repos the worker bots code in. See [Backup review when the Mac is offline](#backup-review-when-the-mac-is-offline). |

## Architecture

```mermaid
flowchart LR
    CC["Claude Code"] --> GUARD["Guard hook"]
    CX["Codex CLI"] --> SHIM["gh shim"]
    WATCH["prbot watch, on GitHub events and hourly"] --> PRBOT["prbot"]
    YOU["prbot review, run by you"] --> PRBOT
    GUARD --> PRBOT
    SHIM --> PRBOT

    PRBOT --> REVIEWER["Other agent, read-only review"]
    REVIEWER --> PRBOT

    PRBOT --> KEY["App key in macOS Keychain"]
    KEY --> TOK["One-hour token for one repo"]
    TOK --> GH["gh and git"]
    GH --> GITHUB["GitHub, as claude-pr-gh or codex-pr-gh"]
```

Reads such as `gh pr view` and `gh pr diff` always use your normal `gh` login. Only posts go through a bot.

## Requirements

| Dependency | Required | Purpose |
| --- | --- | --- |
| Python 3.9 or newer | Yes | Runs `prbot`, the guard hook and the tests. |
| `gh` (GitHub CLI) | Yes | Every read and post goes through it. Log in with `gh auth login`. |
| `openssl` | Yes | Signs the App login (RS256). |
| macOS Keychain (`security`) | Recommended | Holds the App private keys. Other systems fall back to a mode-600 file in a mode-700 `~/.config/prbot/`. |
| `claude` CLI | For Claude reviews | `prbot review` runs it read-only, with subagents allowed (tested with 2.1.345). |
| `codex` CLI | For Codex reviews | `prbot review` runs it read-only, limited to the checkout by a permission profile, with `multi_agent_v2` subagents (tested with 0.178). |

There are no third-party Python packages. The tests use the standard-library `unittest` runner.

## Install and run locally

Clone the repository into `~/Documents/GitHub`, which is where the Claude Code hook below expects it, and put `prbot` on your PATH:

```bash
git clone --recurse-submodules --shallow-submodules https://github.com/kennylhilljr/pr-review-bots.git ~/Documents/GitHub/pr-review-bots
```

The shared skills catalog is a submodule at `.agents/skills/shared`, and the links in `.claude/skills/` point into it. If you cloned without `--recurse-submodules`, initialize it before running the checks, or the links dangle and `scripts/check.sh` fails with `shared skills missing`:

```bash
cd ~/Documents/GitHub/pr-review-bots && git submodule update --init --depth 1
```

```bash
ln -s ~/Documents/GitHub/pr-review-bots/prbot ~/.local/bin/prbot
```

Run the tests before first use:

```bash
cd ~/Documents/GitHub/pr-review-bots && python3 -B -m unittest discover -s tests -t . -v
```

### Register the Apps (once)

`register` opens a local page that sends the App definition to GitHub. You confirm the name on GitHub's page, GitHub sends you back, and the private key goes straight into Keychain. No key file is downloaded.

```bash
prbot register claude
```

```bash
prbot register codex
```

If GitHub says a name is taken, change it on GitHub's form or edit `name` in `bots/<bot>.json` first. Then install each App on your repositories and upload its logo from `logos/` on the App's settings page; GitHub has no API for logos.

```bash
prbot install-url claude
```

Check that each App can sign in and sees its installations:

```bash
prbot whoami claude
```

### Post as a bot

Put prbot's own options before `--`, and the `gh` command after it:

```bash
prbot gh claude -R kennylhilljr/openclaw-ecc-orchestrator -- pr comment 15 --body-file review.md
```

Without `-R`, prbot uses the `origin` remote of the current directory.

### Push as a bot

Agent commits and pushes should show the bot, not you. `prbot git` sets the bot as author and committer (`claude-pr-gh[bot] <349557468+claude-pr-gh[bot]@users.noreply.github.com>`), which is what makes GitHub show the bot and its logo on the commit. For push, fetch and pull it also supplies a one-hour token for that one repository: contents write for push, which needs the App's **Contents** permission set to read and write, and contents read for fetch and pull. While git holds that token it runs no hooks (hook files, a `core.hooksPath` folder such as `.husky`, or config-based `hook.*` entries) and no `core.fsmonitor` command. It also talks only https (`ext::`, ssh, local paths and other remote helpers are refused, and `git@github.com:` and `ssh://git@github.com/` remotes are fetched and pushed over https without changing their config), runs no pager, editor, askpass, signing or `core.alternateRefsCommand` program, and stays out of submodules: `--recurse-submodules` is refused, and turning it off is fine. Its `PATH` is git's own folder plus the system folders, `GIT_EXEC_PATH` is dropped and `--exec-path=` is refused, so a program config only names, such as an external merge strategy (`-s`, `pull.twohead`), is never found in a folder you or the checkout added. A pull also replaces every clean, smudge and process filter in git's config with none and marks it required, and makes every custom merge driver fail, so a file that needs one is left as a conflict. So a pull in a checkout that uses Git LFS or another filter fails at checkout instead of running the filter; a global `filter.lfs` from `git lfs install` does no harm while no file uses it. Signed commits and signed pushes fail rather than run the signing program. Tracing that could print the token (`GIT_TRACE*`, trace2) is off, and `--config-env` may not name `PRBOT_GIT_TOKEN`. When you need a filter, a merge driver, an editor or signing, run `prbot git <bot> -- fetch`, then `prbot git <bot> -- merge` or `rebase`, which hold no token and run git normally. Run a repository's own pre-push or post-merge checks yourself before or after `prbot git`. These settings cover what git's config and environment can make git run; they are not a sandbox against a replaced `git` binary or config changed while git runs.

```bash
prbot git claude -- commit -m "Fix the thing"
```

```bash
prbot git claude -- push origin main
```

The token reaches `git` through a credential helper that reads it from the environment, so it never lands in git config or on disk. Do not use `Claude <noreply@anthropic.com>` as the author: GitHub links that email to Anthropic's own `claude` account.

### Review a PR with the other agent

```bash
prbot review 18 -R kennylhilljr/openclaw-ecc-orchestrator --route-only
```

`--route-only` prints who wrote the PR and who will review it, without running a model or posting. Drop it to run the review and post it; use `--dry-run` to run the review and print it instead. Run from a checkout of the repository when you can, so the reviewer can read files beyond the diff.

prbot reads the Claude run's stream-json output. When any part of the review, subagents included, came from a model other than the one the run started on, the posted review carries a "Model check" line above the footer naming the models. Claude Code moves to an older model when its safety checks refuse a response (seen: `claude-opus-4-8`), so the review may not be the requested model's. prbot fails the review when the output is malformed, names no model that answered, or ends in an error result.

Codex reviews use the `model` from your `~/.codex/config.toml` and nothing else from that file (reading it needs Python 3.11; without it Codex picks its default model). The reasoning effort is medium, or high when the diff touches a sensitive path such as a workflow, auth code, a migration, a lock file or `prbot` itself (`SENSITIVE_PATHS`).

Each Claude review leaves `subagents/*.meta.json` files under `~/.claude/projects/`, even with `--no-session-persistence`. They hold the agent type and description, not review content.

How the reviewer is chosen:

1. `--reviewer claude|codex|both` on the command line.
2. A `review:claude` or `review:codex` label on the PR.
3. Otherwise the other agent. The author comes from an `agent:claude` or `agent:codex` label, or else from commit authors and `Co-Authored-By` trailers.

If the author is unclear and nothing names a reviewer, prbot posts nothing and exits with code 3.

The reviewer also gets the requirement: the title and body of the issues the PR closes, and is asked to report each unmet acceptance criterion as a P1 finding. prbot reads the PR's closing references, keeps those in the PR's own repository, and reads at most the first three of them, with your own `gh` login. Titles are cut at 200 characters and bodies at 6000, with a note saying so, and control characters other than newline and tab are removed. `--route-only` reads none of this.

A missing requirement never stops a review. When no issue from the repository is linked, the prompt says so. When the references can't be read (an older `gh` without `closingIssuesReferences`, for example), or one issue can't be read, the prompt says what is missing, prbot prints one line to stderr with the `gh` command that shows why, and the review runs with what it has.

### When a reviewer is off or out of usage

While the chosen reviewer is off, the other agent reviews in its place and posts as its own bot, even when that agent wrote the PR. This covers `prbot watch`, `prbot review`, `--reviewer` and the `review:*` labels. The review says so in one line above the footer:

```text
Stand-in review: codex is off until 2026-12-26 18:02 EST (its usage limit), so claude reviewed this commit in its place.
```

An agent is off in two cases:

- You turned it off in `~/.config/prbot/config.json`, with an ISO 8601 time that has an offset. It is back on by itself after that time.

  ```json
  "agents_off": {"codex": "2026-12-26T18:02:00-05:00"}
  ```

  A value that is malformed or in the past means "not off"; prbot prints a line saying so and carries on.
- Its CLI reported a usage limit during a review. prbot reads the reset time (Codex's "try again at Dec 26th, 2026 6:02 PM", in local time, or Claude Code's `rate_limit_event`), keeps the agent off until then, at most 7 days, and runs the stand-in right away. The times are saved in `~/.config/prbot/agent-limits.json`. If the usage comes back early, delete that file. A limit message without a time is treated like any other failure and retried an hour later.

When both reviewers are asked for and one is off, the other gives one review that counts for both. When both are off, `prbot watch` waits and `prbot review` exits 2 and names both times. A review that fails for any other reason gets no stand-in. When the agent is back, it does not review commits a stand-in already covered; the next commit goes to it as usual.

### Review new commits automatically

`prbot watch` makes one pass over every open, non-draft PR on every repository the bots are installed on. Each new commit gets a review from the other agent, once.

`prbot watch --from-queue DIR` does the same for only the PRs named in GitHub event files in `DIR`. OpenClaw's GitHub event router writes one JSON file per PR event into `~/.local/state/github-events/prbot/`, and a launchd job with `QueueDirectories` starts a queue run as soon as one lands. A second launchd job runs the full pass every hour to catch anything the events missed. [`integrations/launchd/README.md`](integrations/launchd/README.md) has the two plists with install and rollback steps. The older `install-watch.sh` still installs a single job that runs the full pass every hour:

```bash
~/Documents/GitHub/pr-review-bots/integrations/launchd/install-watch.sh
```

How a pass behaves:

- It finds earlier reviews from the "Reviewed commit" line in each bot review, so it never reviews the same commit twice, even after a restart.
- Once every required reviewer's review of a commit shows on GitHub, prbot saves a done marker, and later passes read only the PR list for that PR. A new commit, or adding or removing an `agent:claude`, `agent:codex`, `review:claude` or `review:codex` label, clears the marker and the PR is read again. Other labels, label order and letter case don't. A `--dry-run` saves nothing.
- It runs at most 3 reviews per pass; the rest wait for the next pass. A review that stops before its reviewer starts, because the PR or its diff can't be read, does not use up one of the 3.
- A PR opened by `openclaw-ops-assist[bot]` or `dependabot[bot]` is skipped without a log line: ops reviews and merges its own PRs with a cross-model check, and lands Dependabot PRs after the same checks. An `agent:claude`, `agent:codex`, `review:claude` or `review:codex` label on such a PR still gets it reviewed. To change the list, set `"watch_skip_authors": ["openclaw-ops-assist[bot]"]` (logins as GitHub shows them) in `~/.config/prbot/config.json`; `[]` skips nobody.
- A PR it can't attribute is skipped and logged once, with the command to review it by hand. The skip is remembered for that head commit, so later passes read only the PR list: the PR is read again when a new commit arrives or an `agent:claude`, `agent:codex`, `review:claude` or `review:codex` label appears, and adding `agent:claude` or `agent:codex` then starts the review without a new commit.
- A review that fails is retried an hour later. When it failed on a usage limit, the other agent stands in within the same pass, if the limit of reviews per pass allows it; see [When a reviewer is off or out of usage](#when-a-reviewer-is-off-or-out-of-usage). Three failed reviews in a row by one agent on one PR send one `attention.required` alert to OpenClaw, naming the PR, the agent, the count and the commit, with none of the reviewer's output; later failures send no more. The count carries over to new commits and is cleared when that agent's review in the watcher succeeds, or when the watcher reads the PR and finds a review of its current commit that the agent posted itself after its last failure. So a success by hand with `prbot review` clears the count once the watcher sees it; a push before then leaves the count as it was. A stand-in's failures count against the stand-in. A wait for the retry delay, a usage limit that turns the agent off, a PR or diff that can't be read (tried again on the next pass, without the hour's delay), a review no longer asked for by the time it starts, a `--dry-run` and a failed `prbot review` run by hand leave it alone, and a stand-in's review never clears the count of the agent it covers.
- One failure does not end the pass. A PR that can't be read, a review that fails for any reason (a usage limit the other agent covers is not a failure) and a repository whose PRs can't be listed are logged with the error type, and the rest are still tried. The pass saves its state, moves deferred event files back and then exits 2. Drafts, PRs it can't attribute, reviews that only wait (the per-pass limit, the retry delay, both agents off) and a run that finds the lock taken exit 0.
- A review that runs longer than 900 seconds is stopped, along with every process it started, and counts as failed, so one stuck reviewer cannot hold up the PRs behind it. Set `PRBOT_REVIEW_TIMEOUT` (whole seconds) to change the limit. `prbot watch` and `prbot review` check it when they start and exit 2 with a message naming the variable if it is not a positive whole number; other commands ignore it.
- Only one watch run works at a time. A run that finds the lock (`~/.config/prbot/watch.lock`) taken exits 0 without looking at the queue. It logs that at most once an hour (the time of the last line is kept in `watch.lock-noted`), so the queue job's retries while a long review runs don't fill the log. A queue run holds the lock from checking the queue directory to its last move, and the hourly pass holds it until it has moved the deferred files back, so the queue job launched by those files waits for its next relaunch.

How a queue run treats the files:

- prbot only works on a queue directory that is `~/.local/state/github-events/prbot` itself or whose parent holds a regular file named `.github-events-queue`, which the event router creates. Anything else, a `DIR` that is a symlink, or a path that is not a directory, is refused with exit 2 and nothing is moved. This keeps a mistaken `--from-queue .` from emptying a checkout. The hourly pass applies the same check to `PRBOT_QUEUE_DIR` before moving deferred files back; when it refuses, the pass still runs and the command exits 2. The same refusal applies when `DIR-deferred` or `DIR-rejected` exists but is not a real directory (a symlink or a file).
- Several events for the same PR are handled as one, oldest file first.
- A sweep event, a file such as `sweep-20261103T150000000Z-3fa9c1.json` with `"kind": "sweep"`, means the router saw activity it could not pin to one PR. prbot recognizes sweeps by content, not by name. After the PR events, the run makes one full pass over the repos the pending sweeps name, or over every covered repository when any has a null `repo`, skipping PRs it just handled, with the usual limit and review timeout. Each kind of PR outcome is checked separately. If any PR in the pass was held back by the limit, the sweeps stay in the queue (a review ran, so each run still makes progress). Otherwise they are deferred when a review failed, a repository could not be listed, or a null sweep could not reach every repository; else deleted. Only the sweep files listed when the run started are deleted, so one written during the pass waits for the next run. Sweeps don't repeat work: prbot records in `~/.config/prbot/sweep-times.json` when each repository was last listed by a pass (queue or hourly) that left nothing owing there, and a repository listed after a sweep file was written is left out of that sweep. A burst of sweeps that arrived while one pass ran is deleted with one log line instead of running another full pass. A sweep is rejected when its `repo` is one the bots don't cover. Retry-delay waits and unavailable bots inside a sweep don't hold it; the hourly pass covers those PRs.
- An event or sweep for a repository missing from the bots' installations is rejected only when the installations of both bots were read and neither list is empty. With a bot unregistered, its lookup failing, or its list empty, the event is deferred instead and the run exits 2, since the repository may belong to the bot that couldn't be read.
- A PR's files are deleted once nothing is left to do on its head commit: it was reviewed, already had a review of that commit, is closed, merged or a draft, or can't be attributed.
- launchd restarts the queue job for as long as anything is in the queue directory, so the only files a run leaves there belong to PRs held back by its per-run limit. Two side directories sit next to it, outside it: for `DIR` they are `DIR-deferred` and `DIR-rejected` (for example `~/.local/state/github-events/prbot-deferred/`).
- A PR held back only by the limit keeps its files in the queue untouched. Every queue run reviews at least one PR (even with `--limit 0`), so launchd's relaunch after `ThrottleInterval` drains a burst of events about a minute apart.
- When a review fails, times out, waits out the one-hour retry delay, needs a reviewer bot that is not registered or not installed on the repo, or finds both agents off, the PR's files move to `DIR-deferred` and are then rewritten there with their `attempts` field raised by 1. An `attempts` value that is not a whole number of 0 or more is logged and counted from 0. The move comes first, so a failed rewrite leaves the event in `DIR-deferred` unchanged, never in two places. After 24 attempts a file goes to `DIR-rejected` instead, with an alert (see below). A failure makes the run exit 2, and the other PRs in the same run still go ahead.
- The hourly `prbot watch` moves every file in the deferred directory back into the queue after its pass, so the queue job checks those PRs again. It finds the queue through `PRBOT_QUEUE_DIR`, default `~/.local/state/github-events/prbot`.
- Files that are not JSON, are not `pull_request` events, lack a valid `repo` and `number`, or name a repository the bots are not installed on are logged and moved to `DIR-rejected`, and so is every other entry: dotfiles such as `.DS_Store`, names not ending in `.json`, subdirectories (moved whole, contents intact) and symlinks (the link itself moves; its target is never followed or touched). Left in place, any of these would make launchd relaunch the job every minute. Nothing cleans `DIR-rejected`; empty it by hand now and then.
- Each file moved to `DIR-rejected`, whether it can't be used or was given up on, sends one `attention.required` alert to OpenClaw after the move. The alert names the problem, the file as it is called in `DIR-rejected` (and its queue name, if a collision renamed it), why it was rejected, and the repository and PR number when known, with no absolute paths. A malformed event still gives whichever of the two is valid. A deferral, a file still settling, a file that vanished before the move and a `--dry-run` send none. An alert that can't be delivered is kept in `lost-alerts.jsonl` and the run goes on; the exit code and the file handling are the same either way.
- A file that is not valid JSON is left alone for its first 30 seconds, in case it is still being written, and rejected only if it is still unparsable after that. launchd's 60-second `ThrottleInterval` means the next run finds it settled. A modification time up to 5 minutes in the future counts as just written (clock skew); further ahead counts as settled, so such a file is rejected rather than held for as long as its timestamp says.
- A missing or empty directory exits 0 without output.
- `--dry-run` moves and deletes nothing and saves no state; `--limit` and `--baseline` work as in a full pass.

Log: `~/Library/Logs/prbot-watch.log`. State: `~/.config/prbot/agent-limits.json` (usage limits still running) and `~/.config/prbot/watch-state.json`, always written through a temp file and a rename; a damaged state file is moved to `watch-state.json.corrupt-<UTC time>`, logged, and replaced by an empty state. Each entry is for one commit of a PR. `failed_claude` and `failed_codex` hold the time of a failed review; `failures_claude` and `failures_codex` count an agent's failed reviews in a row on the PR, and only the entry of the PR's latest head holds them. `done` holds the full head commit and the sorted routing labels of a commit whose required reviews are all posted; a different head or label set removes it, so the PR is read again. Deleting it, or the whole file, only costs those reads. Single entries with the wrong shape (not an object, unknown fields, a failure time that is not a number or is more than a day in the future, a failure count that is not a whole number of 1 or more, a malformed `done`) are dropped with one log line each. An alert that could not be delivered to OpenClaw (no runtime, no events folder, or the runtime raised) is kept in `~/.config/prbot/lost-alerts.jsonl`, one JSON line with the UTC time, reason and detail, readable only by you (mode 600), with secrets and private paths withheld; it is not resent or cleaned up automatically, so read it and delete it yourself. The `retry_not_before_*` times an older version kept for each PR are moved to `agent-limits.json`. A full pass normally keeps state only for PRs still open, but it keeps the old entries of any repository whose PRs it could not list, and prunes nothing at all when a bot's installations could not be read. To see what a pass would do without posting, run `prbot watch --dry-run`. To start from now and skip the commits already open, run `prbot watch --baseline` once before installing the job. To remove a job installed by `install-watch.sh`, run `install-watch.sh --uninstall`.

### Backup review when the Mac is offline

`prbot watch` only runs while the Mac is awake. [`integrations/github-actions/backup-review.yml`](integrations/github-actions/backup-review.yml) is a GitHub Actions workflow that fills the gap:

- Every 30 minutes it looks for open, non-draft PRs whose newest commit is at least 2 hours old and has no review, either from prbot ("Reviewed commit") or from an earlier backup run ("Backup review of commit").
- It reviews up to 3 of them, one at a time, with the Claude Code GitHub Action. It uses the same prompt prbot uses, less the line about subagents, with only Read, Grep and Glob, and it may read only the PR's checkout and the diff. The posting step refuses to post a review that contains a private key, a GitHub token, an API key or a path to a dotfile or private folder in a home folder, and fails the job instead. When the Claude step fails, the posting step is skipped and the job shows the Claude step's error. When the Claude step succeeds but its output is missing, is not JSON, or has no review text, the posting step fails the job without posting and says which.
- It posts each review as `claude[bot]` through the Claude GitHub App, not as `claude-pr-gh[bot]`. That keeps the App's private key in the Keychain, off GitHub.

This is a fallback: Claude also reviews PRs Claude wrote here, which prbot does only as a stand-in for Codex.

To install it, run this from your own shell, not an agent's:

1. Install the Claude GitHub App on the repos: <https://github.com/apps/claude/installations/new>.
2. Run `claude setup-token` and keep the token.
3. Run `integrations/github-actions/install-backup-review.sh`. It asks for the token once, without echo, sets the `CLAUDE_CODE_OAUTH_TOKEN` secret on each repo, and opens a PR on each one that adds `.github/workflows/backup-review.yml`, labeled `review:codex`. Pass `owner/repo` arguments to pick the repos; by default it covers the six repos the worker bots code in.
4. Merge the PRs, then run **Backup review** once from each repo's Actions tab.

The workflow pins each action to a full commit SHA, with the release as a comment (`actions/checkout@<sha> # v7.0.1`), because a moved tag would change every installed copy at once. A test fails if a `uses:` line in `backup-review.yml` is not pinned this way. To move to a newer release:

1. Look up the commit of the release tag: `gh api repos/actions/checkout/commits/v7.0.1 --jq .sha`. This also works for annotated tags such as `anthropics/claude-code-action`'s.
2. Read the release notes and the diff from the pinned commit, then put the new SHA and version comment in `backup-review.yml` and open a PR here.
3. After it merges, run `install-backup-review.sh` again. For each repo whose copy differs it opens a PR that updates `.github/workflows/backup-review.yml`; repos already up to date are skipped.

The installed copies live in `kennylhilljr/openclaw-ecc-orchestrator`, `kennylhilljr/issue-worker-bots`, `kennylhilljr/pr-review-bots`, `kennylhilljr/research-mcp`, `kennylhilljr/ecc-customization` and `kennylhilljr/agent-control-plane-infra`. Each change to `backup-review.yml` needs that rollout to reach them, including this repo's own `.github/workflows/backup-review.yml`.

## Make agents use the bots

### The `cross-review` skill

`skills/cross-review/SKILL.md` tells Claude Code and Codex how to review a PR, when to ask you, how to post replies through their own bot, and how to commit as themselves. Both agents read the same file through symlinks:

```bash
ln -s ~/Documents/GitHub/pr-review-bots/skills/cross-review ~/.claude/skills/cross-review
```

```bash
ln -s ~/Documents/GitHub/pr-review-bots/skills/cross-review ~/.codex/skills/cross-review
```

### Claude Code

Add a PreToolUse hook to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|mcp__.*",
        "hooks": [
          {
            "type": "command",
            "command": "f=\"$HOME/Documents/GitHub/pr-review-bots/integrations/claude-code/guard_gh_identity.py\"; [ ! -f \"$f\" ] || python3 \"$f\"",
            "timeout": 10
          }
        ]
      }
    ]
  }
}
```

The hook denies PR and issue feedback that would post under your account, and GitHub MCP tools that create reviews or comments. For Bash it works from a safe list. A command whose text names `gh`, `git` or `prbot` (in any letter case) runs only when every simple command in it is on the list: `gh` reads (`pr view`, `pr diff`, `pr list`, `pr checks`, `issue view`, `issue list`, `search`, `run view` and similar, and `gh api` GET calls with no `-f`, `-F`, `--field`, `--raw-field` or `--input` and no method but GET), `git` reads (`status`, `log`, `diff`, `show`, `rev-parse` and the like) and local changes (`add`, `checkout`, `switch`, `fetch`, `worktree`, `branch` and the like), `prbot` itself, simple programs such as `ls`, `cat`, `grep`, `rg`, `head`, `wc` and `jq`, and the test runners (`python3 -m unittest`, `pytest`, `npm test`, `make test`, and `scripts/check.sh` when it is the one at the top of the repository the command runs in). Anything else in such a command is refused: other programs, `if`, `for` and `while` blocks, subshells and `{ ...; }` groups, wrappers such as `env`, `sudo`, `nohup` and `xargs`, `VAR=value` prefixes other than pager and locale settings (a pager, `GH_PAGER`, `PAGER` or `GIT_PAGER`, may only be `cat` or empty, because its value runs as a command), and output redirection to a file (`2>&1` and `>/dev/null` are fine). The hook also reads its own environment, which the agent's shell inherits. If `GH_PAGER`, `PAGER` or `GIT_PAGER` is set to anything other than `cat` or empty there, every command that names `gh`, `git` or `prbot` is refused; start Claude Code with that variable set to `cat` or empty (for example `PAGER=cat claude`), or unset it. With a non-empty `CDPATH`, bash may resolve a relative `cd` or `pushd` target through it, so after a target such as `cd docs` the hook no longer knows the directory, and a later `git commit`, `git push` or `scripts/check.sh` in the same command is refused. Absolute paths, `.`, `..` and targets that start with `./` or `../` are still followed. A `cd` or `pushd` with a `--` argument (`cd -- -repo`) also leaves the directory unknown, so a later `git commit`, `git push` or `scripts/check.sh` in the same command is refused. `bash -c`, `sh -c`, `zsh -c` and `eval` with literal text are read like the outer command. Some shell forms are refused even in commands that never name gh: a program name only known at run time (`$x`, `${x}h`, `$'\x67h'`, a glob), `eval` or `sh -c` of text only known at run time, a shell reading commands from stdin (`base64 -d | sh`), `xargs -I` and `env -S`. Text the guard's lexer can't read is refused when it names gh, git or prbot or uses `$`, backticks, `eval` or a shell. Writes that are not feedback (`gh pr create`, `gh issue create`, `gh pr merge` and `gh pr edit`) stay on your account, and so does a plain comment that is an `@codex` trigger (see `DESIGN.md`); a `gh pr review` never is, whatever its body. `git commit`, `push`, `merge`, `pull`, `rebase`, `cherry-pick`, `revert` and `am` in a repository owned by the bots' owner, or a push to one, are denied with the matching `prbot git claude -- ...` command; other people's repositories pass through. Every other denial lists why and, for a gh call, gives the `prbot gh claude -- ...` command to run instead. Every command, whether or not it names gh, is also checked for a direct call to GitHub's API (`api.github.com`, `uploads.github.com`, GHE.com tenants, `/api/v3` and GitHub `/api/graphql`): once the command names the API anywhere (a `URL=` set earlier in it counts), a `curl`, `wget`, `http` or `xh` call that may send something (`-X POST`, `-d`, `-dbody=x`, `--data`, `--json`, `--post-data`, an HTTPie item such as `event=APPROVE`, an option only known at run time) is refused, as is `python3`, `node` or another interpreter, and a file written or a script run with text that sends something; a plain `curl` GET passes. The denial points to `prbot gh claude -- api ...`. A program that assembles the gh command or the API URL itself (a script file written in an earlier command, `python3 -c` with string pieces) is out of reach: the guard prevents mistakes, it is not a security boundary and not a sandbox. If the file is missing, the hook does nothing, so it can never block every tool call; keep the path current if you move the folder.

### Codex CLI

Start Codex through the launcher, which puts a `gh` shim first on PATH:

```bash
~/Documents/GitHub/pr-review-bots/integrations/codex/codex-as-bot
```

Feedback writes go through `prbot gh codex`. Other `gh` calls reach the real `gh` only when they are on the shim's safe list: a built-in gh command and, for a command group such as `pr` or `repo`, a subcommand listed for it in `GH_SAFE_SUBCOMMANDS` in `prbot` (the reads the bots use, `pr create`, `pr merge`, `pr edit`, `pr checkout`, `issue create`, `repo clone` and the like). Everything else is refused with exit 4 and a one-line reason: gh aliases (yours and the default `co`; use `gh pr checkout`), extensions, a subcommand alias such as `gh pr human-review`, `gh alias set`, `gh alias import`, `gh extension exec`, `gh config set`, `gh auth token`, `gh browse`, `--web` (`-w` too, alone or in a cluster such as `-dw`; for `gh run list` write `--workflow`) and a flag before the command (`gh --help human-review`). Real gh expands aliases from its config.yml, so `gh alias set human-review 'pr review'` would otherwise let a Codex session approve a PR as you. Run those from your own terminal.

## CLI reference

| Command | What it does | Exit codes |
| --- | --- | --- |
| `prbot register <bot> [--org ORG] [--spec FILE]` | Creates the App from `bots/<bot>.json`, or from a spec in another repo, and stores its key. A spec can set its own `permissions`. | 0, or 2 on error |
| `prbot import-key <bot> <pem> [<app_id> <owner>]` | Stores or rotates a private key. | 0, or 2 |
| `prbot install-url <bot>` | Prints the page that installs the App. | 0, or 2 |
| `prbot whoami <bot>` | Shows the App and where it is installed. | 0, or 2 |
| `prbot gh <bot> [-R owner/repo] -- <gh args>` | Runs `gh` with a one-repo App token. | `gh`'s own code, or 2 |
| `prbot git <bot> [-R owner/repo] -- <git args>` | Runs `git` as the bot; push gets a one-repo contents-write token, fetch and pull a contents-read one; with a token git uses only https and runs no hooks, filters or other configured programs. | `git`'s own code, or 2 |
| `prbot review <pr> [-R owner/repo] [--reviewer claude\|codex\|both] [--dry-run\|--route-only]` | Routes, runs and posts a cross-review, or a stand-in review while the chosen agent is off. | 0, 2 on error or when both agents are off, 3 when the author is unclear |
| `prbot watch [--dry-run] [--limit N] [--baseline] [--from-queue DIR]` | One pass of automatic reviews over open PRs, or over the PRs named in the event files in `DIR`. | 0, or 2 on error, or after a run in which a review or PR read failed, a repository could not be listed or a bot's installation lookup failed |
| `prbot classify -- <gh args>` | Used by the hook and shim. Prints write or read on stdout. | 0 if the call posts PR feedback, 1 if it does not (other writes included), 4 when it can't decide (for example an unreadable config) or the call is off the shim's gh safe list (an alias, an extension, `gh alias set`, `gh extension exec`) |

`<bot>` is `claude` or `codex`. `<pr>` is a number or a PR URL.

## Repository layout

| Path | Contents |
| --- | --- |
| `prbot` | The CLI. Standard library only. |
| `bots/` | App name, description and logo path for each bot. |
| `logos/` | Bot logos: SVG sources and 512 px PNGs for GitHub. |
| `integrations/claude-code/` | The PreToolUse guard hook. |
| `integrations/codex/` | The `gh` shim and the `codex-as-bot` launcher. |
| `integrations/github-actions/` | The backup review workflow and its installer. |
| `integrations/launchd/` | Plists for the event queue job and the hourly backstop, plus the older hourly installer. |
| `skills/cross-review/` | The PR review skill shared by Claude Code and Codex. |
| `AGENTS.md`, `CLAUDE.md` | Instructions for agents working on this repository. |
| `.claude/settings.json`, `.claude/hooks/check_edit.py` | Project Claude Code hooks: block key files, run the tests after code edits, flag dashes in docs. |
| `.claude/skills/` | Links to the shared catalog skills, checked by the `links` check. |
| `.agents/skills/shared`, `.gitmodules` | The `skills-catalog` submodule that those links point into. |
| `.github/workflows/` | `ci.yml` runs `scripts/check.sh` on Python 3.9 and 3.13; `backup-review.yml` is this repo's installed copy of the backup review. |
| `tests/` | Unit tests, including fixtures shaped like real PRs. `test_stand_in.py` covers stand-in reviews. |
| `scripts/check.sh` | Every check a PR must pass: tests, Python and shell syntax, writing, secrets, plists and skill links. |
| [`docs/ci.md`](docs/ci.md) | What `scripts/check.sh` checks, and the CI workflow that runs it on every PR. |
| `docs/assets/` | The README header (SVG source and WebP). |
| [`DESIGN.md`](DESIGN.md) | Why it works this way. |
| [`LICENSE`](LICENSE) | MIT licence. |

## Configuration

Settings are names only here; never put values in the repository.

`~/.config/prbot/config.json` holds the non-secret App settings (App id, slug, owner for each bot) and three optional keys: `codex_triggers_as_bot` (boolean), `watch_skip_authors` (list of logins) and `agents_off` (agent to ISO 8601 time, see [When a reviewer is off or out of usage](#when-a-reviewer-is-off-or-out-of-usage)). Environment variables prbot reads:

| Variable | Effect |
| --- | --- |
| `PRBOT_CONFIG_DIR` | Moves the config folder from `~/.config/prbot`. |
| `PRBOT_KEY_STORE` | Set to `file` to use a key file instead of the macOS Keychain. |
| `PRBOT_REVIEW_TIMEOUT` | Seconds one review may run. Default 900. |
| `PRBOT_QUEUE_DIR` | Where the hourly pass moves deferred events back to. Default `~/.local/state/github-events/prbot`. |
| `PRBOT_OPENCLAW_RUNTIME`, `PRBOT_OPENCLAW_EVENTS` | Where prbot finds the OpenClaw runtime and its event file, for `attention.required` events. |

## Security boundaries

- App private keys live in macOS Keychain, base64-encoded under service `prbot`. prbot hands the key to `security` on stdin, not in argv, and signs App tokens by piping the key to `openssl`, so the key is never in a process list or a temp file. When the Keychain has no item and a `<bot>.pem` file is used instead, prbot warns, and it warns again when that file can be read by the group or by everyone. Non-secret settings (App id, slug, owner) live in `~/.config/prbot/config.json`. Never commit either; `*.pem` is ignored.
- Bot tokens last one hour, cover a single repository, and exist only in the environment of one `gh` process. prbot never prints or saves them, and it clears `GITHUB_TOKEN` before calling `gh` so a personal token cannot leak into a bot post.
- Each App asks for the least it needs: read and write on pull requests and issues, read on contents and metadata. No webhooks.
- Reviewing agents run read-only and can read only the repo checkout (or an empty temp folder when prbot runs outside one): Claude with only Read, Grep, Glob and Agent, no MCP servers, no settings files and deny rules for `~/.config`, `~/.ssh` and other key folders; Codex with a permission profile that reads the working folder and the system folders its tools need, and writes nothing. Each may start subagents (Claude's Agent tool, Codex's `multi_agent_v2`) to check things in parallel; a subagent gets the same tools and limits as its parent and runs inside the same timeout. They return text; only prbot posts.
- A PR's diff and AGENTS.md come from its author, so a planted instruction could ask the reviewer to quote a local file. Besides the read limits, prbot scans every review before posting for private key blocks, GitHub tokens, paths into private home folders and home folder paths; on a hit it posts nothing and fails that review.
- Plain comments that are `@codex` triggers (the body starts with `@codex`, alone or followed by whitespace) stay on your account by default, because the Codex Cloud connector may ignore other bots. Set `"codex_triggers_as_bot": true` in `~/.config/prbot/config.json` once you've confirmed it responds to `claude-pr-gh`.

## Troubleshooting

### `prbot: bot 'codex' is not registered`

Run `prbot register codex`. If the App already exists on GitHub, use `prbot import-key` with a key generated on its settings page instead.

### `GitHub GET /repos/.../installation failed: HTTP 404`

The App is not installed on that repository. Open the link from `prbot install-url <bot>` and add the repository.

### `codex review failed (exit 1)` with a usage-limit message

Your Codex account is out of quota. When the message names a reset time, prbot turns Codex off until then and Claude stands in; see [When a reviewer is off or out of usage](#when-a-reviewer-is-off-or-out-of-usage). If Claude is off too, or the message has no reset time, wait and rerun. To plan ahead, set `agents_off` in the config.

### `gh` reads fail with 401, 403 or 404 inside an agent session

A `GITHUB_TOKEN` in the environment overrides your `gh` login. A fine-grained token that doesn't cover the repository causes this. Remove it from the agent's settings so `gh` uses your normal login, and check with:

```bash
gh auth status
```

### The guard blocks something you meant to post as yourself

Post it from your own terminal; the hook only applies inside Claude Code.

### `prbot guard failed`

While the guard is broken, the Claude Code hook refuses any Bash command containing `gh`, `prbot` or `git`, reads included, and any command it can't prove stays away from them: anything with `$`, a backtick or parentheses, any output redirection to a file (`> file`, `>> file`; `2>&1` and `> /dev/null` still pass), and anything that starts a program other than simple ones such as `ls`, `cat`, `grep`, `head` or `wc` (so `sh`, `env`, `make` and scripts are refused too). Claude can still fix the config with its file tools. The denial names the error type (ConfigError, ImportError, OSError and so on) and its message; for a ConfigError that says the file is not valid JSON, run `python3 -m json.tool ~/.config/prbot/config.json` to find the problem; for any other ConfigError, follow its message about the field or type. Then fix or remove the file. Separately, `prbot classify` exits 4 with its own one-line message when it can't decide, and the Codex shim then refuses the call and shows that message. Every other prbot command exits 2 with a one-line message naming the config path when `config.json` is not valid JSON, is not UTF-8 text, is not a JSON object, has a `claude` or `codex` entry without a string `owner`, is a dangling symlink or sits in a config directory that is one, or can't be read (it is a directory, say, or its permissions block reading), for example `prbot: /Users/you/.config/prbot/config.json: cannot read (PermissionError: permission denied; check the file's mode and owner); fix or remove it`. A queue run prints the same line, exits 2 and leaves every file in the queue until the config is fixed.

## Contributing

Run `scripts/check.sh` before opening a PR. It runs seven checks in an isolated temp folder: `tests`, `python` and `shell` syntax, `writing` (no em or en dashes in Markdown or `prbot`), `secrets`, `plists` and `links` (the shared skill links). The `links` check needs the submodule, so clone with `--recurse-submodules`. [`docs/ci.md`](docs/ci.md) lists every check and has the CI workflow that runs the same script on GitHub.

```bash
scripts/check.sh
```

To run one check, name it:

```bash
scripts/check.sh --check writing
```

Run the tests before every change and add a regression test for every bug found; `tests/test_prbot.py` has examples built from real PR data. Keep `prbot` to the standard library. Agents commit and push with `prbot git <bot> -- commit` and `-- push`, so GitHub attributes the work to `claude-pr-gh[bot]` or `codex-pr-gh[bot]` rather than to you.

## Licence

MIT, copyright 2026 kennylhilljr. See [`LICENSE`](LICENSE).
