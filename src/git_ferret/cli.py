# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only

"""The command line interface.

Three subcommands, each independently runnable. All default to fetching and all
accept ``--no-fetch``, so the intended rhythm is one fetching run followed by
cheap repeat runs against local state.

Report-only: the sole writes this tool performs are ``git merge --ff-only`` in a
clean worktree and a compare-and-swap ``git update-ref`` for a clean branch that
is not checked out, both behind ``local --update``, which is off unless asked
for.
"""

from __future__ import annotations

import functools
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path

import click
import typer

from git_ferret import __version__
from git_ferret.analysis.health import report_remote_health
from git_ferret.analysis.local import analyse_local
from git_ferret.analysis.remote import (
    UNMERGED_STATUSES,
    BranchFilters,
    analyse_merged_candidates,
    analyse_remote,
)
from git_ferret.config import Config, ConfigError, resolve_identities
from git_ferret.discovery import discover_repos, list_worktrees
from git_ferret.gitcmd import (
    GitError,
    GitUnavailableError,
    require_git,
    run_git,
    run_git_text,
)
from git_ferret.gitops import fetch_all, resolve_base_ref
from git_ferret.models import RepoReport
from git_ferret.report import (
    display_path,
    emit,
    render_repo,
    render_stale_warning,
)

app = typer.Typer(help="Audit many local git repositories at once. Reports only.")

Analysis = Callable[[Path, Config, str | None, BranchFilters], RepoReport]

ANALYSES: dict[str, Analysis] = {
    "local": lambda repo, cfg, base, _filters: analyse_local(repo, cfg, base),
    "remote": analyse_remote,
    "merged": analyse_merged_candidates,
}

SINCE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


@dataclass(frozen=True)
class RunOptions:
    """The shared options for one read-only analysis run."""

    path: Path
    no_fetch: bool
    author: list[str] | None = None
    branch_filter: str | list[str] | None = None
    since: date | None = None
    quiet: bool = False
    hide_unmerged: bool = False


def _show_version(value: bool) -> None:
    """Print the version and stop, before typer asks for a subcommand.

    A bug report that cannot name the version it was filed against is worth much
    less, so this answers without a scan and without a repository.
    """
    if value:
        print(f"git-ferret {__version__}")
        raise typer.Exit


@app.callback()
def _toplevel(
    version: bool = typer.Option(
        False,
        "--version",
        callback=_show_version,
        is_eager=True,
        help="Show the installed version and exit.",
    ),
) -> None:
    """Audit many local git repositories at once, reporting only."""


def _aborts_on_interrupt(func: Callable[..., None]) -> Callable[..., None]:
    """Turn Ctrl-C into the framework's own abort: one line, exit 1.

    ``standalone_mode=False`` makes typer swallow ``KeyboardInterrupt`` instead
    of letting it reach :func:`main`, so an interrupted scan exits 0 having
    printed nothing. A report you script against has to tell an interrupted run
    from a clean one, and silence is not a way to tell them apart.
    """

    @functools.wraps(func)
    def wrapper(*args: object, **kwargs: object) -> None:
        try:
            func(*args, **kwargs)
        except KeyboardInterrupt:
            raise typer.Abort from None

    return wrapper


def _emit_repo(
    report: RepoReport, root: Path, quiet: bool, hide_unmerged: bool = False
) -> None:
    """Print one repository's section, unless quiet hides it.

    The filter lives here, after analysis and after the stale and analysed
    counters have been updated, so a hidden repository still counts in the
    footer even though its section is gone. Without ``hide_unmerged``, quiet
    removes whole sections and never lines.

    ``hide_unmerged`` is the one command-specific rule: ``merged --quiet`` drops
    branches whose verdict is not merged, keeping repository-level warnings such
    as ``[NO BASE]`` and ``[UNREACHABLE]`` visible.
    """
    if not quiet:
        emit(render_repo(report, root))
        return
    visible = (
        [
            finding
            for finding in report.findings
            if finding.status not in UNMERGED_STATUSES
        ]
        if hide_unmerged
        else report.findings
    )
    if not visible:
        return
    if hide_unmerged:
        report = replace(report, findings=visible)
    emit(render_repo(report, root))


