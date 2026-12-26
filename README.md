# git-ferret

[![GitHub release](https://img.shields.io/github/v/release/fran2889/git-ferret)](https://github.com/fran2889/git-ferret/releases)
[![PyPI](https://img.shields.io/pypi/v/git-ferret?label=PyPI)](https://pypi.org/project/git-ferret/)
[![CI](https://img.shields.io/github/actions/workflow/status/fran2889/git-ferret/ci.yml?branch=main&label=CI)](https://github.com/fran2889/git-ferret/actions/workflows/ci.yml)
[![Nightly](https://img.shields.io/github/actions/workflow/status/fran2889/git-ferret/nightly.yml?label=Nightly)](https://github.com/fran2889/git-ferret/actions/workflows/nightly.yml)
[![License: GPLv3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)

Auditing tool for many local git repositories. It never modifies a branch, the
index, or a worktree unless you pass `local --update`.

Keep twenty or thirty repositories in one directory and the state rots quietly:
branches pushed long ago and forgotten, upstream branches deleted server-side,
work abandoned on a branch from four months back. Nothing surfaces it. Auditing
them one at a time is too slow to do regularly.

git-ferret answers *what is lying around, and what is safe to remove?* and never
removes anything itself. You delete; it reports and explains. An explicit
`local --update` fast-forwards clean worktrees and clean unchecked-out branches
that are behind their upstream. Even without that flag, git itself writes two
kinds of state: by default each command runs `git fetch` (unless `--no-fetch` is
passed or no remote has fetching enabled), which updates remote-tracking refs,
and `merged` runs `git merge-tree --write-tree`, which writes unreachable tree
objects. No branch, index, or worktree is modified without `local --update`.

```console
$ git-ferret merged ~/src
```

______________________________________________________________________

## Table of Contents

- [Installation](#installation)
- [Usage](#usage)
- [Reading the Report](#reading-the-report)
- [How It Decides](#how-it-decides)
- [Configuration](#configuration)
- [Using It Regularly](#using-it-regularly)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [License](#license)

______________________________________________________________________

## Installation

git-ferret needs `git` 2.38 or newer and Python 3.14 or newer.
[uv](https://docs.astral.sh/uv/) installs Python for you if you do not have it.
The git floor is `merge-tree --write-tree`, which `merged` relies on.

Install uv first, then choose a route below.

### Install With uv

Install the latest release from [PyPI](https://pypi.org/project/git-ferret/):

```console
$ uv tool install git-ferret
```

Or install the latest commit from GitHub:

```console
$ uv tool install git+https://github.com/fran2889/git-ferret
```

To run once without installing, use
`uvx --from git+https://github.com/fran2889/git-ferret git-ferret merged ~/src`;
add `--refresh` to bypass the cache.

`uv tool install` puts `git-ferret` on your `PATH` in its own environment, so
there is no virtual environment to activate. If the shell cannot find it, see
Troubleshooting.

Update with `uv tool upgrade git-ferret` for a PyPI install, or
`uv tool install --reinstall git+https://github.com/fran2889/git-ferret` for a
GitHub one. Remove either with `uv tool uninstall git-ferret`.

### From a Checkout

Clone the repository to read the code or run an unreleased change:

```console
$ git clone https://github.com/fran2889/git-ferret
$ cd git-ferret
$ uv sync --locked
$ uv run git-ferret --help
```

`uv sync --locked` installs from the committed lockfile and fails if `uv.lock`
no longer matches `pyproject.toml`. Add `--all-extras` for the tools behind
`make check`. To put the checkout on `PATH`, with edits taking effect
immediately:

```console
$ uv tool install --editable .
```

______________________________________________________________________

## Usage

Every command takes an optional directory, defaulting to `.`.

| Question                                   | Command                   |
| ------------------------------------------ | ------------------------- |
| What am I sitting on?                      | `git-ferret local ~/src`  |
| Which remote branches can go?              | `git-ferret remote ~/src` |
| Which remote branches are already in main? | `git-ferret merged ~/src` |

### `local`: What Am I Sitting On?

Local branches, plus worktree state: uncommitted changes, detached HEADs,
stashes, IntelliJ shelves.

```console
$ git-ferret local ~/src
```

```markdown
## api-server
fetched 2026-10-16 09:41:02 · base: origin/main

- ⏫ `feat/new-auth` [NOT PUSHED] 1 commit ahead · last commit 4 months ago
- 🟢 `feature/done` [OK] last commit 2 weeks ago
- 🔌 `api-server` [UNREACHABLE] fetch failed for origin
- 📦 `api-server` [STASH] stash@{0}: On main: refactor storage layer
- 📚 `main` [SHELF] IntelliJ shelf "refactor-storage", modified 2026-10-14 18:30, contents not inspected
```

IntelliJ shelves are listed with their name and modification time, and the
finding says the contents were not inspected. The reference is the worktree's
checked-out branch, or the worktree path when HEAD is detached. Auto-generated
`Uncommitted_changes_before_*` shelves are skipped.

An upstream that is another local branch (`branch.<name>.remote = .`) is
compared with that local ref. A branch ahead of it is still `[NOT PUSHED]`, but
with local wording such as `2 commits ahead of main`; a deleted local upstream
is `[UPSTREAM DELETED]` as `local upstream main deleted`.

`--update` fast-forwards clean worktrees and clean unchecked-out branches that
are behind their upstream, and reports what it changed or failed to change:

```markdown
## fast-forwarded

- api-server: `feat/new-auth` fast-forwarded
- web-app: `main` fast-forwarded
```

A worktree with uncommitted changes is skipped. A worktree or branch that was
left alone is not repeated here; its state is already in that repository's own
section, among the other findings. A branch whose fast-forward fails is reported
under `## update failed` with a `[FAILED]` marker and the git error, and the
same failure is written to stderr, so a clean worktree that could not be updated
never looks like a no-op. How It Decides covers the safety rules.

### `remote`: Which Remote Branches Can Go?

Remote branches, filtered by author or by name. Filter by a ticket number to get
every branch for that ticket, whoever wrote it.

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
applied. `--author` and `--branch` match case-insensitively.

Narrow either `remote` or `merged` to branches whose last commit is on or after
a date with `--since YYYY-MM-DD`:

```console
$ git-ferret merged ~/src --since 2026-10-16
```

The date is the committer date of the branch's last commit in the machine's
local timezone, and a commit that falls on the given date is included. `--since`
combines with `--author` and `--branch` using AND. Relative forms such as `30d`
are rejected as a usage error.

Every `remote` branch line carries the tip commit's relative age and author, for
example `last commit 2 weeks ago by Fran <fran@z.com>`, so a branch can be
traced back to who to ask.

### `merged`: Which Remote Branches Are Already in Main?

Remote branches whose changes are fully present in the base branch, marked as
deletion candidates or not.

```console
$ git-ferret merged ~/src
```

```markdown
## web-app
fetched 2026-10-16 09:41:05 · base: origin/main

- 🚧 `origin/feat/new-auth` [NOT MERGED] not merged · last commit 4 months ago by Fran \<fran@z.com\>
- 🪣 `origin/fix/typo` [SAFE TO DELETE] merged into origin/main, no unpushed local changes · last commit 2 weeks ago by Fran \<fran@z.com\>
```

Every `merged` branch line, merged or not, shows the last commit's relative age
and author to ask. `[SAFE TO DELETE]` is the answer this command exists to give,
in the marker rather than in a line of prose you have to read. A branch that is
merged but must be kept comes out as `[UNSAFE TO DELETE]`, never as `[OK]`.

### Options and Arguments

| Option / argument | Commands                    | Meaning                                                                                                                                     |
| ----------------- | --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| `PATH`            | `local`, `remote`, `merged` | Directory to scan recursively. Defaults to `.`.                                                                                             |
| `--no-fetch`      | `local`, `remote`, `merged` | Skip `git fetch --all --prune` and read the existing refs.                                                                                  |
| `--quiet`, `-q`   | `local`, `remote`, `merged` | Hide repositories with no findings; `merged` also hides unmerged branches.                                                                  |
| `--update`        | `local`                     | Fast-forward clean worktrees and unchecked-out branches behind their upstream. The only path that modifies branches, indexes, or worktrees. |
| `--author SUBSTR` | `remote`, `merged`          | Substring of `Name <email>`. Repeatable, or comma-separated.                                                                                |
| `--branch SUBSTR` | `remote`, `merged`          | Substring of the branch name. Repeatable, or comma-separated.                                                                               |
| `--since DATE`    | `remote`, `merged`          | Last commit on or after `YYYY-MM-DD` (committer date). Combines with other filters using AND.                                               |
| `--help`          | every command               | Show help and exit 0.                                                                                                                       |
| `--version`       | top level                   | Show the installed version and exit 0.                                                                                                      |

`local` does not accept `--author` or `--branch`: they describe remote branches,
and local worktree state has no equivalent.

Discovery follows symlinked directories, including linked repositories, and
walks each resolved tree once so links cannot loop. A directory it cannot read
is skipped with a warning naming it on stderr, so a partial scan is never
silent.

______________________________________________________________________

## Reading the Report

Output is markdown. It prints nicely in a terminal and stays valid markdown when
redirected:

```console
$ git-ferret local ~/src > report.md
```

No ANSI escapes and no tables ever reach the file. Emoji are decorative only:
the bracketed marker carries the meaning on its own. Git output is decoded as
UTF-8 and the report is written as UTF-8, so redirecting it is lossless.

| Marker               | Meaning                                                                        |
| -------------------- | ------------------------------------------------------------------------------ |
| `[OK]`               | Nothing to see, or clean                                                       |
| `[NOT PUSHED]`       | Commits here that are ahead of the configured upstream                         |
| `[NOT MERGED]`       | Changes not yet in the base branch                                             |
| `[DIVERGED]`         | Has both commits ahead of *and* commits missing from its upstream              |
| `[UPSTREAM DELETED]` | The configured upstream branch no longer exists, locally or on the remote      |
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

______________________________________________________________________

## How It Decides

### Merged Is a Behavioral Test

Most tools answer "is this branch merged?" with `git branch --merged`, which
only asks whether the branch is an *ancestor* of main. That is wrong in a way
that matters here:

- A **squash-merged** branch is not an ancestor. `git branch --merged` says "not
  merged" for a branch whose changes are sitting in main right now.
- A branch merged and later **reverted** stays an ancestor, so it reads as
  "merged" when its changes are gone.

git-ferret instead asks the behavioral question: *would applying this branch
change anything?* by performing a real three-way merge in memory and comparing
the result to the base tree:

```console
$ git merge-tree --write-tree origin/main origin/fix/typo
```

Nothing is checked out; no index, worktree, or ref is touched; and squash-merged
branches are recognized. The command does write unreachable tree objects to the
object database, as its `--write-tree` option says.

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
- 🚫 `origin/fix/typo` [UNSAFE TO DELETE] merged into origin/main, but local 'fix/typo' has unpushed changes · last commit 2 weeks ago by Fran \<fran@z.com\>
```

`local` reports the same branch as `[NOT PUSHED]`, so the problem is visible
from both directions.

### What `--update` Touches

A worktree with uncommitted changes is skipped rather than updated, even though
git would allow it when the incoming changes touch different files. Skipping
keeps this tool from moving a worktree that has unsaved work.

A branch that no worktree has checked out has no working tree to protect. When
it is behind its upstream, the branch ref is moved by compare-and-swap from its
own tip: `git update-ref` only succeeds if the branch still points where it did
when it was read, so a branch that moved in the meantime is refused rather than
forced. An ahead or diverged branch is left alone and reported as before.

A repository with a rebase, `git am`, or bisect in progress is skipped by the
ref-only pass: those operations detach HEAD, so the branch they are working on
would otherwise look unchecked-out.

### Fresh Refs, Labeled Stale

Conclusions drawn from old refs are the main way a tool like this could quietly
mislead you, so every repository carries the time of its last successful fetch:

```markdown
## api-server
fetched 2026-10-16 09:41:02 · base: origin/main
```

A repository shows `never fetched` if it has no fetch record, loose
remote-tracking refs, or reflog clone entry. Packed refs are ignored so a repack
cannot look like a fetch; the reflog keeps a fresh clone's time when its
tracking refs are packed. If you remove a remote after fetching, later scans
still show the recorded fetch time.

When any repository was read without a successful fetch this run, one warning
appears at the end of the report. Repositories are fetched as their analysis
starts, so the count is only known at the end, which is why the warning is a
footer. If every remote is skipped by `skipFetchAll` or `skipDefaultUpdate`, the
repository counts as stale just as it does with `--no-fetch`. A repository with
no remote is not stale, since it had nothing to refresh.

The base branch is always `origin/main` (or `origin/master`) when that exists,
not your local copy: a local `main` forty commits behind would report live
branches as unmerged and send you deleting live work. When no remote ref exists
it falls back to the local one, and says so.

All three commands fetch (`git fetch --all --prune`) before analyzing when at
least one remote participates. A failed fetch is never fatal: the repository is
still analyzed and the failure reported.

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
shows up. For `remote` and `merged` it is ignored outright. Patterns are
case-sensitive, unlike `--author` and `--branch`.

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

`--quiet` suppresses any repository with no visible findings. For `merged` it
also hides `[NOT MERGED]`, `[CONFLICTS]`, and `[UNKNOWN]`, so only deletion
candidates and merged-but-unsafe branches remain; `[NO BASE]`, `[UNREACHABLE]`,
and the stale warning always print, as do non-empty `## fast-forwarded` and
`## update failed` blocks. A quiet run with nothing left to say prints nothing,
which is easy to test for in a script.

| Exit code | Meaning                                                                                                                      |
| --------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `0`       | The run completed. Findings do **not** change this.                                                                          |
| `1`       | Usage error: unknown command or flag, a path that is not a directory, an invalid `--since` date, or an unusable config file. |
| `2`       | The run could not start or finish: `git` could not be run, or an unexpected error stopped it before the report finished.     |

A repository that cannot be read is reported and skipped, not fatal.

```console
$ git-ferret local ~/src --no-fetch > ~/reports/$(date +%F).md
$ diff ~/reports/yesterday.md ~/reports/today.md
```

______________________________________________________________________

## Troubleshooting

Most problems are in the install or the fetch, not the scan. If a report looks
wrong, read the `fetched ...` line on the repository first.

**`git-ferret` is not found**

`uv tool install` puts the command in a directory that may not be on `PATH` yet.

1. Run `uv tool update-shell` and open a new terminal.
2. Check the tool is listed with `uv tool list`.
3. Reinstall with
   `uv tool install --reinstall git+https://github.com/fran2889/git-ferret` if
   the entry is missing.

**The install broke after a Python upgrade**

A uv tool environment records the interpreter that created it, so removing that
Python breaks the command. Reinstall with
`uv tool install --reinstall git+https://github.com/fran2889/git-ferret`; for a
checkout, rebuild it with `rm -rf .venv && uv sync --locked`.

**`git` cannot be run**

git-ferret checks that `git` executes before it walks the tree; if it cannot,
the run prints one line and exits 2 instead of producing an untrustworthy
report.

1. Run `git --version`.
2. Check the binary is on `PATH`.

**The fetch failed**

The repository is still analyzed, marked `[UNREACHABLE]`, and reported as stale.

1. Check `git -C <repo> remote -v`.
2. Retry with `git -C <repo> fetch --all --prune`.
3. Use `--no-fetch` deliberately if the remote is unavailable.

**The clone is shallow**

The merge test reports `[UNKNOWN]`; deepen with
`git -C <repo> fetch --unshallow`.

**There is no base branch**

git-ferret uses `origin/main`, `origin/master`, `main`, or `master`, and guesses
at nothing else; without one it reports `[NO BASE]`.

1. Inspect what exists with `git -C <repo> branch -a` and
   `git -C <repo> remote show origin`.
2. Create the ref it should compare against, such as
   `git -C <repo> branch main <commit>`, or add the `origin/main` remote ref.

**Still need help?**

Open an issue at https://github.com/fran2889/git-ferret/issues with the exact
command you ran, the output of `git-ferret --version`, `python --version`,
`uv --version`, and `git --version`, and the full report or the error and exit
code.

______________________________________________________________________

## Development

git-ferret uses Python 3.14, uv, and GNU make. From a checkout:

```console
$ make install
$ make hooks
$ make check
```

[CONTRIBUTING.md](CONTRIBUTING.md) covers the full setup, the Make targets, the
git hooks, the testing philosophy, and the pull request process.
`make check-full` runs the local equivalents of the Linux checks, and a nightly
run repeats the test suite on macOS and Windows. The
[publishing runbook](docs/PYPI_PUBLISHING.md) covers releases.

______________________________________________________________________

## License

GPL-3.0-only. See [LICENSE](LICENSE).
