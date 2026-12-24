# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only

"""Git operations that back the analyses: fetch, base refs, branch state.

Nothing here decides anything about what to report; it only asks git questions
and returns answers. The verdict logic lives in ``analysis/``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from git_ferret.gitcmd import GitError, run_git, run_git_text
from git_ferret.models import BranchInfo

# Tried in order. The remote-tracking ref wins because `merged` recommends
# deleting *remote* branches, and the only question that matters is whether the
# branch is absorbed into the branch the remote actually has. A stale local
# `main` would report a live branch as safe to delete.
BASE_CANDIDATES = ("origin/main", "origin/master", "main", "master")
AHEAD_BEHIND_FIELDS = 2
GONE_TRACK = "[gone]"
BRANCH_REF_FIELD_COUNT = 6
BRANCH_REF_FORMAT = (
    "%(refname)%00%(upstream)%00%(upstream:remotename)"
    "%00%(upstream:remoteref)%00%(upstream:track)%00%(committerdate:relative)"
)
BRANCH_REF_FORMAT_WITHOUT_DATE = (
    "%(refname)%00%(upstream)%00%(upstream:remotename)"
    "%00%(upstream:remoteref)%00%(upstream:track)%00"
)


def _has_fetch_target(repo: Path) -> bool:
    remotes = run_git(repo, "remote", check=True).stdout.splitlines()
    if not remotes:
        return False
    # Git reads these two names into the same setting; the last value wins.
    args = [
        "config",
        "--null",
        "--type=bool",
        "--get-regexp",
        r"^remote\..*\.(skipfetchall|skipdefaultupdate)$",
    ]
    settings = run_git(repo, *args)
    if settings.returncode == 1:  # No matching settings: all remotes participate.
        return True
    if settings.returncode:
        raise GitError(args, settings.returncode, settings.stderr)
    skipped: dict[str, bool] = {}
    for entry in settings.stdout.rstrip("\0").split("\0"):
        key, value = entry.rsplit("\n", 1)
        name = key.removeprefix("remote.").rsplit(".", 1)[0]
        skipped[name] = value == "true"
    return any(not skipped.get(name, False) for name in remotes)


def fetch_all(repo: Path) -> tuple[bool, datetime | None] | None:
    """``git fetch --all --prune``, returning a failed fetch rather than raising.

    ``--all`` rather than a bare fetch because analyses read remote branches
    across every configured remote; fetching only ``origin`` would leave the
    others permanently stale while the tool reported confident verdicts about
    them. Returns ``None`` when there are no remotes or all are skipped.
    Otherwise returns ``(success, timestamp)``, where *timestamp* is when this
    run's fetch was recorded. If the fetch failed or its timestamp is unavailable,
    the caller keeps the timestamp the analysis found.

    A fetch that runs past the timeout is a failed fetch like any other: the run
    carries on and the repository is reported as stale. A git that cannot be
    executed at all is an environment failure, not a fetch failure, and is left
    to the run boundary (:func:`git_ferret.gitcmd.require_git`).
    """
    try:
        # Without a fetch target, Git can truncate FETCH_HEAD while fetching nothing.
        if not _has_fetch_target(repo):
            return None
        proc = run_git(repo, "fetch", "--all", "--prune")
    except GitError:
        # A missing git raises GitUnavailableError and must reach the run boundary.
        return False, None
    if proc.returncode != 0:
        return False, None
    return True, _fetch_head_time(_git_dir(repo), fetched=True)


def _git_dir(repo: Path) -> Path:
    git_dir = Path(run_git_text(repo, "rev-parse", "--git-dir"))
    return git_dir if git_dir.is_absolute() else repo / git_dir


def _fetch_head_time(git_dir: Path, *, fetched: bool = False) -> datetime | None:
    try:
        record = (git_dir / "FETCH_HEAD").stat()
    except OSError:
        return None
    # A successful fetch from an empty remote also leaves an empty file. Only
    # the caller that just fetched can distinguish it from a no-op.
    if not record.st_size and not fetched:
        return None
    return datetime.fromtimestamp(record.st_mtime, tz=UTC).astimezone()


def fetch_head_mtime(repo: Path) -> datetime | None:
    """Modification time of a recorded fetch, or None without a fetch entry.

    An empty ``FETCH_HEAD`` counts as no entry: a fetch that runs with nothing
    to fetch can leave one behind.
    """
    return _fetch_head_time(_git_dir(repo))


def _clone_time(repo: Path) -> datetime | None:
    proc = run_git(repo, "log", "-g", "--date=unix", "--format=%gd%x09%gs", "HEAD")
    if proc.returncode != 0:
        return None
    for line in proc.stdout.splitlines():
        selector, separator, subject = line.partition("\t")
        if not separator or not subject.startswith("clone: from"):
            continue
        try:
            seconds = int(selector.rsplit("@{", 1)[1].removesuffix("}"))
        except IndexError, ValueError:
            continue
        return datetime.fromtimestamp(seconds, tz=UTC).astimezone()
    return None


def refs_updated_at(repo: Path) -> datetime | None:
    """When the last fetch or clone was recorded, or ``None``.

    ``FETCH_HEAD`` is the primary record, with loose remote-tracking refs as the
    fallback for repositories without one. Symbolic aliases such as
    ``origin/HEAD`` are ignored because they do not record when a ref was
    updated.

    ``packed-refs`` is ignored because ``git gc`` and ``git pack-refs`` rewrite
    it without fetching, so a repack must not move the reported fetch time. A
    fresh clone has no ``FETCH_HEAD`` and may have packed its remote-tracking
    refs, so the clone timestamp in the reflog is the final fallback.
    """
    git_dir = _git_dir(repo)
    recorded = _fetch_head_time(git_dir)
    newest = recorded.timestamp() if recorded is not None else None

    remotes = git_dir / "refs" / "remotes"
    if remotes.is_dir():
        for path in remotes.rglob("*"):
            if not path.is_file():
                continue
            try:
                with path.open("rb") as ref:
                    if ref.read(5) == b"ref: ":
                        continue
                mtime = path.stat().st_mtime
            except OSError:
                continue
            if newest is not None and mtime <= newest:
                continue
            newest = mtime
    if newest is None:
        return _clone_time(repo)
    return datetime.fromtimestamp(newest, tz=UTC).astimezone()


def resolve_base_ref(repo: Path) -> str | None:
    """Return the ref to treat as the base branch, or ``None`` when there is none.

    Never guesses ``develop`` or ``trunk``: absence means the repository is
    skipped with a warning, not that a plausible guess is made.
    """
    for candidate in BASE_CANDIDATES:
        proc = run_git(repo, "rev-parse", "--verify", "--quiet", candidate)
        if proc.returncode == 0:
            return candidate
    return None


def base_ref_is_remote(base_ref: str | None) -> bool:
    """Whether *base_ref* is a remote-tracking ref rather than a local one."""
    return base_ref is not None and "/" in base_ref


def tree_hash(repo: Path, ref: str) -> str | None:
    """Tree object of *ref*, the value the merge test compares against."""
    proc = run_git(repo, "rev-parse", f"{ref}^{{tree}}")
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


def stash_entries(repo: Path) -> list[str]:
    """One description line per stash entry, newest first."""
    output = run_git_text(repo, "stash", "list")
    return [line for line in output.splitlines() if line.strip()]


def _ref_exists(repo: Path, ref: str) -> bool:
    return run_git(repo, "rev-parse", "--verify", "--quiet", ref).returncode == 0


def _merge_ref(repo: Path, branch: str) -> str | None:
    """Return a comparison ref for a branch whose upstream ref has been deleted.

    The remote-tracking ref is gone, so there is nothing left to compare against
    directly. The base branch is the best remaining yardstick: commits on this
    branch that the base does not have are the ones at risk.
    """
    for candidate in BASE_CANDIDATES:
        if candidate != branch and _ref_exists(repo, candidate):
            return candidate
    return None


def configured_upstream(repo: Path, branch: str) -> tuple[str | None, str | None]:
    """``(remote, upstream_ref)`` configured for *branch*, ignoring existence.

    ``%(upstream:short)`` is empty for a deleted upstream, so the configured
    pair has to come from git config directly. A branch whose upstream was
    deleted still *has* an upstream, which is a different finding from having
    none, and conflating them hides the very thing this tool reports.
    """
    remote = run_git(repo, "config", "--get", f"branch.{branch}.remote")
    merge = run_git(repo, "config", "--get", f"branch.{branch}.merge")
    remote_name = remote.stdout.strip() or None
    merge_ref = merge.stdout.strip() or None
    if not remote_name or not merge_ref:
        return None, None
    short = merge_ref.removeprefix("refs/heads/")
    if remote_name == ".":
        return remote_name, f"refs/heads/{short}"
    return remote_name, f"{remote_name}/{short}"


def _ahead_behind(
    repo: Path,
    branch: str,
    upstream: str | None,
    upstream_gone: bool,  # noqa: FBT001
) -> tuple[int, int]:
    """Return how many commits *branch* is ahead of and behind its upstream."""
    if not upstream:
        return 0, 0
    # Compare against the configured merge ref even when the remote tracking
    # ref is gone: the commits ahead are exactly the work that exists only
    # locally, which is the number a deleted-upstream finding needs to report.
    comparison = upstream if not upstream_gone else _merge_ref(repo, branch)
    if not comparison or not _ref_exists(repo, comparison):
        return 0, 0
    counts = run_git(
        repo,
        "rev-list",
        "--left-right",
        "--count",
        f"refs/heads/{branch}...{comparison}",
    )
    if counts.returncode != 0:
        return 0, 0
    # Output is tab-separated: <ahead>\t<behind>.
    fields = counts.stdout.split()
    if len(fields) != AHEAD_BEHIND_FIELDS:
        return 0, 0
    try:
        return int(fields[0]), int(fields[1])
    except ValueError:
        return 0, 0


def list_branches(repo: Path) -> list[BranchInfo]:
    """Every local branch, with its upstream relationship.

    A branch whose upstream ref is gone still has a configured upstream, so it
    is not "no upstream": it is a deleted upstream, which is a different finding
    and the reason pruning matters.
    """
    configured = _configured_upstreams(repo)
    branches: list[BranchInfo] = []
    for record in _branch_records(repo):
        ref, upstream_ref, remote_name, remote_merge, track, last_commit_rel = record
        name = ref.removeprefix("refs/heads/")
        remote, upstream, upstream_is_local = _recorded_upstream(
            name, upstream_ref, remote_name, remote_merge, configured
        )
        upstream_gone = _upstream_gone(repo, upstream_ref, upstream, track)
        if upstream_gone:
            ahead, behind = _ahead_behind(repo, name, upstream, upstream_gone=True)
        else:
            ahead, behind = _parse_track(track)
        branches.append(
            BranchInfo(
                name=name,
                remote=remote,
                upstream=upstream,
                upstream_gone=upstream_gone,
                ahead=ahead,
                behind=behind,
                last_commit_rel=last_commit_rel,
                upstream_is_local=upstream_is_local,
            )
        )
    return branches


def _configured_upstreams(repo: Path) -> dict[str, tuple[str, str]]:
    """Return configured ``(remote, merge ref)`` pairs, in one bulk lookup."""
    proc = run_git(
        repo,
        "config",
        "--null",
        "--get-regexp",
        r"^branch\..*\.(remote|merge)$",
    )
    if proc.returncode != 0:
        return {}
    remotes: dict[str, str] = {}
    merges: dict[str, str] = {}
    for entry in proc.stdout.split("\0"):
        if not entry:
            continue
        key, separator, value = entry.partition("\n")
        if not separator:
            continue
        branch, field = _split_branch_config_key(key)
        if branch is None:
            continue
        if field == "remote":
            remotes[branch] = value
        else:
            merges[branch] = value
    return {
        branch: (remote, merges[branch])
        for branch, remote in remotes.items()
        if remote and branch in merges and merges[branch]
    }


def _split_branch_config_key(key: str) -> tuple[str | None, str]:
    if not key.startswith("branch."):
        return None, ""
    branch, dot, field = key.removeprefix("branch.").rpartition(".")
    field = field.lower()
    if not dot or not branch or field not in ("remote", "merge"):
        return None, ""
    return branch, field


def _branch_records(repo: Path) -> list[tuple[str, str, str, str, str, str]]:
    """Return raw local branch fields from one ``for-each-ref`` pass.

    Git fails when formatting a date atom for a ref whose commit object is
    missing. In that case, repeat the pass without the date and resolve ages per
    ref so the broken branch still lists and the others keep their age.
    """
    proc = run_git(
        repo,
        "for-each-ref",
        f"--format={BRANCH_REF_FORMAT}",
        "refs/heads/",
    )
    if proc.returncode == 0:
        return _parse_ref_records(proc.stdout)
    proc = run_git(
        repo,
        "for-each-ref",
        f"--format={BRANCH_REF_FORMAT_WITHOUT_DATE}",
        "refs/heads/",
        check=True,
    )
    records = _parse_ref_records(proc.stdout)
    return [
        (
            ref,
            upstream_ref,
            remote_name,
            remote_merge,
            track,
            _last_commit_relative(repo, ref),
        )
        for ref, upstream_ref, remote_name, remote_merge, track, _ in records
    ]


def _parse_ref_records(stdout: str) -> list[tuple[str, str, str, str, str, str]]:
    records: list[tuple[str, str, str, str, str, str]] = []
    for line in stdout.splitlines():
        if not line:
            continue
        fields = line.split("\0")
        if len(fields) != BRANCH_REF_FIELD_COUNT:
            continue
        ref, upstream_ref, remote_name, remote_merge, track, last_commit_rel = fields
        if not ref.startswith("refs/heads/"):
            continue
        records.append(
            (
                ref,
                upstream_ref,
                remote_name,
                remote_merge,
                track,
                last_commit_rel,
            )
        )
    return records


def _recorded_upstream(
    branch: str,
    upstream_ref: str,
    remote_name: str,
    remote_merge: str,
    configured: dict[str, tuple[str, str]],
) -> tuple[str | None, str | None, bool]:
    if upstream_ref and remote_name and remote_merge:
        remote, merge_ref = remote_name, remote_merge
    else:
        remote, merge_ref = configured.get(branch, (None, None))
        if not remote or not merge_ref:
            return None, None, False
    if remote == ".":
        short = merge_ref.removeprefix("refs/heads/")
        resolved = upstream_ref or f"refs/heads/{short}"
        return remote, resolved, True
    short = merge_ref.removeprefix("refs/heads/")
    return remote, f"{remote}/{short}", False


def _upstream_gone(
    repo: Path,
    upstream_ref: str,
    upstream: str | None,
    track: str,
) -> bool:
    if upstream is None:
        return False
    if track == GONE_TRACK:
        return True
    if upstream_ref:
        return False
    return not _ref_exists(repo, upstream)


def _parse_track(track: str) -> tuple[int, int]:
    """Parse ``%(upstream:track)`` into ``(ahead, behind)``, or ``(0, 0)``."""
    if not track or track == GONE_TRACK:
        return 0, 0
    if not (track.startswith("[") and track.endswith("]")):
        return 0, 0
    counts = {"ahead": 0, "behind": 0}
    seen: set[str] = set()
    for part in track[1:-1].split(","):
        label, separator, raw = part.strip().partition(" ")
        if (
            not separator
            or label not in counts
            or label in seen
            or not raw.isascii()
            or not raw.isdigit()
        ):
            return 0, 0
        seen.add(label)
        counts[label] = int(raw)
    return counts["ahead"], counts["behind"]


def _last_commit_relative(repo: Path, ref: str) -> str:
    proc = run_git(repo, "log", "-1", "--format=%cr", ref)
    return proc.stdout.strip() if proc.returncode == 0 else ""