@app.command()
@_aborts_on_interrupt
def local(
    path: Path = typer.Argument(Path(), help="Directory to scan recursively."),
    no_fetch: bool = typer.Option(
        False, "--no-fetch", help="Skip fetching; use existing local state."
    ),
    update: bool = typer.Option(
        False,
        "--update",
        help=(
            "Fast-forward clean worktrees and unchecked-out branches. "
            "This is the only write this tool performs."
        ),
    ),
    quiet: bool = typer.Option(
        False, "--quiet", "-q", help="Print only repositories with findings."
    ),
) -> None:
    """Local branches and worktree state.

    Uncommitted changes, detached HEADs, stashes, IntelliJ shelves.
    """
    config = Config.load()
    root = _resolve_root(path)
    require_git()
    updated: list[tuple[Path, str]] = []

    repos = discover_repos(root, warn=_warn)
    stale = analysed = 0
    # Repositories are fetched as their analysis starts, so each section can be
    # printed as soon as it is ready and the stale count can wait for the footer.
    for repo in repos:
        fetch = _fetch_report(repo, no_fetch)
        base_ref = resolve_base_ref(repo)
        try:
            report = analyse_local(repo, config, base_ref)
        except (GitError, OSError, subprocess.SubprocessError) as exc:
            _warn(f"error analysing {repo}: {exc}")
            continue
        _stamp_fetch(report, fetch)
        report_remote_health(repo, report)
        analysed += 1
        if report.is_stale:
            stale += 1
        if update:
            updated.extend((repo, branch) for branch in fast_forward_branches(repo))
        _emit_repo(report, root, quiet)

    _emit_summary(updated, root)
    _emit_footer(stale, analysed)


# Typer exposes one callback parameter per CLI option, so these command
# callbacks cannot fold their flags into an options object without hiding them
# from --help.
@app.command()
@_aborts_on_interrupt
def remote(  # noqa: PLR0913, PLR0917
    path: Path = typer.Argument(Path()),
    no_fetch: bool = typer.Option(False, "--no-fetch"),
    author: list[str] = typer.Option(
        [],
        "--author",
        help=(
            "Case-insensitive substring of 'Name <email>'. "
            "Repeatable, or comma-separated."
        ),
    ),
    branch: list[str] = typer.Option(
        [],
        "--branch",
        help=(
            "Case-insensitive substring of the branch name. "
            "Repeatable, or comma-separated."
        ),
    ),
    since: str | None = typer.Option(
        None,
        "--since",
        help="Only branches whose last commit is on or after YYYY-MM-DD.",
    ),
    quiet: bool = typer.Option(
        False, "--quiet", "-q", help="Print only repositories with findings."
    ),
) -> None:
    """Remote branches matching the filters."""
    _run(
        ANALYSES["remote"],
        RunOptions(
            path=path,
            no_fetch=no_fetch,
            author=author,
            branch_filter=branch,
            since=_parse_since(since),
            quiet=quiet,
        ),
    )


@app.command()
@_aborts_on_interrupt
def merged(  # noqa: PLR0913, PLR0917
    path: Path = typer.Argument(Path()),
    no_fetch: bool = typer.Option(False, "--no-fetch"),
    author: list[str] = typer.Option(
        [],
        "--author",
        help=(
            "Case-insensitive substring of 'Name <email>'. "
            "Repeatable, or comma-separated."
        ),
    ),
    branch: list[str] = typer.Option(
        [],
        "--branch",
        help=(
            "Case-insensitive substring of the branch name. "
            "Repeatable, or comma-separated."
        ),
    ),
    since: str | None = typer.Option(
        None,
        "--since",
        help="Only branches whose last commit is on or after YYYY-MM-DD.",
    ),
    quiet: bool = typer.Option(
        False,
        "--quiet",
        "-q",
        help="Print only repositories with deletion candidates or repository warnings.",
    ),
) -> None:
    """Remote branches whose changes are already in the base branch."""
    _run(
        ANALYSES["merged"],
        RunOptions(
            path=path,
            no_fetch=no_fetch,
            author=author,
            branch_filter=branch,
            since=_parse_since(since),
            quiet=quiet,
            hide_unmerged=True,
        ),
    )


def build_parser() -> typer.Typer:
    """Return the configured app so tests can drive it."""
    return app


class UsageError(Exception):
    """A problem with how the tool was invoked, as opposed to what it found."""


# Everything the entry point treats as "you typed it wrong": the tool's own
# errors (bad usage, unusable config), plus the framework's. typer has exposed
# its own exception hierarchy since 0.27.2 -- the floor in pyproject.toml -- so
# an unknown flag or command arrives as typer's, not click's. An `except` clause
# written against click's classes would miss it entirely: the error escapes
# unhandled and the user gets a traceback for a typo. Both stringify to the
# message the user needs, which is why one handler covers them.
_USAGE_ERRORS: tuple[type[Exception], ...] = (
    UsageError,
    ConfigError,
    typer.TyperException,
    click.ClickException,
)


