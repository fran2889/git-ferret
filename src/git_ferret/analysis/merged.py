# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only

"""The merge test: whether a branch's changes are already in the base branch.

This is deliberately *not* decided by commit history. Ancestry-based checks are
wrong in both directions: a squash-merged or rebase-merged branch is not an
ancestor of main and is reported "not merged" when it is fully merged, while a
branch merged and later reverted stays an ancestor and is reported "merged".

The test instead asks the behavioural question directly, by performing a real
three-way merge in memory and comparing the resulting tree to the base tree.
``git merge-tree --write-tree`` does this without touching a worktree, an index,
or a ref.

Known limitation: a branch merged and then reverted still reports MERGED, since
the revert does not remove ancestry and the merge genuinely is a no-op. This is
accepted rather than worked around; the report states the reason inline so the
user can judge it.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path

from git_ferret.gitcmd import run_git, run_git_text
from git_ferret.gitops import tree_hash
from git_ferret.models import CONFLICT_EXIT, MERGED_EXIT

REMOTE_REF_FIELDS = 5
# A leading NUL starts each record so splitting on NUL cannot be broken by line
# separators in an author name. Git's newline after each record lands on the
# numeric timestamp field, where ``int`` ignores it.
REMOTE_REF_FORMAT = (
    "%00%(refname)%00%(committerdate:relative)"
    "%00%(authorname)%00%(authoremail)%00%(committerdate:unix)"
)


@dataclass(frozen=True)
class RemoteBranchInfo:
    """A remote-tracking branch and its tip commit metadata."""

    ref: str
    last_commit_rel: str = ""
    last_commit_author: str = ""
    last_commit_date: date | None = None


class MergeVerdict(StrEnum):
    """The outcome of applying *branch* to *base_ref*."""

    MERGED = "MERGED"
    NOT_MERGED = "NOT_MERGED"
    CONFLICTS = "CONFLICTS"
    UNKNOWN = "UNKNOWN"


def merge_verdict(repo: Path, base_ref: str, branch_ref: str) -> MergeVerdict:
    """Whether applying *branch_ref* to *base_ref* would change anything.

    The three failure modes are distinguished by exit code rather than by
    parsing prose: 0 is a clean merge, 1 lists conflicting hunks, and 128 is a
    refusal with no merge base. Collapsing every non-zero into "conflicts"
    would confidently mislabel an unrelated-history repository.

    A shallow repository is not short-circuited to UNKNOWN: a shallow clone may
    still hold the merge base for a given pair, and throwing that away would
    discard a real answer. The merge is attempted, and only a genuine failure
    becomes UNKNOWN.
    """
    proc = run_git(repo, "merge-tree", "--write-tree", base_ref, branch_ref)
    if proc.returncode == MERGED_EXIT:
        result_tree = _first_tree_line(proc.stdout)
        if result_tree is None:
            return MergeVerdict.UNKNOWN
        base_tree = tree_hash(repo, base_ref)
        if base_tree is None:
            return MergeVerdict.UNKNOWN
        return (
            MergeVerdict.MERGED if result_tree == base_tree else MergeVerdict.NOT_MERGED
        )
    if proc.returncode == CONFLICT_EXIT:
        # A genuine conflict prints the merged tree and then the conflicted
        # paths. A ref that cannot be resolved, the usual case in a shallow
        # clone, also exits 1 but prints nothing at all, and calling that a
        # conflict would fabricate a verdict about a branch we could not read.
        if proc.stdout.strip():
            return MergeVerdict.CONFLICTS
        return MergeVerdict.UNKNOWN
    return MergeVerdict.UNKNOWN


def _first_tree_line(output: str) -> str | None:
    """First non-blank tree line from a clean ``merge-tree`` output, or None."""
    lines = output.strip().splitlines()
    if not lines:
        return None
    return lines[0].strip() or None


def configured_remote_names(repo: Path) -> list[str]:
    """Names of the remotes configured in *repo*."""
    output = run_git_text(repo, "remote")
    return [line.strip() for line in output.splitlines() if line.strip()]


def _parse_fetch_refspec(refspec: str) -> tuple[str, str] | None:
    """``(source, destination)`` of a fetch refspec, or ``None`` without one."""
    source, separator, destination = refspec.removeprefix("+").partition(":")
    if not separator or not source or not destination:
        return None
    return source, destination


def _destination_matches(ref: str, destination: str) -> bool:
    """Whether *ref* falls under a refspec *destination* pattern."""
    prefix, wildcard, suffix = destination.partition("*")
    if not wildcard:
        return ref == destination
    return (
        ref.startswith(prefix)
        and ref.endswith(suffix)
        and len(ref) > len(prefix) + len(suffix)
    )


def _fetch_destinations(
    repo: Path, remote_names: Iterable[str]
) -> list[tuple[str, bool]]:
    """Fetch destinations paired with whether they are sourced from heads."""
    destinations: list[tuple[str, bool]] = []
    for name in remote_names:
        proc = run_git(repo, "config", "--get-all", f"remote.{name}.fetch")
        refspecs = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        if proc.returncode != 0 or not refspecs:
            refspecs = [f"+refs/heads/*:refs/remotes/{name}/*"]
        for refspec in refspecs:
            parsed = _parse_fetch_refspec(refspec)
            if parsed is None:
                continue
            source, destination = parsed
            destinations.append((destination, source.startswith("refs/heads/")))
    return destinations


def remote_branch_infos(
    repo: Path, remote_names: Iterable[str] | None = None
) -> list[RemoteBranchInfo]:
    """Every remote-tracking branch ref with its tip commit metadata.

    Only refs under a fetch destination whose source is in ``refs/heads/`` are
    listed. Orphan refs with no owning remote, and refs fetched from namespaces
    such as ``refs/pull/``, are tracking refs rather than remote branches and
    must not be reported as deletable branches. A ref that any configured
    refspec maps from a non-head namespace is excluded as ambiguous.

    One ``for-each-ref`` pass supplies the ref names and the age, author, and
    committer date together, so adding metadata or the ``--since`` filter does
    not add a git call per branch.

    *remote_names* overrides the configured remotes read from *repo*, so a
    caller that already resolved them does not query them twice.

    Full ref names are used deliberately: ``%(refname:short)`` renders
    ``refs/remotes/origin/HEAD`` as bare ``origin``, which is indistinguishable
    from a remote named "origin" and would appear as a phantom branch.

    The ``HEAD`` symref is dropped: it points at the default branch rather than
    being a branch of its own.
    """
    names = remote_names if remote_names is not None else configured_remote_names(repo)
    destinations = _fetch_destinations(repo, names)
    output = run_git_text(
        repo,
        "for-each-ref",
        f"--format={REMOTE_REF_FORMAT}",
        "refs/remotes/",
    )
    infos: list[RemoteBranchInfo] = []
    for raw_ref, age, author_name, author_email, stamp in _parse_remote_ref_records(
        output
    ):
        ref = raw_ref.strip()
        if not ref or ref.endswith("/HEAD"):
            continue
        matches = [
            from_heads
            for destination, from_heads in destinations
            if _destination_matches(ref, destination)
        ]
        if not matches or not all(matches):
            continue
        infos.append(
            RemoteBranchInfo(
                ref=ref.removeprefix("refs/remotes/"),
                last_commit_rel=age.strip(),
                last_commit_author=_format_author(author_name, author_email),
                last_commit_date=_parse_commit_date(stamp),
            )
        )
    return infos


def _parse_remote_ref_records(
    output: str,
) -> list[tuple[str, str, str, str, str]]:
    """Split one ``for-each-ref`` output into NUL-delimited ref records.

    Each record starts with a NUL, so line separators inside author metadata do
    not shift field boundaries. Git's newline after a record stays on the final
    timestamp field, which :func:`int` ignores.
    """
    tokens = output.removeprefix("\0").split("\0")
    records: list[tuple[str, str, str, str, str]] = []
    for index in range(0, len(tokens), REMOTE_REF_FIELDS):
        fields = tokens[index : index + REMOTE_REF_FIELDS]
        if len(fields) != REMOTE_REF_FIELDS:
            break
        ref, age, author_name, author_email, stamp = fields
        records.append((ref, age, author_name, author_email, stamp))
    return records


def _format_author(name: str, email: str) -> str:
    """``Name <email>`` from for-each-ref author fields on one line."""
    clean_name = " ".join(name.split())
    clean_email = " ".join(email.split())
    return f"{clean_name} {clean_email}".strip()


def _parse_commit_date(stamp: str) -> date | None:
    """Committer date in local wall time from a unix timestamp, or ``None``."""
    try:
        timestamp = int(stamp)
    except ValueError:
        return None
    return datetime.fromtimestamp(timestamp, tz=UTC).astimezone().date()


def remote_branches(repo: Path, remote_names: Iterable[str] | None = None) -> list[str]:
    """Every remote-tracking branch ref mapped from a remote's fetch refspecs.

    Same refspec filtering and ``HEAD`` exclusion as
    :func:`remote_branch_infos`, which carries the commit metadata as well.
    """
    return [info.ref for info in remote_branch_infos(repo, remote_names)]


def commits_in_range(repo: Path, base_ref: str, branch_ref: str) -> list[str]:
    """``Name <email>`` for commits in ``base_ref..branch_ref``.

    The range is essential. Scanning full reachability would match nearly every
    branch in the repository, because the user's own commits live in the base
    branch's history and are therefore reachable from all of them.
    """
    output = run_git_text(
        repo, "log", "--format=%an <%ae>", f"{base_ref}..{branch_ref}"
    )
    return [line.strip() for line in output.splitlines() if line.strip()]


def split_remote_ref(
    ref: str, remote_names: Iterable[str] = ()
) -> tuple[str | None, str]:
    """Split a remote-tracking ref into its remote and branch parts.

    When *remote_names* is given, the longest configured remote name that
    prefixes *ref* wins, so a remote named ``team/origin`` is not split at the
    first slash. Without a configured match the first path segment is assumed to
    be the remote, which keeps display names working for unconfigured refs.
    """
    configured = sorted((name for name in remote_names if name), key=len, reverse=True)
    for name in configured:
        prefix = f"{name}/"
        if ref.startswith(prefix):
            return name, ref.removeprefix(prefix)
    if "/" in ref:
        remote, _, branch = ref.partition("/")
        return remote, branch
    return None, ref
