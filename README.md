# git-ferret

[![GitHub release](https://img.shields.io/github/v/release/fran2889/git-ferret)](https://github.com/fran2889/git-ferret/releases)
[![PyPI](https://img.shields.io/pypi/v/git-ferret?label=PyPI)](https://pypi.org/project/git-ferret/)
[![CI](https://img.shields.io/github/actions/workflow/status/fran2889/git-ferret/ci.yml?branch=main&label=CI)](https://github.com/fran2889/git-ferret/actions/workflows/ci.yml)
[![Nightly](https://img.shields.io/github/actions/workflow/status/fran2889/git-ferret/nightly.yml?label=Nightly)](https://github.com/fran2889/git-ferret/actions/workflows/nightly.yml)
[![License: GPLv3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)

Read-only reporting tool for auditing many local git repositories.

Keep twenty or thirty repositories in one directory and the state rots quietly:
branches pushed long ago and forgotten, upstream branches deleted server-side,
work abandoned on a branch from four months back. Nothing surfaces it. Auditing
repo by repo is too slow to do regularly.

git-ferret answers *what is lying around, and what is safe to remove?* and never
removes anything itself. You delete; it reports and explains. The only write is
an explicit `local --update`, which fast-forwards clean worktrees and clean
unchecked-out branches that are behind their upstream. Without that flag, every
command is read-only.

```console
$ git-ferret merged ~/src
```

______________________________________________________________________

## Table of Contents

- [Installation](#installation)
- [Features](#features)
- [Usage](#usage)
- [Reading the Report](#reading-the-report)
- [How It Decides](#how-it-decides)
- [Configuration](#configuration)
- [Using It Regularly](#using-it-regularly)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [Licence](#licence)

______________________________________________________________________

## Installation

git-ferret needs `git` 2.38 or newer. Python 3.14 or newer is required, and
[uv](https://docs.astral.sh/uv/) installs it for you if you do not have it. The
git floor is `merge-tree --write-tree`, which the `merged` analysis uses; older
git cannot answer the question that command exists to ask.

Install uv first, then choose one of the routes below.

### Run Without Installing

`uvx` runs the command straight from the GitHub repository, using uv's cache. It
leaves no environment behind and puts nothing on your `PATH`:

```console
$ uvx --from git+https://github.com/fran2889/git-ferret git-ferret --version
$ uvx --from git+https://github.com/fran2889/git-ferret git-ferret merged ~/src
```

The first run clones and builds the package; later runs reuse the cache. Add
`--refresh` to bypass the cache and pick up a newer commit.

### Install From PyPI

Install the latest published release from
[PyPI](https://pypi.org/project/git-ferret/):

```console
$ uv tool install git-ferret
$ git-ferret --version
```

Update to the latest published release:

```console
$ uv tool upgrade git-ferret
```

Remove it with `uv tool uninstall git-ferret`.

### Install From GitHub

```console
$ uv tool install git+https://github.com/fran2889/git-ferret
$ git-ferret --version
```

`uv tool install` puts `git-ferret` on your `PATH` in its own environment, so
there is no virtual environment to activate. If the shell cannot find the
command, run `uv tool update-shell` and open a new terminal.

Update to the latest commit:

```console
$ uv tool install --reinstall git+https://github.com/fran2889/git-ferret
```

Remove it:

```console
$ uv tool uninstall git-ferret
```

### From a Checkout

Clone the repository when you want to read the code or run an unreleased change:

```console
$ git clone https://github.com/fran2889/git-ferret
$ cd git-ferret
$ uv sync --locked
$ uv run git-ferret --help
```

`uv sync --locked` installs the runtime dependencies and the package from the
committed lockfile, and fails if `uv.lock` no longer matches `pyproject.toml`.
Add `--all-extras` for the tools behind `make check`.

To put the checkout's command on your `PATH`, with edits taking effect
immediately:

```console
$ uv tool install --editable .
```

### Check Your Install

If you installed with `uv tool install`, run:

```console
$ git-ferret --version
git-ferret 0.1.0
$ git-ferret local ~/src --no-fetch | head
```

From a checkout, use `uv run git-ferret ...`; with `uvx`, use the
`uvx --from git+https://github.com/fran2889/git-ferret git-ferret ...` prefix.

A run over a directory of real repositories prints a report and exits 0.

______________________________________________________________________

## Features

- **Read-only by default**: the only write is an explicit `local --update`, and
  it only fast-forwards clean worktrees and clean unchecked-out branches that
  are behind their upstream. There is no code path that deletes, stashes,
  commits, resets, or rewrites anything.
- **Sees squash merges**: `merged` performs a real three-way merge in memory
  instead of asking whether a branch is an ancestor of main.
- **Deletion candidates you can trust**: a branch is `[SAFE TO DELETE]` only
  when it is merged and no local branch of the same name has unpushed commits.
- **Everything in one scan**: branches, uncommitted changes, detached HEADs,
  stashes, and IntelliJ shelves across every repository under a directory.
- **Filter remote branches**: by author or by branch name, repeatable or
  comma-separated, so a ticket number finds every branch for that ticket.
- **Fresh refs by default**: every command fetches first; a failed fetch is
  reported and labelled rather than fatal.
- **Markdown output**: prints cleanly in a terminal and stays valid markdown
  when redirected. Emoji are decorative; the bracketed marker carries the
  meaning.
- **Script friendly**: `--quiet` hides clean repositories, and findings never
  change the exit code.

______________________________________________________________________

## Usage

Every command takes an optional directory, defaulting to `.`.

| Question                                   | Command                   |
| ------------------------------------------ | ------------------------- |
| What am I sitting on?                      | `git-ferret local ~/src`  |
| Which remote branches can go?              | `git-ferret remote ~/src` |
| Which remote branches are already in main? | `git-ferret merged ~/src` |

### `local`: What Am I Sitting On?

Branches checked out locally, plus worktree state: uncommitted changes, detached
HEADs, stashes, IntelliJ shelves.

```console
$ git-ferret local ~/src
```

```markdown
## api-server
fetched 2026-10-16 09:41:02 · base: origin/main

- ⏫ `feat/new-auth` [NOT PUSHED] 1 commits ahead · last commit 4 months ago
- 🟢 `feature/done` [OK] last commit 2 weeks ago
- 🔌 `api-server` [UNREACHABLE] fetch failed for origin
- 📦 `api-server` [STASH] stash@{0}: On main: refactor storage layer
- 📚 `main` [SHELF] IntelliJ shelf "refactor-storage", modified 2026-10-14 18:30, contents not inspected
```

IntelliJ shelves are listed with their name and modification time, and the
finding says the contents were not inspected. The reference is the worktree's
checked-out branch, or the worktree path when HEAD is detached. IntelliJ's
auto-generated `Uncommitted_changes_before_*` shelf directories are churn rather
than parked work, so they are skipped.

`--update` fast-forwards clean worktrees and clean unchecked-out branches that
are behind their upstream, and reports what it did:

```markdown
## fast-forwarded

- api-server: `feat/new-auth` fast-forwarded
- web-app: `main` fast-forwarded
```

Only what was updated. A worktree or branch that was left alone is not an
update, so it does not appear here: its state is already reported in that
repository's own section, where `[DIRTY]`, `[DETACHED]`,
`[NOT PUSHED] no upstream configured` and `[DIVERGED]` sit among the other
findings. Nothing is lost by not repeating it, and the block stays the short
record of what this run wrote.

A worktree with uncommitted changes is skipped rather than updated. Git would in
fact allow that when the incoming changes touch different files, as it refuses
only when they would overwrite your edits, but skipping keeps this tool from
moving a working tree that has unsaved work.

A branch that no worktree has checked out has no working tree to protect. When
it is behind its upstream, the branch ref is moved by compare-and-swap from its
own tip: `git update-ref` only succeeds if the branch still points where it did
when it was read, so a branch that moved in the meantime is refused rather than
forced. An ahead or diverged branch is left alone and reported as before.

A repository with a rebase, `git am`, or bisect in progress is skipped by the
ref-only pass: those operations detach HEAD, so the branch they are working on
would otherwise look unchecked-out.

### `remote`: Which Remote Branches Can Go?

Remote branches, filtered by author or by name. Useful well beyond "my
branches": filter by a ticket number and you get every branch for that ticket,
whoever wrote it.

```console
$ git-ferret remote ~/src --author you@example.com
$ git-ferret remote ~/src --branch ABC-123
```

For `remote` and `merged`, repeat `--branch` or separate patterns with commas:

```console
$ git-ferret remote ~/src --branch ABC-123 --branch DEF-456
$ git-ferret merged ~/src --branch "ABC-123,DEF-456"
```

A branch matches any pattern, and the author filter still applies. Blank
patterns are ignored; if all patterns are blank, no branch-name filter is
applied. `--author` and `--branch` match case-insensitively. Whitelist patterns
are configured separately and remain case-sensitive.

### `merged`: Which Remote Branches Are Already in Main?

Remote branches whose changes are fully present in the base branch, marked as
deletion candidates or not.

```console
$ git-ferret merged ~/src
```

```markdown
## web-app
fetched 2026-10-16 09:41:05 · base: origin/main

- 🚧 `origin/feat/new-auth` [NOT MERGED] not merged
- 🪣 `origin/fix/typo` [SAFE TO DELETE] merged into origin/main, no unpushed local changes
```

`[SAFE TO DELETE]` is the answer this command exists to give, in the marker
rather than in a line of prose you have to read. A branch that is merged but
must be kept comes out as `[UNSAFE TO DELETE]`, never as `[OK]`.

### Options and Arguments

| Option / argument                           | Commands                    | Meaning                                                                                             |
| ------------------------------------------- | --------------------------- | --------------------------------------------------------------------------------------------------- |
| `PATH`                                      | `local`, `remote`, `merged` | Directory to scan recursively. Defaults to `.`.                                                     |
| `--no-fetch`                                | `local`, `remote`, `merged` | Skip `git fetch --all --prune` and read the existing refs.                                          |
| `--quiet`, `-q`                             | `local`, `remote`, `merged` | Hide clean repositories; `merged` also hides unmerged branches.                                     |
| `--update`                                  | `local`                     | Fast-forward clean worktrees and unchecked-out branches behind their upstream. The only write path. |
| `--author SUBSTR`                           | `remote`, `merged`          | Substring of `Name <email>`. Repeatable, or comma-separated.                                        |
| `--branch SUBSTR`                           | `remote`, `merged`          | Substring of the branch name. Repeatable, or comma-separated.                                       |
| `--help`                                    | every command               | Show help and exit 0.                                                                               |
| `--version`                                 | top level                   | Show the installed version and exit 0. Use `git-ferret --version`, not after a subcommand.          |
| `--install-completion`, `--show-completion` | top level                   | Install or print shell completion for the command.                                                  |

`local` does not accept `--author` or `--branch`: they describe remote branches,
and local worktree state has no equivalent.

______________________________________________________________________

## Reading the Report

Output is markdown. It prints nicely in a terminal and stays valid markdown when
redirected:

```console
$ git-ferret local ~/src > report.md
```

No ANSI escapes and no tables ever reach the file. Emoji are decorative only:
the bracketed marker always carries the meaning on its own, so a terminal
without an emoji font loses nothing. Git output is decoded as UTF-8 regardless
of the console code page, and the report is written as UTF-8 too, so redirecting
it is lossless.

| Marker               | Meaning                                                                        |
| -------------------- | ------------------------------------------------------------------------------ |
| `[OK]`               | Nothing to see, or clean                                                       |
| `[NOT PUSHED]`       | Commits here that are not on the upstream                                      |
| `[NOT MERGED]`       | Changes not yet in the base branch                                             |
| `[DIVERGED]`         | Has both unpushed commits *and* missing upstream commits                       |
| `[UPSTREAM DELETED]` | The upstream branch no longer exists on the remote                             |
| `[CONFLICTS]`        | Cannot be applied to the base branch cleanly                                   |
| `[UNKNOWN]`          | Cannot be determined: shallow clone, unrelated histories                       |
| `[DIRTY]`            | Uncommitted changes in this worktree                                           |
| `[DETACHED]`         | Worktree HEAD is detached                                                      |
| `[STASH]`            | Stashed work, with its message                                                 |
| `[SHELF]`            | IntelliJ shelf directories, with name and modification time                    |
| `[UNREACHABLE]`      | No remote configured, or the fetch failed                                      |
| `[SAFE TO DELETE]`   | Merged into the base branch, nothing local depends on it: a deletion candidate |
| `[UNSAFE TO DELETE]` | Merged, but a same-named local branch has unpushed work: keep it               |
| `[NO BASE]`          | No `main` or `master`; nothing to compare branches against                     |

`[UNKNOWN]` is deliberately distinct from `[CONFLICTS]`. A shallow clone may not
have the merge base locally, and reporting that as a conflict would invent a
problem you do not have.

Repository headings are relative to the directory you scanned, so the root you
typed is not repeated above every one of them. A repository that *is* the root
you scanned is named `.`. The line under a heading belongs to it, which is where
that repository's refs came from, and repositories are separated from each other
by a blank line.

______________________________________________________________________

## How It Decides

### Merged Is a Behavioural Test

Most tools answer "is this branch merged?" with `git branch --merged`, which
only asks whether the branch is an *ancestor* of main. That is wrong in a way
that matters here:

- A **squash-merged** branch is not an ancestor. `git branch --merged` says "not
  merged" for a branch whose changes are sitting in main right now.
- A branch merged and later **reverted** stays an ancestor, so it reads as
  "merged" when its changes are gone.

git-ferret instead asks the behavioural question: *would applying this branch
change anything?* by performing a real three-way merge in memory and comparing
the result to the base tree:

```console
$ git merge-tree --write-tree origin/main origin/fix/typo
```

Nothing is checked out, no index or ref is touched, and squash-merged branches
are recognised. This check builds on `git merge-tree`; `git cherry` uses
patch-ids, which is a different test.

**Known limitation:** a branch that was merged and then reverted still reports
as merged. Reverting does not remove ancestry, so the merge genuinely is a
no-op. Every safe-to-delete line states its reason so you can judge it.

### Safe to Delete Has Two Conditions

A branch is only marked `[SAFE TO DELETE]` when **both** hold:

1. its changes are already in the base branch, **and**
2. no local branch of the same name has unpushed commits.

The second condition is the one that saves you. A remote branch tells you
nothing about work sitting in a local branch of the same name, so a branch that
fails it is reported as `[UNSAFE TO DELETE]` rather than quietly dropped or,
worse, marked `[OK]`:

```markdown
- 🚫 `origin/fix/typo` [UNSAFE TO DELETE] merged into origin/main, but local 'fix/typo' has unpushed changes
```

`local` reports the same branch as `[NOT PUSHED]`, so the problem is visible
from both directions.

### Fresh Refs, Labelled Stale

Conclusions drawn from old refs are the main way a tool like this could quietly
mislead you, so every repository carries the time of its last successful fetch:

```markdown
## api-server
fetched 2026-10-16 09:41:02 · base: origin/main
```

A local-only repository shows `never fetched` if it has neither a fetch record
nor remote-tracking refs. If you remove a remote after fetching, later scans
still show the recorded fetch time.

When any repository was read without a successful fetch this run, a warning
appears once at the end of the report. It is a footer rather than a header
because repositories are fetched one at a time as their analysis starts, so the
count is not known until the last one has been read. A repository with no remote
is not counted as stale: there is nothing it could have refreshed, and its own
`[UNREACHABLE]` line already says so. It still counts toward the total, so
`1 of 2` means one stale repository among the two examined.

The base branch is always `origin/main` (or `origin/master`) when that exists,
not your local copy. A local `main` forty commits behind would report live
branches as unmerged and send you deleting live work. When no remote ref exists
it falls back to the local one, and says so, which is a weaker claim, and the
output treats it as one.

All three commands fetch (`git fetch --all --prune`) before analysing when at
least one remote participates, so the refs they read are current. A failed fetch
is never fatal: the repository is still analysed and the failure is reported. A
`git` that cannot be executed is not a fetch failure: the run stops before
reading any repository and exits 2.

Once you have a fresh set of refs, repeat runs are cheap and touch no network:

```console
$ git-ferret merged ~/src --no-fetch
```

______________________________________________________________________

## Configuration

`~/.git-ferret.toml`, optional:

```toml
# One identity, or several. They combine with OR: "all of my addresses".
author = ["you@example.com", "personal@gmail.com"]

[whitelist]
# Glob patterns. Suppresses "this branch exists and is fine" for local scans,
# and ignores the branch entirely for remote scans.
patterns = [
  "release/*",
  "user/feature-*",
]
```

A branch matching the whitelist is hidden from `local` **only when it is
clean**, so a whitelisted branch with unpushed commits or a dirty worktree still
shows up. For `remote` and `merged` it is ignored outright.

A file that cannot be parsed, or whose values have the wrong shape, is reported
as a usage error naming the file rather than as a traceback.

Identity resolves in this order, first match wins:

1. `--author` on the command line (repeatable, or comma-separated)
2. `author` in this file
3. `git config user.name` / `user.email`, read per repository

______________________________________________________________________

## Using It Regularly

Findings alone never change the exit code, so a weekly cron job can alert on
*new* findings by diffing two reports rather than on exit status.

`--quiet` suppresses the section for any repository with no visible findings.
For `merged` it also hides `[NOT MERGED]`, `[CONFLICTS]`, and `[UNKNOWN]`
branches, so only deletion candidates and merged-but-unsafe branches remain.
`[NO BASE]` and `[UNREACHABLE]` always print. The stale warning and a non-empty
`## fast-forwarded` block still print; a quiet run with nothing left to say
prints nothing, which is easy to test for in a script.

| Exit code | Meaning                                                                                                                  |
| --------- | ------------------------------------------------------------------------------------------------------------------------ |
| `0`       | The run completed. Findings do **not** change this.                                                                      |
| `1`       | Usage error: unknown command or flag, a path that is not a directory, or an unusable config file.                        |
| `2`       | The run could not start or finish: `git` could not be run, or an unexpected error stopped it before the report finished. |

A repository that cannot be read is reported and skipped, not fatal.

```console
$ git-ferret local ~/src --no-fetch > ~/reports/$(date +%F).md
$ diff ~/reports/yesterday.md ~/reports/today.md
```

______________________________________________________________________

## Troubleshooting

Most problems are in the install or the fetch, not the scan. If a report looks
wrong, read the `fetched ...` line on the repository first: when a repository
was read without a successful fetch, the report says so, and a warning appears
once at the end of the report.

**`git-ferret` is not found**

`uv tool install` puts the command in a tool directory that may not be on your
`PATH` yet.

1. Run `uv tool update-shell` and open a new terminal.
2. Check the tool is installed with `uv tool list`.
3. Run `uv tool install --reinstall git+https://github.com/fran2889/git-ferret`
   if the entry is missing.

**The install broke after a Python upgrade**

A tool environment records the interpreter that created it, so removing or
upgrading that Python makes the command fail. Reinstall it:

```console
$ uv tool install --reinstall git+https://github.com/fran2889/git-ferret
```

For a checkout, rebuild the environment:

```console
$ rm -rf .venv
$ uv sync --locked
```

**`git` cannot be run**

git-ferret checks that `git` can be executed before it walks the tree. If it
cannot, the run prints one line and exits 2 instead of producing a report it
cannot trust.

1. Run `git --version`.
2. Check the binary is on `PATH`.

**The fetch failed**

The repository is still analysed, marked `[UNREACHABLE]`, and the run is
labelled stale.

1. Check `git -C <repo> remote -v`.
2. Retry with `git -C <repo> fetch --all --prune`.
3. Use `--no-fetch` deliberately if the remote is unavailable.

**The clone is shallow**

A shallow clone may not have the merge base locally, so the merge test reports
`[UNKNOWN]` rather than inventing a conflict. Deepen it with
`git -C <repo> fetch --unshallow`.

**There is no base branch**

git-ferret uses `origin/main`, `origin/master`, `main`, or `master`, and does
not guess at anything else. A repository with none of them reports `[NO BASE]`.

1. Inspect what exists with `git -C <repo> branch -a` and
   `git -C <repo> remote show origin`.
2. Create the ref it should compare against, for example
   `git -C <repo> branch main <commit>` for a local `main`, or add the
   `origin/main` remote ref.

**A Windows console cannot render the report**

Git output is decoded as UTF-8, and the report is always written as UTF-8, so a
redirected file keeps every emoji and branch name. A legacy console may still
draw an emoji badly, but the bracketed marker carries the meaning either way.

1. Use Windows Terminal, which handles it.
2. Or run `chcp 65001` to switch a legacy console's code page.

**Still need help?**

Open an issue with the bug report template:
https://github.com/fran2889/git-ferret/issues

Include the output of `git-ferret --version`, `python --version`,
`uv --version`, and `git --version`, the exact command you ran, and the full
report or the error and exit code.

______________________________________________________________________

## Development

git-ferret uses Python 3.14, uv, and GNU make. From a checkout:

```console
$ uv sync --all-extras --locked
$ make hooks
$ uv run --no-sync make check
```

[CONTRIBUTING.md](CONTRIBUTING.md) covers the full setup, the Make targets, the
checked-in git hooks, the testing philosophy, and the pull request process. The
merge gate is defined in `.github/workflows/ci.yml`; `make check-full` runs the
local equivalents of the Linux checks, and CONTRIBUTING.md explains the
workflow. Dependency review, CodeQL, and a nightly macOS and Windows run are
separate checks. Releases are cut by release-please from Conventional Commits;
the [publishing runbook](docs/PYPI_PUBLISHING.md) covers the flow, the recovery
procedure for a failed build, and how to publish to PyPI.

______________________________________________________________________

## Licence

GPL-3.0-only. See [LICENSE](LICENSE).