def _resolve_root(path: Path) -> Path:
    """Return the scan root, or raise a usage error if it is not a directory.

    A mistyped path must not produce an empty, exit-0 report: in a weekly cron
    job that is indistinguishable from "everything is fine".

    This raises ``UsageError`` rather than ``typer.Exit`` because typer's own
    ``__call__`` swallows non-ClickException exceptions, so a deliberate exit
    code raised inside a command never reaches the entry point.
    """
    root = path.expanduser().resolve()
    if not root.is_dir():
        raise UsageError(f"not a directory: {root}")
    return root


def _parse_since(value: str | None) -> date | None:
    """Parse ``--since`` as an ISO ``YYYY-MM-DD`` date, or reject it.

    Relative forms such as ``30d`` are deliberately not accepted: a typo that
    silently matched everything would be indistinguishable from "no changes" in
    a cron job.
    """
    if value is None:
        return None
    if SINCE_PATTERN.fullmatch(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise UsageError(f"invalid --since date {value!r}: expected YYYY-MM-DD")


def _warn(message: str) -> None:
    print(message, file=sys.stderr)


def _fetch_report(repo: Path, no_fetch: bool) -> tuple[bool, datetime | None] | None:
    """Return the fetch result for this run, or None when fetching was skipped."""
    return None if no_fetch else fetch_all(repo)


def _stamp_fetch(
    report: RepoReport, fetch: tuple[bool, datetime | None] | None
) -> None:
    """Combine this run's fetch outcome with the timestamps found by the analysis."""
    report.fetch_attempted = fetch is not None
    if fetch is not None:
        ok, when = fetch
        report.fetch_failed = not ok
        if when is not None and (
            report.fetched_at is None
            or when.timestamp() > report.fetched_at.timestamp()
        ):
            report.fetched_at = when


def _run(analysis: Analysis, options: RunOptions) -> None:
    config = Config.load()
    root = _resolve_root(options.path)
    require_git()

    repos = discover_repos(root, warn=_warn)
    stale = analysed = 0
    # Fetch each repository as its turn comes (see `local`): results stream as
    # each one is ready rather than waiting for every fetch to finish.
    for repo in repos:
        fetch = _fetch_report(repo, options.no_fetch)
        # Base ref resolved AFTER the fetch above. Resolving first would judge a
        # branch against a local `main` that this run's own fetch is about to
        # supersede, reporting live branches as unmerged.
        base_ref = resolve_base_ref(repo)
        identities = resolve_identities(options.author or [], config, repo)
        filters = BranchFilters(
            identities=identities,
            branch_filter=options.branch_filter,
            since=options.since,
        )
        try:
            report = analysis(repo, config, base_ref, filters)
        except (GitError, OSError, subprocess.SubprocessError) as exc:
            _warn(f"error analysing {repo}: {exc}")
            continue
        _stamp_fetch(report, fetch)
        report_remote_health(repo, report)
        analysed += 1
        if report.is_stale:
            stale += 1
        _emit_repo(report, root, options.quiet, options.hide_unmerged)

    _emit_footer(stale, analysed)


def run_command(command: str, options: RunOptions) -> None:
    """Run one named subcommand's analysis over ``options.path``."""
    _run(ANALYSES[command], replace(options, hide_unmerged=command == "merged"))


def _emit_summary(updated: list[tuple[Path, str]], root: Path) -> None:
    """Record what this run wrote, one line per fast-forward.

    No marker on these lines: the section says what they are, and a status
    marker here would be a judgement about work that was simply done as asked.
    The block ends with the blank line the report uses between sections, so a
    footer appended after it does not sit on the last fast-forward line.
    """
    if not updated:
        return
    lines = ["## fast-forwarded", ""]
    lines += [
        f"- {display_path(repo, root)}: `{branch}` fast-forwarded"
        for repo, branch in updated
    ]
    emit("\n".join(lines) + "\n\n")


def _emit_footer(stale: int, analysed: int) -> None:
    """Print the run's stale summary, or nothing when every repository was fresh.

    *analysed* counts repositories that produced a report, not repositories
    discovered: one whose analysis failed was never read, so it can be neither
    stale nor part of the total the warning divides. The empty case is skipped
    rather than emitted as an empty block, because ``emit`` adds a trailing
    blank line on a terminal even for empty text.
    """
    if stale:
        emit(render_stale_warning(stale, analysed))


def fast_forward_branches(repo: Path) -> list[str]:
    """Return the branches fast-forwarded in *repo*, and nothing else.

    The worktree pass runs first and owns every checked-out branch. The ref-only
    pass then moves branches no worktree has checked out. Only branches that
    moved are returned. The report already covers the branches it has a finding
    for; a write refused at the CAS boundary is silent.
    """
    worktrees = list_worktrees(repo)
    updated = _fast_forward_worktrees(worktrees)
    if _has_in_progress_operation(worktrees):
        return updated
    checked_out = {branch for _, branch in worktrees if branch is not None}
    updated.extend(_fast_forward_refs(repo, checked_out))
    return updated


def _has_in_progress_operation(worktrees: list[tuple[Path, str | None]]) -> bool:
    """Whether a worktree is mid-rebase, mid-am, or mid-bisect.

    All three detach HEAD, so the branch they are working on is absent from
    ``list_worktrees`` and would look unchecked-out to the ref-only pass. Moving
    that branch would fight the operation, so the ref-only pass is skipped for
    the repository. A worktree whose git dir cannot be read fails closed,
    because this gates a write.
    """
    for worktree, _ in worktrees:
        git_dir = run_git(worktree, "rev-parse", "--absolute-git-dir")
        if git_dir.returncode != 0 or not git_dir.stdout.strip():
            return True
        state = Path(git_dir.stdout.strip())
        if (
            (state / "rebase-merge").exists()
            or (state / "rebase-apply").exists()
            or (state / "BISECT_LOG").exists()
        ):
            return True
    return False


def _fast_forward_worktrees(worktrees: list[tuple[Path, str | None]]) -> list[str]:
    """Return the checked-out branches fast-forwarded by the worktree pass.

    ``git merge --ff-only`` in each clean, attached worktree that is behind its
    upstream. Git itself refuses a fast-forward that would overwrite a locally
    modified file, so the checks here are about *reporting* rather than about
    safety, and the one check that cannot be read fails closed.

    Only the branches that moved are returned, because every other outcome is
    already in the repository's own section: a detached HEAD, a dirty worktree,
    a worktree whose status could not be read (``worktree_status`` reports that
    as dirty, which is what it is for), a branch with no upstream, and a
    diverged one each produce a finding there. Listing them again under a
    heading that says "fast-forwarded" would put work that was deliberately not
    done beside work that was.

    The one case no finding covers is a base branch (``main``, ``master``, the
    resolved base ref) with no upstream: base branches are excluded from branch
    findings by design, on the grounds that they are not findings. It is left
    unreported for that reason, not by oversight.
    """
    updated: list[str] = []
    for worktree, branch in worktrees:
        if branch is None:
            continue
        status = run_git(worktree, "status", "--porcelain", check=False)
        if status.returncode != 0 or status.stdout.strip():
            continue
        has_upstream = (
            run_git(
                worktree, "rev-parse", "--verify", "--quiet", "@{upstream}"
            ).returncode
            == 0
        )
        if not has_upstream:
            continue
        behind = run_git(worktree, "rev-list", "--count", "HEAD..@{upstream}")
        if behind.returncode == 0 and behind.stdout.strip() == "0":
            continue
        proc = run_git(worktree, "merge", "--ff-only")
        if proc.returncode == 0:
            updated.append(branch)
    return updated


def _fast_forward_refs(repo: Path, checked_out: set[str]) -> list[str]:
    """Move unchecked-out branches whose upstream descends from their tip."""
    refs = run_git_text(
        repo, "for-each-ref", "--format=%(refname)%00%(upstream)", "refs/heads/"
    )
    updated: list[str] = []
    for line in refs.splitlines():
        ref, _, upstream = line.partition("\0")
        branch = ref.removeprefix("refs/heads/")
        if not branch or branch in checked_out:
            continue
        # %(upstream) is the full ref the remote's fetch refspec maps to, so a
        # local branch cannot shadow it. A local or tag upstream is not a
        # remote-tracking ref, and the ref-only pass does not update it.
        if not upstream.startswith("refs/remotes/"):
            continue
        if _fast_forward_ref(repo, branch, upstream):
            updated.append(branch)
    return updated


def _fast_forward_ref(repo: Path, branch: str, upstream: str) -> bool:
    """Move one unchecked-out branch when the move is a genuine fast-forward."""
    old_proc = run_git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
    if old_proc.returncode != 0 or not old_proc.stdout.strip():
        return False
    new_proc = run_git(repo, "rev-parse", "--verify", "--quiet", upstream)
    if new_proc.returncode != 0 or not new_proc.stdout.strip():
        return False
    old = old_proc.stdout.strip()
    new = new_proc.stdout.strip()
    if old == new:
        return False
    ancestor = run_git(repo, "merge-base", "--is-ancestor", old, new)
    if ancestor.returncode != 0:
        return False
    # Both write-boundary checks run as late as possible. `git update-ref`
    # dereferences a symbolic ref, so a symbolic `refs/heads/<branch>` would
    # move its target (a checked-out `main`, or a remote-tracking ref) rather
    # than the branch itself. Refuse anything symbolic, and fail closed when
    # the check cannot prove the ref is direct: `symbolic-ref --quiet` exits 0
    # for a symbolic ref and 1 for a direct one. `_move_ref` passes
    # `--no-deref` so the write itself cannot follow a ref that turns symbolic
    # between this check and the compare-and-swap.
    symbolic = run_git(repo, "symbolic-ref", "--quiet", f"refs/heads/{branch}")
    if symbolic.returncode != 1:
        return False
    # Revalidate checked-out membership at the write boundary, immediately
    # before the CAS. The snapshot the caller filtered with can go stale between
    # then and here: another process may have checked this branch out or added a
    # worktree for it, and git has no atomic "ref is not checked out" lock, so
    # this narrows the window to the write itself.
    if branch in {b for _, b in list_worktrees(repo) if b is not None}:
        return False
    return _move_ref(repo, branch, new, old)


def _move_ref(repo: Path, branch: str, new: str, old: str) -> bool:
    """Compare-and-swap refs/heads/<branch> from *old* to *new*.

    ``--no-deref`` keeps the write on the named ref even if it has become
    symbolic since the caller checked it; without it, ``update-ref`` would
    follow the symref and move its target instead. If the ref did become
    symbolic, the expected-old OID cannot match the symref's target string, so
    the write is refused. The expected-old value is mandatory: without it
    ``update-ref`` would silently overwrite a branch that moved or was recreated
    after it was read.
    """
    proc = run_git(repo, "update-ref", "--no-deref", f"refs/heads/{branch}", new, old)
    return proc.returncode == 0


def _configure_output() -> None:
    """Write the report as UTF-8 even where the console defaults otherwise.

    The report uses emoji markers and quotes branch names and repository paths.
    A redirected stream on Windows encodes cp1252, so the first marker would
    raise ``UnicodeEncodeError``; a POSIX stream under ``LANG=C`` has the same
    problem with ASCII. Contributors and issues are UTF-8, so state that for
    both streams rather than degrading the text to the console's code page.

    ``errors="replace"`` is the backstop for a POSIX path whose bytes are not
    UTF-8: git output is already decoded leniently, but a directory name is
    not, and losing one glyph beats losing the run.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except OSError, ValueError:
            # Detached or already-closed stream: nothing to configure.
            continue


def main() -> None:
    """Entry point.

    Everything this tool considers a usage problem -- a bad flag, an unknown
    command, a path that is not a directory, an unusable config file -- is one
    line on stderr and exit 1. A failure that stops the run before it finishes
    is one line and exit 2. A git that cannot be executed is one of those
    failures rather than a finding, because the scan never produced a report
    anyone could trust. Findings themselves never change the exit code.

    ``standalone_mode=False`` is what makes that possible: it hands the
    framework's errors over instead of letting it print and exit itself. Without
    it a mistyped flag escapes as an unhandled exception, which means a
    traceback for what is a typo, and an exit code that is 1 only because
    unhandled exceptions happen to be.

    The same mode decides how an exit *code* comes back. Rather than raising,
    typer returns it -- the command's own return value, or the code of any
    ``typer.Exit`` it raised -- so the return value is what has to be read here.
    """
    _configure_output()
    try:
        code = app(standalone_mode=False)
    except _USAGE_ERRORS as exc:
        _warn(f"error: {exc}")
        raise SystemExit(1) from None
    except GitUnavailableError as exc:
        # The documented meaning of 2: the run stopped before it could
        # complete. Git disappearing mid-scan reaches this too, because the
        # per-repository handlers deliberately do not catch it.
        _warn(f"error: {exc}")
        raise SystemExit(2) from None
    except typer.Abort:
        _warn("aborted")
        raise SystemExit(1) from None
    # Anything else is an environment failure or a bug: the run could not
    # complete. That is the documented meaning of exit 2, and it is what tells
    # a crash apart from a usage error for anything scripting this tool.
    except Exception as exc:  # noqa: BLE001
        _warn(f"error: {exc}")
        raise SystemExit(2) from None
    # Every command is annotated `-> None`, so a return value here is the exit
    # code of a `typer.Exit` a command raised deliberately. Anything else is a
    # successful run.
    raise SystemExit(code if isinstance(code, int) else 0)


if __name__ == "__main__":
    main()
