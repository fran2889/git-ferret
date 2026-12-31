# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only

"""Tests for local branch and worktree analysis."""

import os
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from git_ferret.analysis.local import analyse_local
from git_ferret.config import Config
from git_ferret.gitops import resolve_base_ref
from git_ferret.models import Finding, RepoReport, Status
from tests.helpers import (
    add_branch_with_missing_commit,
    clone_local,
    commit,
    make_repo,
    run,
)

if TYPE_CHECKING:
    from collections.abc import Iterator


def _report(repo: Path, config: Config | None = None) -> RepoReport:
    return analyse_local(repo, config or Config(), resolve_base_ref(repo))


def _statuses(rep: RepoReport) -> list[Status]:
    return [f.status for f in rep.findings]


def _cloned_with_branch(tmp_path: Path, name: str) -> Path:
    """A clone with local *name* tracking a pushed branch: genuinely clean."""
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    run(src, "branch", name)
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "checkout", "-b", name, f"origin/{name}")
    return clone


def test_reports_clean_branch_as_ok(tmp_path: Path):
    clone = _cloned_with_branch(tmp_path, "clean-branch")
    rep = _report(clone)
    f = next(x for x in rep.findings if x.branch == "clean-branch")
    assert f.status is Status.OK


def test_ok_says_nothing_beyond_the_marker(tmp_path: Path):
    # [OK] already means "nothing to see". Restating it in words gives a
    # branch that is fine the same visual weight as one that needs work.
    clone = _cloned_with_branch(tmp_path, "clean-branch")
    rep = _report(clone)
    f = next(x for x in rep.findings if x.branch == "clean-branch")
    assert "pushed" not in f.detail
    assert f.detail.startswith("last commit")


def test_branch_without_upstream_is_not_pushed(tmp_path: Path):
    # A branch that was never pushed is [NOT PUSHED], not clean.
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "never-pushed")
    rep = _report(repo)
    f = next(x for x in rep.findings if x.branch == "never-pushed")
    assert f.status is Status.NOT_PUSHED
    assert "no upstream" in f.detail


def test_main_is_never_listed(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "some-branch")
    rep = _report(repo)
    assert "main" not in {f.branch for f in rep.findings}


def test_whitelisted_clean_branch_is_hidden(tmp_path: Path):
    clone = _cloned_with_branch(tmp_path, "release/1.0")
    rep = _report(clone, Config(whitelist=["release/*"]))
    assert "release/1.0" not in {f.branch for f in rep.findings}


def test_whitelisted_dirty_branch_is_still_reported(tmp_path: Path):
    # The whitelist suppresses "this branch exists and is fine", never a problem.
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "checkout", "-b", "release/1.0")
    (repo / "f.txt").write_text("dirty\n")
    rep = _report(repo, Config(whitelist=["release/*"]))
    assert Status.DIRTY in _statuses(rep)


def test_whitelisted_unpushed_branch_is_still_reported(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "checkout", "-b", "release/1.0")
    (repo / "f.txt").write_text("a\nb\n")
    commit(repo, "work")
    rep = _report(repo, Config(whitelist=["release/*"]))
    not_pushed = next(
        f
        for f in rep.findings
        if f.branch == "release/1.0" and f.status is Status.NOT_PUSHED
    )
    assert not_pushed is not None


