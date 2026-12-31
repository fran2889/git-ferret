# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only

"""Tests for fetch, base ref resolution, and local branch listing."""

from typing import TYPE_CHECKING

import pytest

from git_ferret import gitops
from git_ferret.gitcmd import CompletedProcess, GitUnavailableError
from git_ferret.gitops import (
    _has_fetch_target,  # pyright: ignore[reportPrivateUsage]
    base_ref_is_remote,
    fetch_all,
    fetch_head_mtime,
    list_branches,
    refs_updated_at,
    resolve_base_ref,
    stash_entries,
    tree_hash,
)
from tests.helpers import (
    add_branch_with_missing_commit,
    clone_local,
    commit,
    make_repo,
    run,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_resolve_base_ref_falls_back_to_local(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    assert resolve_base_ref(repo) == "main"


def test_resolve_base_ref_prefers_origin(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    clone = clone_local(src, tmp_path / "clone")
    assert resolve_base_ref(clone) == "origin/main"


def test_resolve_base_ref_prefers_origin_over_stale_local(tmp_path: Path):
    # The base must be the branch the remote actually has. A stale local main
    # would report a live remote branch as safe to delete.
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    clone = clone_local(src, tmp_path / "clone")
    (src / "f.txt").write_text("a\nb\n")
    commit(src, "advance")
    fetch_all(clone)
    assert resolve_base_ref(clone) == "origin/main"
    assert tree_hash(clone, "origin/main") != tree_hash(clone, "main")


def test_resolve_base_ref_prefers_origin_master(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    run(src, "branch", "-m", "main", "master")
    clone = clone_local(src, tmp_path / "clone")
    assert resolve_base_ref(clone) == "origin/master"


def test_resolve_base_ref_none_when_absent(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "-m", "main", "trunk")
    assert resolve_base_ref(repo) is None


def test_base_ref_is_remote():
    assert base_ref_is_remote("origin/main") is True
    assert base_ref_is_remote("main") is False
    assert base_ref_is_remote(None) is False


def test_fetch_failure_is_not_fatal(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    run(repo, "remote", "add", "origin", "/nonexistent/path.git")
    assert fetch_all(repo) == (False, None)


def test_has_fetch_target_is_false_for_a_local_only_repository(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    assert _has_fetch_target(repo) is False


def test_has_fetch_target_is_true_for_an_active_remote(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    run(repo, "remote", "add", "origin", "https://example.invalid/origin.git")
    assert _has_fetch_target(repo) is True


def test_has_fetch_target_is_false_when_every_remote_is_skipped(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    run(repo, "remote", "add", "origin", "https://example.invalid/origin.git")
    run(repo, "remote", "add", "mirror", "https://example.invalid/mirror.git")
    run(repo, "config", "remote.origin.skipFetchAll", "true")
    run(repo, "config", "remote.mirror.skipDefaultUpdate", "true")
    assert _has_fetch_target(repo) is False


def test_has_fetch_target_is_true_when_one_remote_is_still_active(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    run(repo, "remote", "add", "origin", "https://example.invalid/origin.git")
    run(repo, "remote", "add", "mirror", "https://example.invalid/mirror.git")
    run(repo, "config", "remote.origin.skipFetchAll", "true")
    run(repo, "config", "remote.mirror.skipFetchAll", "false")
    assert _has_fetch_target(repo) is True


def test_has_fetch_target_honours_the_last_duplicate_skip_setting(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    run(repo, "remote", "add", "origin", "https://example.invalid/origin.git")
    # Git maps both names to the same setting, so the last one written wins.
    run(repo, "config", "remote.origin.skipFetchAll", "true")
    run(repo, "config", "remote.origin.skipDefaultUpdate", "false")
    assert _has_fetch_target(repo) is True


def test_fetch_all_does_not_swallow_a_missing_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # A git that cannot run is an environment failure, not a failed fetch: it
    # has to reach the run boundary so the CLI exits 2 instead of claiming every
    # repository was merely stale.
    def missing(*_args: object, **_kwargs: object) -> None:
        raise GitUnavailableError("cannot run git")

    monkeypatch.setattr("git_ferret.gitops.run_git", missing)
    with pytest.raises(GitUnavailableError):
        fetch_all(tmp_path)


def test_fetch_success_records_fetch_head_mtime(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    clone = clone_local(src, tmp_path / "clone")
    result = fetch_all(clone)
    assert result is not None
    ok, when = result
    assert ok is True
    assert when is not None
    assert fetch_head_mtime(clone) is not None


def test_fetch_head_mtime_none_before_any_fetch(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    assert fetch_head_mtime(repo) is None


def test_refs_updated_at_is_timezone_aware(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / ".git" / "FETCH_HEAD").write_text("abc\t\tbranch 'main' of /tmp/src\n")
    updated = refs_updated_at(repo)
    assert updated is not None
    assert updated.tzinfo is not None


def test_list_branches_marks_deleted_upstream(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "gone-branch")
    run(repo, "update-ref", "refs/remotes/origin/keep", "main")
    run(repo, "config", "branch.gone-branch.remote", "origin")
    run(repo, "config", "branch.gone-branch.merge", "refs/heads/gone-branch")
    run(repo, "update-ref", "-d", "refs/remotes/origin/keep")
    branches = {b.name: b for b in list_branches(repo)}
    assert branches["gone-branch"].upstream_gone is True


def test_deleted_upstream_fallback_skips_the_branch_itself(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "master")
    (repo / "f.txt").write_text("a\nlocal\n")
    commit(repo, "local work")
    run(repo, "config", "branch.main.remote", "origin")
    run(repo, "config", "branch.main.merge", "refs/heads/main")
    branch = {b.name: b for b in list_branches(repo)}["main"]
    assert branch.upstream_gone is True
    assert branch.ahead == 1


def test_list_branches_reports_ahead_when_unpushed(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    run(src, "branch", "feat")
    clone = clone_local(src, tmp_path / "clone")
    # A clone has only the default branch locally, so create it and commit
    # there: the work then exists nowhere on the remote.
    run(clone, "checkout", "-b", "feat", "origin/feat")
    (clone / "f.txt").write_text("a\nb\n")
    commit(clone, "local work")
    branches = {b.name: b for b in list_branches(clone)}
    assert branches["feat"].ahead == 1
    assert branches["feat"].has_upstream is True


def test_list_branches_reports_behind_when_remote_moved(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    run(src, "branch", "feat")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "checkout", "-b", "feat", "origin/feat")
    # The remote's `feat` must move, or there is nothing to be behind.
    run(src, "checkout", "feat")
    (src / "f.txt").write_text("a\nremote\n")
    commit(src, "remote work")
    run(src, "checkout", "main")
    fetch_all(clone)
    branches = {b.name: b for b in list_branches(clone)}
    assert branches["feat"].behind == 1
    assert branches["feat"].ahead == 0


def test_list_branches_counts_multiple_commits_ahead_and_behind(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    run(src, "branch", "feat")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "checkout", "-b", "feat", "origin/feat")
    for index in range(3):
        (clone / f"local-{index}.txt").write_text(f"{index}\n")
        commit(clone, f"local {index}")
    run(src, "checkout", "feat")
    for index in range(2):
        (src / f"remote-{index}.txt").write_text(f"{index}\n")
        commit(src, f"remote {index}")
    run(src, "checkout", "main")
    fetch_all(clone)
    branch = {b.name: b for b in list_branches(clone)}["feat"]
    assert branch.ahead == 3
    assert branch.behind == 2


def test_list_branches_counts_ahead_when_the_remote_section_is_missing(
    tmp_path: Path,
):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "update-ref", "refs/remotes/origin/main", "main")
    (repo / "f.txt").write_text("a\nlocal\n")
    commit(repo, "local work")
    run(repo, "config", "branch.main.remote", "origin")
    run(repo, "config", "branch.main.merge", "refs/heads/main")
    branch = {b.name: b for b in list_branches(repo)}["main"]
    assert branch.upstream_gone is False
    assert branch.ahead == 1


def test_branch_with_unreadable_history_has_no_ahead_behind(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "update-ref", "refs/remotes/origin/main", "main")
    run(repo, "config", "branch.ghost.remote", "origin")
    run(repo, "config", "branch.ghost.merge", "refs/heads/main")
    add_branch_with_missing_commit(repo, "ghost")
    branch = {b.name: b for b in list_branches(repo)}["ghost"]
    assert branch.upstream_gone is False
    assert branch.ahead == 0
    assert branch.behind == 0


def test_deleted_upstream_without_a_base_ref_has_no_ahead_behind(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "-m", "main", "trunk")
    run(repo, "branch", "feat")
    run(repo, "config", "branch.feat.remote", "origin")
    run(repo, "config", "branch.feat.merge", "refs/heads/feat")
    branch = {b.name: b for b in list_branches(repo)}["feat"]
    assert branch.upstream_gone is True
    assert branch.ahead == 0
    assert branch.behind == 0


@pytest.mark.parametrize(
    "stdout",
    ["1\n", "1 2 3\n", "one two\n"],
    ids=["one-field", "three-fields", "non-numeric"],
)
def test_list_branches_treats_malformed_rev_list_output_as_zero_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stdout: str
):
    # Git always prints two integer counts for a valid range, so replace the
    # output of the real command to exercise the parser guard.
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "gone-branch")
    run(repo, "config", "branch.gone-branch.remote", "origin")
    run(repo, "config", "branch.gone-branch.merge", "refs/heads/gone-branch")
    real_run_git = gitops.run_git

    def malformed(repo_arg: Path, *args: str, check: bool = False) -> CompletedProcess:
        proc = real_run_git(repo_arg, *args, check=check)
        if args[:1] == ("rev-list",):
            proc.stdout = stdout
        return proc

    monkeypatch.setattr(gitops, "run_git", malformed)
    branch = {b.name: b for b in list_branches(repo)}["gone-branch"]
    assert branch.upstream_gone is True
    assert branch.ahead == 0
    assert branch.behind == 0


@pytest.mark.parametrize(
    "track",
    [
        "garbage",
        "[ahead]",
        "[ahead one]",
        "[ahead 1, behind]",
        "[ahead 1, ahead 2]",
        "[sideways 1]",
    ],
    ids=[
        "no-brackets",
        "missing-count",
        "non-numeric",
        "missing-behind-count",
        "duplicate-label",
        "unknown-label",
    ],
)
def test_list_branches_treats_malformed_track_output_as_zero_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, track: str
):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "update-ref", "refs/remotes/origin/main", "main")
    run(repo, "remote", "add", "origin", "https://example.invalid/origin.git")
    run(repo, "config", "branch.main.remote", "origin")
    run(repo, "config", "branch.main.merge", "refs/heads/main")
    real_run_git = gitops.run_git

    def malformed(repo_arg: Path, *args: str, check: bool = False) -> CompletedProcess:
        proc = real_run_git(repo_arg, *args, check=check)
        if args[:1] == ("for-each-ref",) and proc.returncode == 0:
            lines: list[str] = []
            for raw_line in proc.stdout.splitlines():
                fields = raw_line.split("\0")
                if len(fields) == 6:
                    fields[4] = track
                    line = "\0".join(fields)
                else:
                    line = raw_line
                lines.append(line)
            proc.stdout = "\n".join(lines) + "\n"
        return proc

    monkeypatch.setattr(gitops, "run_git", malformed)
    branch = {b.name: b for b in list_branches(repo)}["main"]
    assert branch.ahead == 0
    assert branch.behind == 0


def test_list_branches_names_a_branch_that_shares_a_tag_name(tmp_path: Path):
    # %(refname:short) lengthens to heads/feat when a tag also named feat
    # exists, which hides the branch's real name and its configured upstream.
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    run(src, "branch", "feat")
    # A global tag.gpgsign=true would otherwise make this an annotated tag and
    # fail without a message or editor.
    run(src, "tag", "--no-sign", "feat")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "branch", "--track", "feat", "origin/feat")
    run(src, "checkout", "feat")
    (src / "f.txt").write_text("a\nremote\n")
    commit(src, "remote work")
    run(src, "checkout", "main")
    fetch_all(clone)

    branch = {b.name: b for b in list_branches(clone)}["feat"]
    assert branch.remote == "origin"
    assert branch.upstream == "origin/feat"
    assert branch.behind == 1


def test_gone_upstream_branch_still_counts_as_having_an_upstream(tmp_path: Path):
    # A deleted upstream is a different finding from no upstream at all;
    # conflating them would hide the deletion this tool exists to report.
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "gone-branch")
    run(repo, "update-ref", "refs/remotes/origin/keep", "main")
    run(repo, "config", "branch.gone-branch.remote", "origin")
    run(repo, "config", "branch.gone-branch.merge", "refs/heads/gone-branch")
    run(repo, "update-ref", "-d", "refs/remotes/origin/keep")
    branch = {b.name: b for b in list_branches(repo)}["gone-branch"]
    assert branch.has_upstream is True
    assert branch.upstream == "origin/gone-branch"
    assert branch.remote == "origin"


def test_branch_without_upstream_config_is_marked_as_such(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "solo")
    branch = {b.name: b for b in list_branches(repo)}["solo"]
    assert branch.has_upstream is False
    assert branch.upstream_gone is False


def test_list_branches_clean_branch_is_not_ahead(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "clean")
    branches = {b.name: b for b in list_branches(repo)}
    assert branches["clean"].ahead == 0
    assert branches["clean"].behind == 0


def test_list_branches_enumerates_many_branches_without_per_branch_processes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "update-ref", "refs/remotes/origin/main", "main")
    run(repo, "remote", "add", "origin", "https://example.invalid/origin.git")
    run(repo, "config", "branch.main.remote", "origin")
    run(repo, "config", "branch.main.merge", "refs/heads/main")
    for index in range(25):
        name = f"feature-{index}"
        run(repo, "branch", name, "main")
        run(repo, "config", f"branch.{name}.remote", "origin")
        run(repo, "config", f"branch.{name}.merge", "refs/heads/main")
    calls: list[tuple[str, ...]] = []
    real_run_git = gitops.run_git

    def counting(repo_arg: Path, *args: str, check: bool = False) -> CompletedProcess:
        calls.append(args)
        return real_run_git(repo_arg, *args, check=check)

    monkeypatch.setattr(gitops, "run_git", counting)
    branches = list_branches(repo)
    assert len(branches) == 26
    commands = [args[0] for args in calls]
    assert commands.count("for-each-ref") == 1
    assert "rev-list" not in commands
    assert "log" not in commands
    assert sum(1 for command in commands if command == "config") <= 1
    assert len(calls) <= 3


def test_list_branches_tracks_a_local_upstream(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "feat")
    run(repo, "branch", "--set-upstream-to=main", "feat")
    branch = {b.name: b for b in list_branches(repo)}["feat"]
    assert branch.remote == "."
    assert branch.upstream == "refs/heads/main"
    assert branch.upstream_is_local is True
    assert branch.upstream_gone is False
    assert branch.has_upstream is True


@pytest.mark.parametrize(
    ("ahead", "behind"),
    [(0, 0), (1, 0), (3, 0), (0, 1), (0, 2), (2, 1)],
    ids=[
        "identical",
        "one-ahead",
        "many-ahead",
        "one-behind",
        "many-behind",
        "diverged",
    ],
)
def test_list_branches_counts_commits_against_a_local_upstream(
    tmp_path: Path, ahead: int, behind: int
):
    repo = make_repo(tmp_path / "r")
    (repo / "base.txt").write_text("base\n")
    commit(repo, "base")
    run(repo, "checkout", "-b", "feat")
    for index in range(ahead):
        (repo / f"feat-{index}.txt").write_text(f"{index}\n")
        commit(repo, f"feat {index}")
    run(repo, "checkout", "main")
    for index in range(behind):
        (repo / f"main-{index}.txt").write_text(f"{index}\n")
        commit(repo, f"main {index}")
    run(repo, "branch", "--set-upstream-to=main", "feat")
    branch = {b.name: b for b in list_branches(repo)}["feat"]
    assert branch.upstream_is_local is True
    assert branch.upstream_gone is False
    assert branch.ahead == ahead
    assert branch.behind == behind


def test_list_branches_reads_local_upstream_counts_from_the_single_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    repo = make_repo(tmp_path / "r")
    (repo / "base.txt").write_text("base\n")
    commit(repo, "base")
    base = run(repo, "rev-parse", "main").stdout.strip()
    (repo / "main.txt").write_text("main\n")
    commit(repo, "main work")
    run(repo, "checkout", "-b", "ahead")
    for index in range(2):
        (repo / f"ahead-{index}.txt").write_text(f"{index}\n")
        commit(repo, f"ahead {index}")
    run(repo, "branch", "behind", base)
    run(repo, "checkout", "-b", "diverged", base)
    (repo / "diverged.txt").write_text("diverged\n")
    commit(repo, "diverged work")
    run(repo, "branch", "same", "main")
    for name in ("ahead", "behind", "diverged", "same"):
        run(repo, "branch", "--set-upstream-to=main", name)

    calls: list[tuple[str, ...]] = []
    real_run_git = gitops.run_git

    def counting(repo_arg: Path, *args: str, check: bool = False) -> CompletedProcess:
        calls.append(args)
        return real_run_git(repo_arg, *args, check=check)

    monkeypatch.setattr(gitops, "run_git", counting)
    branches = {b.name: b for b in list_branches(repo)}
    commands = [args[0] for args in calls]
    assert commands.count("for-each-ref") == 1
    assert "rev-list" not in commands
    assert len(calls) <= 3
    assert branches["same"].ahead == 0
    assert branches["same"].behind == 0
    assert branches["ahead"].ahead == 2
    assert branches["ahead"].behind == 0
    assert branches["behind"].ahead == 0
    assert branches["behind"].behind == 1
    assert branches["diverged"].ahead == 1
    assert branches["diverged"].behind == 1


def test_list_branches_marks_a_deleted_local_upstream(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "topic")
    run(repo, "checkout", "-b", "feat")
    (repo / "feat.txt").write_text("feat\n")
    commit(repo, "feat work")
    run(repo, "branch", "--set-upstream-to=topic", "feat")
    run(repo, "checkout", "main")
    run(repo, "branch", "-D", "topic")
    branch = {b.name: b for b in list_branches(repo)}["feat"]
    assert branch.remote == "."
    assert branch.upstream == "refs/heads/topic"
    assert branch.upstream_is_local is True
    assert branch.upstream_gone is True
    assert branch.has_upstream is True
    assert branch.ahead == 1


def test_list_branches_carries_last_commit_age(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    branches = {b.name: b for b in list_branches(repo)}
    assert "ago" in branches["main"].last_commit_rel


def test_stash_entries_empty_for_clean_repo(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    assert stash_entries(repo) == []


def test_tree_hash_is_none_for_a_ref_that_does_not_exist(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    assert tree_hash(repo, "refs/heads/nope") is None


def test_tree_hash_is_none_for_an_empty_ref(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    assert tree_hash(repo, "HEAD") is None


def test_a_branch_whose_commit_is_gone_still_lists_without_an_age(tmp_path: Path):
    # Git lists the branch; `git log` on it does not work. The branch is still
    # worth reporting, just without a "last commit" age to claim.
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    add_branch_with_missing_commit(repo, "ghost")
    branches = {b.name: b for b in list_branches(repo)}
    assert "ghost" in branches
    assert branches["ghost"].last_commit_rel == ""
    assert "ago" in branches["main"].last_commit_rel
