# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only

"""Remote branch enumeration, filtering, and the safe-to-delete verdict.

Two subcommands share this enumeration. ``remote`` answers "which remote branches match
X" and does not judge deletion safety at all; ``merged`` adds the merge verdict and the
gate that keeps a live branch out of the deletable set.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from git_ferret.analysis.local import NO_BASE_REASON, branch_status_is_clean
from git_ferret.analysis.merged import (
    MergeVerdict,
    RemoteBranchInfo,
    commits_in_range,
    configured_remote_names,
    merge_verdict,
    remote_branch_infos,
    split_remote_ref,
)
from git_ferret.config import Config, identity_matches, split_identities
from git_ferret.gitops import (
    base_ref_is_remote,
    list_branches,
    refs_updated_at,
)
from git_ferret.models import Finding, RepoReport, Status

if TYPE_CHECKING:
    from datetime import date
    from pathlib import Path

_STATUS_FOR_VERDICT = {
    # `merged` only ever iterates remote refs, so every branch it lists is
    # already pushed. Calling an unmerged remote branch "[NOT PUSHED]" would
    # tell the user they have unpushed work, which is a different claim.
    MergeVerdict.NOT_MERGED: Status.NOT_MERGED,
    MergeVerdict.CONFLICTS: Status.CONFLICTS,
    MergeVerdict.UNKNOWN: Status.UNKNOWN,
}

# The statuses a non-merged verdict maps to. Quiet filtering reads this rather
# than repeating the statuses, so adding a verdict cannot leave it visible in a
# `merged --quiet` section by omission.
UNMERGED_STATUSES: frozenset[Status] = frozenset(_STATUS_FOR_VERDICT.values())


@dataclass(frozen=True)
class BranchFilters:
    """Filters shared by ``remote`` and ``merged``, combined with AND."""

    identities: list[str] = field(default_factory=list[str])
    branch_filter: str | list[str] | None = None
    since: date | None = None


def local_branch_unpushed_map(repo: Path) -> dict[str, bool]:
    """``{branch: holds unpushed work}`` for every local branch, in one pass.

    Taken once per run rather than per candidate: re-listing branches for each
    remote branch is quadratic, and the branches this tool reports are exactly
    the merged ones, so the cost lands on the hot path.

    "Unpushed" is the negation of a clean branch, which includes a branch with
    no upstream at all. Such a branch has no ``ahead`` count (there is nothing
    to compare against) but still holds work that exists nowhere on the remote,
    which is precisely what this gate exists to protect.
    """
    return {b.name: not branch_status_is_clean(b) for b in list_branches(repo)}


def _candidate_refs(
    repo: Path,
    config: Config,
    base_ref: str | None,
    remote_names: list[str],
) -> list[RemoteBranchInfo]:
    """Remote branches worth analysing, with their tip commit metadata.

    Excludes the base ref itself and ``main``/``master`` **on the base's own remote**. A
    second remote's ``main`` is a different branch, often a fork's trunk and exactly the
    kind of divergence worth reporting, so it must not be dropped just because its short
    name is "main".
    """
    base_remote = split_remote_ref(base_ref, remote_names)[0] if base_ref else None
    candidates: list[RemoteBranchInfo] = []
    for branch in remote_branch_infos(repo, remote_names):
        remote, name = split_remote_ref(branch.ref, remote_names)
        if base_ref is not None and branch.ref == base_ref:
            continue
        if name in ("main", "master") and remote == base_remote:
            continue
        # For remote scans the whitelist is absolute: ignored entirely.
        if config.is_whitelisted(name):
            continue
        candidates.append(branch)
    return candidates


def _passes_filters(
    repo: Path,
    branch: RemoteBranchInfo,
    base_ref: str,
    filters: BranchFilters,
) -> bool:
    """Apply OR within branch patterns and AND with the date and author filters.

    Branch patterns match case-insensitively, so ``--branch abc`` finds
    ``origin/ABC-123``. Author matching is case-insensitive too, in
    :func:`git_ferret.config.identity_matches`. A branch whose last commit falls on the
    ``--since`` date is included, and one that predates it is excluded; the date is the
    tip commit's committer date in local wall time.
    """
    patterns = split_identities(
        [filters.branch_filter]
        if isinstance(filters.branch_filter, str)
        else filters.branch_filter or []
    )
    folded_ref = branch.ref.casefold()
    if patterns and not any(pattern.casefold() in folded_ref for pattern in patterns):
        return False
    if filters.since is not None:
        commit_date = branch.last_commit_date
        if commit_date is None or commit_date < filters.since:
            return False
    if filters.identities:
        # The range matters: the user's commits sit in the base history and are
        # therefore reachable from every branch.
        authors = commits_in_range(repo, base_ref, branch.ref)
        if not identity_matches(authors, filters.identities):
            return False
    return True


def _new_report(repo: Path, base_ref: str | None) -> RepoReport:
    report = RepoReport(path=repo, base_ref=base_ref)
    # The age of the last successful fetch, so a stale answer is visibly stale;
    # whether this run attempted or failed a fetch is the caller's to record.
    report.fetched_at = refs_updated_at(repo)
    if base_ref is None:
        report.skipped_reason = NO_BASE_REASON
        report.findings.append(
            Finding(
                branch=repo.name,
                status=Status.NO_BASE,
                detail=NO_BASE_REASON,
            )
        )
    return report


def analyse_remote(
    repo: Path,
    config: Config,
    base_ref: str | None,
    filters: BranchFilters,
) -> RepoReport:
    """List remote branches matching the filters, without a deletion verdict."""
    report = _new_report(repo, base_ref)
    if base_ref is None:
        return report

    remote_names = configured_remote_names(repo)
    for branch in _candidate_refs(repo, config, base_ref, remote_names):
        if not _passes_filters(repo, branch, base_ref, filters):
            continue
        report.findings.append(
            Finding(
                branch=branch.ref,
                status=Status.OK,
                detail=_with_commit_info("remote branch", branch),
            )
        )
    return report


def analyse_merged_candidates(
    repo: Path,
    config: Config,
    base_ref: str | None,
    filters: BranchFilters,
) -> RepoReport:
    """Remote branches, each marked a deletion candidate or not.

    Merged-ness and deletability are separate claims, so they get separate markers. A
    branch is a candidate when the merge is clean *and* no same-named local branch holds
    unpushed work; the first is the merge test, the second is the gate. Both merged
    outcomes are reported, because a branch that is merged and must be kept is exactly
    the one a reader needs to see and not delete.
    """
    report = _new_report(repo, base_ref)
    if base_ref is None:
        return report

    unpushed = local_branch_unpushed_map(repo)
    remote_names = configured_remote_names(repo)

    for branch in _candidate_refs(repo, config, base_ref, remote_names):
        if not _passes_filters(repo, branch, base_ref, filters):
            continue

        verdict = merge_verdict(repo, base_ref, branch.ref)
        _remote, name = split_remote_ref(branch.ref, remote_names)

        if verdict is not MergeVerdict.MERGED:
            report.findings.append(
                Finding(
                    branch=branch.ref,
                    status=_STATUS_FOR_VERDICT[verdict],
                    detail=_with_commit_info(_detail_for(verdict), branch),
                )
            )
            continue

        if unpushed.get(name, False):
            report.findings.append(
                Finding(
                    branch=branch.ref,
                    status=Status.UNSAFE_TO_DELETE,
                    detail=_with_commit_info(
                        f"merged into {base_ref}, but local '{name}' "
                        "has unpushed changes",
                        branch,
                    ),
                )
            )
            continue

        report.findings.append(
            Finding(
                branch=branch.ref,
                status=Status.SAFE_TO_DELETE,
                detail=_with_commit_info(_safe_detail(base_ref), branch),
                # A safe-to-delete claim resting on a local base ref is weaker
                # than one resting on the remote's, and is marked as such. This
                # is the one place a status is not quite the verdict.
                emoji=(
                    Status.SAFE_TO_DELETE.emoji
                    if base_ref_is_remote(base_ref)
                    else Status.UNKNOWN.emoji
                ),
            )
        )
    return report


def _safe_detail(base_ref: str | None) -> str:
    """Why the branch is safe, flagging the lower-confidence local fallback.

    Comparing against a local base ref is a weaker claim than comparing against the
    remote's: the local copy may lag the server, and a branch the server already has
    would then look unmerged. That fallback is called out rather than presented with the
    same confidence as a remote comparison.
    """
    if base_ref_is_remote(base_ref):
        return f"safe to delete: merged into {base_ref}, no unpushed local changes"
    return (
        f"merged into local {base_ref} (no remote ref to compare against), "
        "verify against the remote before deleting"
    )


def _detail_for(verdict: MergeVerdict) -> str:
    if verdict is MergeVerdict.CONFLICTS:
        return "conflicts with base branch"
    if verdict is MergeVerdict.UNKNOWN:
        return "cannot determine (no merge base, or shallow clone)"
    return "not merged"


def _with_commit_info(detail: str, branch: RemoteBranchInfo) -> str:
    """Append the tip commit's age and author to *detail*."""
    age = branch.last_commit_rel
    author = branch.last_commit_author
    if age and author:
        info = f"last commit {age} by {author}"
    elif age:
        info = f"last commit {age}"
    elif author:
        info = f"last commit by {author}"
    else:
        return detail
    return f"{detail} · {info}"