def test_reports_dirty_worktree(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    (repo / "untracked.txt").write_text("x\n")
    rep = _report(repo)
    assert Status.DIRTY in _statuses(rep)


def test_dirty_finding_counts_untracked_files(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    (repo / "new.txt").write_text("x\n")
    rep = _report(repo)
    dirty = next(f for f in rep.findings if f.status is Status.DIRTY)
    assert "1" in dirty.detail


def test_clean_worktree_is_not_dirty(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    rep = _report(repo)
    assert Status.DIRTY not in _statuses(rep)


def test_reports_unpushed_commits(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "checkout", "-b", "feat")
    (repo / "f.txt").write_text("a\nb\n")
    commit(repo, "work")
    rep = _report(repo)
    f = next(x for x in rep.findings if x.branch == "feat")
    assert f.status is Status.NOT_PUSHED


def test_reports_detached_head(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    sha = run(repo, "rev-parse", "HEAD").stdout.strip()
    run(repo, "checkout", sha)
    rep = _report(repo)
    assert Status.DETACHED in _statuses(rep)


@pytest.mark.parametrize(
    ("commits", "expected"),
    [(1, "1 commit unpushed"), (2, "2 commits unpushed")],
    ids=["one-commit", "two-commits"],
)
def test_reports_upstream_deleted(tmp_path: Path, commits: int, expected: str):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    run(src, "branch", "gone-branch")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "checkout", "-b", "gone-branch", "origin/gone-branch")
    for index in range(commits):
        (clone / "f.txt").write_text(f"a\nlocal {index}\n")
        commit(clone, f"local work {index}")
    run(clone, "update-ref", "-d", "refs/remotes/origin/gone-branch")
    rep = _report(clone)
    f = next(x for x in rep.findings if x.branch == "gone-branch")
    assert f.status is Status.UPSTREAM_DELETED
    assert expected in f.detail


def test_branch_with_identical_local_upstream_is_ok(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "feat")
    run(repo, "branch", "--set-upstream-to=main", "feat")
    rep = _report(repo)
    f = next(x for x in rep.findings if x.branch == "feat")
    assert f.status is Status.OK
    assert f.detail.startswith("last commit")


@pytest.mark.parametrize(
    ("commits", "expected"),
    [(1, "1 commit ahead of main"), (2, "2 commits ahead of main")],
    ids=["one-commit", "two-commits"],
)
def test_branch_ahead_of_local_upstream_uses_local_wording(
    tmp_path: Path, commits: int, expected: str
):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "checkout", "-b", "feat")
    for index in range(commits):
        (repo / f"local-{index}.txt").write_text(f"{index}\n")
        commit(repo, f"local work {index}")
    run(repo, "branch", "--set-upstream-to=main", "feat")
    rep = _report(repo)
    f = next(x for x in rep.findings if x.branch == "feat")
    assert f.status is Status.NOT_PUSHED
    assert expected in f.detail
    assert "unpushed" not in f.detail.lower()
    assert "on remote" not in f.detail.lower()
    assert "last commit" in f.detail


@pytest.mark.parametrize(
    ("commits", "extra"),
    [
        (0, ""),
        (1, "also 1 commit not in base"),
        (2, "also 2 commits not in base"),
    ],
    ids=["no-extra-commits", "one-extra-commit", "two-extra-commits"],
)
def test_deleted_local_upstream_uses_local_wording(
    tmp_path: Path, commits: int, extra: str
):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "topic")
    run(repo, "checkout", "-b", "feat")
    for index in range(commits):
        (repo / f"local-{index}.txt").write_text(f"{index}\n")
        commit(repo, f"local work {index}")
    run(repo, "branch", "--set-upstream-to=topic", "feat")
    run(repo, "checkout", "main")
    run(repo, "branch", "-D", "topic")
    rep = _report(repo)
    f = next(x for x in rep.findings if x.branch == "feat")
    assert f.status is Status.UPSTREAM_DELETED
    assert "local upstream topic deleted" in f.detail
    if extra:
        assert extra in f.detail
    assert "unpushed" not in f.detail.lower()
    assert "on remote" not in f.detail.lower()


def test_branch_diverged_from_local_upstream_avoids_remote_wording(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "checkout", "-b", "feat")
    (repo / "feat.txt").write_text("feat\n")
    commit(repo, "feat work")
    run(repo, "checkout", "main")
    (repo / "main.txt").write_text("main\n")
    commit(repo, "main work")
    run(repo, "branch", "--set-upstream-to=main", "feat")
    rep = _report(repo)
    f = next(x for x in rep.findings if x.branch == "feat")
    assert f.status is Status.DIVERGED
    assert "1 ahead / 1 behind" in f.detail
    assert "unpushed" not in f.detail.lower()
    assert "on remote" not in f.detail.lower()


def test_branch_behind_local_upstream_is_not_upstream_deleted(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "feat")
    (repo / "main.txt").write_text("main\n")
    commit(repo, "main work")
    run(repo, "branch", "--set-upstream-to=main", "feat")
    rep = _report(repo)
    f = next(x for x in rep.findings if x.branch == "feat")
    assert f.status is Status.OK
    assert "unpushed" not in f.detail.lower()
    assert "on remote" not in f.detail.lower()


def test_reports_diverged_when_ahead_and_behind(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    run(src, "branch", "feat")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "checkout", "-b", "feat", "origin/feat")
    (clone / "f.txt").write_text("a\nlocal\n")
    commit(clone, "local work")
    run(src, "checkout", "feat")
    (src / "f.txt").write_text("a\nremote\n")
    commit(src, "remote work")
    run(src, "checkout", "main")
    run(clone, "fetch", "--all", "--prune")
    rep = _report(clone)
    f = next(x for x in rep.findings if x.branch == "feat")
    assert f.status is Status.DIVERGED


def test_no_base_branch_does_not_skip_the_branch_listing(tmp_path: Path):
    # Local branch status (pushed, dirty, ...) does not need a base branch, so
    # `local` keeps listing branches. The missing base is still reported, but
    # only `remote` and `merged`, which genuinely skip, may say "skipped".
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "branch", "-m", "main", "trunk")
    rep = analyse_local(repo, Config(), None)
    assert rep.skipped_reason is None
    assert any(f.status is Status.NO_BASE for f in rep.findings)
    assert "trunk" in {f.branch for f in rep.findings}


def test_worktrees_are_recorded_on_the_report(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    rep = _report(repo)
    assert len(rep.worktrees) == 1
    assert rep.worktrees[0].branch == "main"


def test_analysis_stamps_the_age_of_the_refs(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    clone = clone_local(src, tmp_path / "clone")

    # The analysis reports on state already in .git and stamps when that state
    # was last refreshed. Whether a fetch was attempted this run, and whether it
    # succeeded, is the CLI's to record (test_freshness_and_exit.py).
    rep = _report(clone)
    assert rep.fetched_at is not None
    assert rep.fetch_failed is False


def test_a_branch_with_no_readable_commit_is_reported_without_an_age(tmp_path: Path):
    # The ref exists, so the branch is real and belongs in the report. Only the
    # age is unavailable, and inventing one would be a lie about how stale it is.
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    add_branch_with_missing_commit(repo, "ghost")
    rep = _report(repo)
    ghost = next(f for f in rep.findings if f.branch == "ghost")
    assert ghost.status is Status.NOT_PUSHED
    assert "last commit" not in ghost.detail


def _make_shelf(repo: Path, name: str, modified: float | None = None) -> Path:
    shelf = repo / ".idea" / "shelf" / name
    shelf.mkdir(parents=True)
    (shelf / "shelved.patch").write_text(
        "diff --git a/f.txt b/f.txt\n", encoding="utf-8"
    )
    if modified is not None:
        os.utime(shelf, (modified, modified))
    return shelf


def _shelf_findings(rep: RepoReport) -> list[Finding]:
    return [f for f in rep.findings if f.status is Status.SHELF]


def test_reports_a_shelf_by_name_and_mtime(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    stamp = 1_700_000_000
    _make_shelf(repo, "my-shelf", modified=stamp)
    expected = (
        datetime.fromtimestamp(stamp, tz=UTC).astimezone().strftime("%Y-%m-%d %H:%M")
    )
    shelves = _shelf_findings(_report(repo))
    assert len(shelves) == 1
    assert 'IntelliJ shelf "my-shelf"' in shelves[0].detail
    assert f"modified {expected}" in shelves[0].detail


def test_a_shelf_whose_timestamp_cannot_be_read_is_reported_as_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    shelf = _make_shelf(repo, "my-shelf")
    real_stat = Path.stat

    def unreadable_shelf(self: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if self == shelf:
            raise OSError("shelf statistics are unreadable")
        return real_stat(self, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", unreadable_shelf)
    shelves = _shelf_findings(_report(repo))
    assert len(shelves) == 1
    assert shelves[0].detail == (
        'IntelliJ shelf "my-shelf", modified unknown, contents not inspected'
    )


def test_shelf_finding_says_contents_were_not_inspected(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    _make_shelf(repo, "my-shelf")
    assert "contents not inspected" in _shelf_findings(_report(repo))[0].detail


def test_ignores_auto_generated_shelves(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    _make_shelf(repo, "Uncommitted_changes_before_Checkout_at_2026-11-03")
    assert _shelf_findings(_report(repo)) == []


def test_absent_shelf_directory_reports_nothing(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    assert _shelf_findings(_report(repo)) == []


def test_reports_a_shelf_in_a_linked_worktree(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    linked = tmp_path / "linked"
    run(repo, "worktree", "add", "-b", "linked-branch", str(linked))
    _make_shelf(linked, "linked-shelf")
    shelves = _shelf_findings(_report(repo))
    assert len(shelves) == 1
    assert 'IntelliJ shelf "linked-shelf"' in shelves[0].detail
    assert shelves[0].branch == "linked-branch"


def test_reports_one_finding_per_shelf_in_name_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    _make_shelf(repo, "zebra")
    _make_shelf(repo, "alpha")
    shelf_root = repo / ".idea" / "shelf"
    real_iterdir = Path.iterdir

    def reversed_shelf_listing(self: Path) -> Iterator[Path]:
        entries = list(real_iterdir(self))
        if self == shelf_root:
            entries.reverse()
        return iter(entries)

    # A real directory listing does not promise an order, and on some
    # filesystems it is already alphabetical. Reverse it so an implementation
    # that forgets to sort cannot pass by accident.
    monkeypatch.setattr(Path, "iterdir", reversed_shelf_listing)
    names = [f.detail.split('"')[1] for f in _shelf_findings(_report(repo))]
    assert names == ["alpha", "zebra"]


def test_a_loose_file_under_the_shelf_directory_is_not_a_shelf(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    shelf_root = repo / ".idea" / "shelf"
    shelf_root.mkdir(parents=True)
    (shelf_root / "shelved.patch").write_text(
        "diff --git a/f.txt b/f.txt\n", encoding="utf-8"
    )
    assert _shelf_findings(_report(repo)) == []


def test_a_shelf_path_that_is_a_file_reports_nothing(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    idea = repo / ".idea"
    idea.mkdir()
    (idea / "shelf").write_text("not a directory\n", encoding="utf-8")
    assert _shelf_findings(_report(repo)) == []


def test_a_shelf_name_with_spaces_is_preserved(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    _make_shelf(repo, "before refactor")
    assert (
        'IntelliJ shelf "before refactor"' in _shelf_findings(_report(repo))[0].detail
    )


def test_reports_a_shelf_in_a_detached_linked_worktree(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    linked = tmp_path / "detached"
    run(repo, "worktree", "add", "--detach", str(linked))
    _make_shelf(linked, "detached-shelf")
    shelves = _shelf_findings(_report(repo))
    assert len(shelves) == 1
    assert 'IntelliJ shelf "detached-shelf"' in shelves[0].detail
    assert shelves[0].branch == str(linked)
