# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only

"""Tests for remote branch filtering and safe-to-delete gating."""

from datetime import date, datetime
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from git_ferret import config
from git_ferret.analysis import merged as merged_module
from git_ferret.analysis.merged import MergeVerdict, RemoteBranchInfo
from git_ferret.analysis.remote import (
    _STATUS_FOR_VERDICT,  # pyright: ignore[reportPrivateUsage]
    BranchFilters,
    _with_commit_info,  # pyright: ignore[reportPrivateUsage]
    analyse_merged_candidates,
    analyse_remote,
    local_branch_unpushed_map,
)
from git_ferret.cli import RunOptions, build_parser, run_command
from git_ferret.config import Config
from git_ferret.gitops import resolve_base_ref
from git_ferret.models import RepoReport, Status
from tests.helpers import clone_local, commit, make_repo, run

if TYPE_CHECKING:
    from pathlib import Path

FRAN = "Fran <fran@z.com>"
OTHER = "Other <o@x.com>"
DEV = "Dev <dev@example.com>"
runner = CliRunner()


def _repo_with_branches(tmp_path: Path, branches: list[tuple[str, str]]) -> Path:
    """*branches* is a list of (name, author) pairs pushed to origin."""
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\nb\nc\n")
    commit(src, "base")
    for name, author in branches:
        run(src, "checkout", "-b", name, "main")
        (src / f"{name.replace('/', '-')}.txt").write_text(f"{name}\n")
        commit(src, f"work on {name}", author=author)
        run(src, "checkout", "main")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "fetch", "--all", "--prune")
    return clone


def _names(rep: RepoReport) -> set[str]:
    return {f.branch for f in rep.findings}


def _assert_commit_metadata(detail: str, author: str) -> None:
    assert "last commit " in detail
    assert " ago by " in detail
    assert detail.endswith(f" by {author}")


@pytest.mark.parametrize(
    ("age", "author", "expected"),
    [
        (
            "2 days ago",
            "Fran <fran@z.com>",
            "detail · last commit 2 days ago by Fran <fran@z.com>",
        ),
        ("2 days ago", "", "detail · last commit 2 days ago"),
        ("", "Fran <fran@z.com>", "detail · last commit by Fran <fran@z.com>"),
        ("", "", "detail"),
    ],
    ids=["age-and-author", "age-only", "author-only", "neither"],
)
def test_commit_info_tolerates_partial_metadata(age: str, author: str, expected: str):
    branch = RemoteBranchInfo("origin/feature", age, author)
    assert _with_commit_info("detail", branch) == expected


def test_status_for_verdict_covers_every_non_merged_verdict():
    # The mapping is looked up for every non-merged verdict, so a new
    # verdict without a status would only fail at runtime on that branch.
    assert set(_STATUS_FOR_VERDICT) == set(MergeVerdict) - {MergeVerdict.MERGED}


def test_remote_filters_by_branch_name(tmp_path: Path):
    clone = _repo_with_branches(
        tmp_path, [("ABC-123-add-thing", FRAN), ("ZZZ-other", OTHER)]
    )
    rep = analyse_remote(
        clone, Config(), resolve_base_ref(clone), BranchFilters(branch_filter="ABC-123")
    )
    assert "origin/ABC-123-add-thing" in _names(rep)
    assert "origin/ZZZ-other" not in _names(rep)


def test_remote_shows_last_commit_age_and_author(tmp_path: Path):
    clone = _repo_with_branches(tmp_path, [("feature", FRAN)])
    rep = analyse_remote(clone, Config(), resolve_base_ref(clone), BranchFilters())
    finding = next(x for x in rep.findings if x.branch == "origin/feature")
    assert finding.detail.startswith("remote branch · ")
    _assert_commit_metadata(finding.detail, FRAN)


@pytest.mark.parametrize(
    "separator",
    ["\u2028", "\r", "\x0b"],
    ids=["unicode-line-separator", "carriage-return", "vertical-tab"],
)
def test_remote_keeps_branch_when_author_contains_a_line_separator(
    tmp_path: Path, separator: str
):
    clone = _repo_with_branches(tmp_path, [("feature", f"A{separator}B <a@b.com>")])
    rep = analyse_remote(clone, Config(), resolve_base_ref(clone), BranchFilters())
    finding = next(x for x in rep.findings if x.branch == "origin/feature")
    assert len(finding.detail.splitlines()) == 1
    _assert_commit_metadata(finding.detail, "A B <a@b.com>")


def test_remote_metadata_uses_one_for_each_ref_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    clone = _repo_with_branches(
        tmp_path, [(f"feature-{index}", FRAN) for index in range(5)]
    )
    calls: list[tuple[str, ...]] = []
    real = merged_module.run_git_text

    def recording(repo: Path, *args: str) -> str:
        calls.append(args)
        return real(repo, *args)

    monkeypatch.setattr(merged_module, "run_git_text", recording)
    rep = analyse_remote(
        clone,
        Config(),
        resolve_base_ref(clone),
        BranchFilters(since=date(2000, 1, 1)),
    )

    assert len([f for f in rep.findings if f.branch.startswith("origin/feature-")]) == 5
    assert len([args for args in calls if args[:1] == ("for-each-ref",)]) == 1
    assert not [args for args in calls if args[:1] == ("log",)]


def test_remote_filters_by_author(tmp_path: Path):
    clone = _repo_with_branches(tmp_path, [("by-fran", FRAN), ("by-someone", OTHER)])
    rep = analyse_remote(
        clone,
        Config(),
        resolve_base_ref(clone),
        BranchFilters(identities=["fran@z.com"]),
    )
    assert "origin/by-fran" in _names(rep)
    assert "origin/by-someone" not in _names(rep)


def test_both_filters_combine_with_and(tmp_path: Path):
    clone = _repo_with_branches(tmp_path, [("by-fran", FRAN), ("by-someone", OTHER)])
    rep = analyse_remote(
        clone,
        Config(),
        resolve_base_ref(clone),
        BranchFilters(identities=["fran@z.com"], branch_filter="by-fran"),
    )
    assert _names(rep) == {"origin/by-fran"}


def test_remote_ignores_whitelisted_branches(tmp_path: Path):
    clone = _repo_with_branches(tmp_path, [("release/9", FRAN)])
    rep = analyse_remote(
        clone, Config(whitelist=["release/*"]), resolve_base_ref(clone), BranchFilters()
    )
    assert "origin/release/9" not in _names(rep)


def test_remote_never_lists_the_base_ref(tmp_path: Path):
    clone = _repo_with_branches(tmp_path, [("feature", FRAN)])
    rep = analyse_remote(clone, Config(), resolve_base_ref(clone), BranchFilters())
    assert "origin/main" not in _names(rep)


def test_remote_ignores_orphan_tracking_ref(tmp_path: Path):
    clone = _repo_with_branches(tmp_path, [("feature", FRAN)])
    run(clone, "update-ref", "refs/remotes/pr/72", "refs/remotes/origin/feature")
    rep = analyse_remote(clone, Config(), resolve_base_ref(clone), BranchFilters())
    assert "pr/72" not in _names(rep)
    assert "origin/feature" in _names(rep)


def test_remote_ignores_refs_fetched_from_pull_refspec(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    run(src, "checkout", "-b", "feature")
    (src / "f.txt").write_text("a\nFEATURE\n")
    commit(src, "feature work")
    run(src, "checkout", "main")
    feature = run(src, "rev-parse", "feature").stdout.strip()
    run(src, "update-ref", "refs/pull/72/head", feature)
    clone = clone_local(src, tmp_path / "clone")
    run(
        clone,
        "config",
        "--add",
        "remote.origin.fetch",
        "+refs/pull/*/head:refs/remotes/origin/pr/*",
    )
    run(clone, "fetch", "origin")
    run(clone, "rev-parse", "--verify", "refs/remotes/origin/pr/72")
    rep = analyse_remote(clone, Config(), resolve_base_ref(clone), BranchFilters())
    assert "origin/pr/72" not in _names(rep)
    assert "origin/feature" in _names(rep)


def test_empty_identities_lists_all_remote_branches(tmp_path: Path):
    clone = _repo_with_branches(tmp_path, [("someone-elses", OTHER)])
    rep = analyse_remote(clone, Config(), resolve_base_ref(clone), BranchFilters())
    assert "origin/someone-elses" in _names(rep)


def _merged_repo(tmp_path: Path):
    """src with `done` squash-merged into main; clone has origin/done merged."""
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\nb\n")
    commit(src, "base")
    run(src, "checkout", "-b", "done")
    (src / "f.txt").write_text("a\nDONE\n")
    commit(src, "work")
    run(src, "checkout", "main")
    run(src, "merge", "--squash", "done")
    commit(src, "merge done")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "fetch", "--all", "--prune")
    return clone


def test_merged_branch_marked_safe_when_no_local_unpushed(tmp_path: Path):
    clone = _merged_repo(tmp_path)
    assert local_branch_unpushed_map(clone).get("done", False) is False
    rep = analyse_merged_candidates(
        clone, Config(), resolve_base_ref(clone), BranchFilters()
    )
    f = next(x for x in rep.findings if x.branch == "origin/done")
    assert f.status is Status.SAFE_TO_DELETE
    _assert_commit_metadata(f.detail, DEV)


def test_merged_branch_marked_unsafe_when_local_unpushed(tmp_path: Path):
    # The gate that matters most: the remote branch is merged, but the user's
    # local copy of it holds work that exists nowhere else.
    clone = _merged_repo(tmp_path)
    run(clone, "checkout", "-b", "done", "origin/done")
    (clone / "local-only.txt").write_text("mine\n")
    commit(clone, "local only")
    assert local_branch_unpushed_map(clone)["done"] is True
    rep = analyse_merged_candidates(
        clone, Config(), resolve_base_ref(clone), BranchFilters()
    )
    f = next(x for x in rep.findings if x.branch == "origin/done")
    # Merged is not the claim being made here, so the marker must not be [OK].
    assert f.status is Status.UNSAFE_TO_DELETE
    assert "unpushed" in f.detail.lower()
    _assert_commit_metadata(f.detail, DEV)


def test_unpushed_map_has_no_entry_for_an_absent_branch(tmp_path: Path):
    clone = _merged_repo(tmp_path)
    assert "no-such-branch" not in local_branch_unpushed_map(clone)


def test_merged_never_recommends_orphan_tracking_ref(tmp_path: Path):
    clone = _merged_repo(tmp_path)
    run(clone, "update-ref", "refs/remotes/pr/72", "refs/remotes/origin/done")
    rep = analyse_merged_candidates(
        clone, Config(), resolve_base_ref(clone), BranchFilters()
    )
    assert "pr/72" not in _names(rep)
    assert "origin/done" in _names(rep)


def test_merged_never_recommends_refs_fetched_from_pull_refspec(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\nb\n")
    commit(src, "base")
    run(src, "checkout", "-b", "done")
    (src / "f.txt").write_text("a\nDONE\n")
    commit(src, "work")
    run(src, "checkout", "main")
    run(src, "merge", "--squash", "done")
    commit(src, "merge done")
    done = run(src, "rev-parse", "done").stdout.strip()
    run(src, "update-ref", "refs/pull/72/head", done)
    clone = clone_local(src, tmp_path / "clone")
    run(
        clone,
        "config",
        "--add",
        "remote.origin.fetch",
        "+refs/pull/*/head:refs/remotes/origin/pr/*",
    )
    run(clone, "fetch", "origin")
    run(clone, "rev-parse", "--verify", "refs/remotes/origin/pr/72")
    rep = analyse_merged_candidates(
        clone, Config(), resolve_base_ref(clone), BranchFilters()
    )
    assert "origin/pr/72" not in _names(rep)
    assert "origin/done" in _names(rep)


def test_local_branch_with_no_upstream_counts_as_unpushed(tmp_path: Path):
    # A branch that was never pushed has no upstream, so `ahead` cannot be
    # computed and reads as 0. It still holds work that exists nowhere else,
    # which is exactly what the deletion gate exists to protect.
    clone = _merged_repo(tmp_path)
    run(clone, "branch", "--no-track", "done", "origin/done")
    assert local_branch_unpushed_map(clone)["done"] is True


def test_merged_branch_unsafe_when_local_branch_has_no_upstream(tmp_path: Path):
    # The remote branch is merged, but the local branch of the same name was
    # never pushed. Recommending deletion here would lose the local work.
    clone = _merged_repo(tmp_path)
    run(clone, "branch", "--no-track", "done", "origin/done")
    run(clone, "checkout", "done")
    (clone / "local-only.txt").write_text("mine\n")
    commit(clone, "local only")

    rep = analyse_merged_candidates(
        clone, Config(), resolve_base_ref(clone), BranchFilters()
    )
    f = next(x for x in rep.findings if x.branch == "origin/done")
    assert f.status is Status.UNSAFE_TO_DELETE
    assert "unpushed" in f.detail.lower()


def test_merged_unmerged_branch_is_not_safe(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\nb\nc\n")
    commit(src, "base")
    run(src, "checkout", "-b", "open-work")
    (src / "f.txt").write_text("a\nOPEN\nc\n")
    commit(src, "work")
    run(src, "checkout", "main")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "fetch", "--all", "--prune")
    rep = analyse_merged_candidates(
        clone, Config(), resolve_base_ref(clone), BranchFilters()
    )
    f = next(x for x in rep.findings if x.branch == "origin/open-work")
    assert f.status is Status.NOT_MERGED
    _assert_commit_metadata(f.detail, DEV)


def test_merged_conflicting_branch_is_not_safe(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\nb\nc\n")
    commit(src, "base")
    run(src, "checkout", "-b", "conflict")
    (src / "f.txt").write_text("SIDE-A\nb\nc\n")
    commit(src, "side a")
    run(src, "checkout", "main")
    (src / "f.txt").write_text("SIDE-B\nb\nc\n")
    commit(src, "side b")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "fetch", "--all", "--prune")
    rep = analyse_merged_candidates(
        clone, Config(), resolve_base_ref(clone), BranchFilters()
    )
    f = next(x for x in rep.findings if x.branch == "origin/conflict")
    assert f.status is Status.CONFLICTS
    _assert_commit_metadata(f.detail, DEV)


def test_merged_never_marks_unknown_as_safe(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    run(src, "checkout", "--orphan", "orphan")
    (src / "f.txt").write_text("zzz\n")
    run(src, "add", "-A")
    commit(src, "orphan")
    run(src, "checkout", "main")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "fetch", "--all", "--prune")
    rep = analyse_merged_candidates(
        clone, Config(), resolve_base_ref(clone), BranchFilters()
    )
    f = next(x for x in rep.findings if x.branch == "origin/orphan")
    assert f.status is Status.UNKNOWN
    _assert_commit_metadata(f.detail, DEV)


def test_safe_to_delete_against_a_local_base_ref_is_marked_weaker(tmp_path: Path):
    # The one override: the claim is right, but it rests on a local main that may
    # lag the server, so the glyph says "verify" rather than "safe".
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\nb\n")
    commit(src, "base")
    run(src, "checkout", "-b", "done")
    (src / "f.txt").write_text("a\nDONE\n")
    commit(src, "work")
    run(src, "checkout", "main")
    run(src, "merge", "--squash", "done")
    commit(src, "merge done")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "fetch", "--all", "--prune")
    # Strip origin/main from the clone so the base ref falls back to local main,
    # which is a weaker claim than the remote's own.
    run(clone, "update-ref", "-d", "refs/remotes/origin/main")
    rep = analyse_merged_candidates(
        clone, Config(), resolve_base_ref(clone), BranchFilters()
    )
    f = next(x for x in rep.findings if x.branch == "origin/done")
    assert f.status is Status.SAFE_TO_DELETE
    assert f.emoji == Status.UNKNOWN.emoji
    assert "verify against the remote" in f.detail
    _assert_commit_metadata(f.detail, DEV)


def test_merged_respects_branch_filter(tmp_path: Path):
    clone = _merged_repo(tmp_path)
    rep = analyse_merged_candidates(
        clone, Config(), resolve_base_ref(clone), BranchFilters(branch_filter="nomatch")
    )
    assert "origin/done" not in _names(rep)


def _clone_with_both_trunks(tmp_path: Path) -> Path:
    """src carrying main, master and feature; the clone sees all three."""
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    run(src, "branch", "master")
    run(src, "checkout", "-b", "feature")
    (src / "f.txt").write_text("a\nFEATURE\n")
    commit(src, "feature work")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "fetch", "--all", "--prune")
    return clone


def test_the_base_remotes_own_trunk_is_never_a_candidate(tmp_path: Path):
    # Whichever of the two names the trunk uses, neither is a branch to
    # recommend deleting: `origin/master` as the base ref itself, and
    # `origin/main` because it is the same remote's other trunk name. A second
    # remote's `main` is a different branch and stays eligible, which
    # test_other_remotes_main_is_not_silently_dropped covers.
    clone = _clone_with_both_trunks(tmp_path)
    rep = analyse_remote(clone, Config(), "origin/master", BranchFilters())
    names = _names(rep)
    assert "origin/master" not in names
    assert "origin/main" not in names
    assert "origin/feature" in names


def test_the_base_remote_with_slash_keeps_its_own_trunk_out(tmp_path: Path):
    clone = _clone_with_both_trunks(tmp_path)
    run(clone, "remote", "rename", "origin", "team/fork")
    run(clone, "fetch", "--all", "--prune")
    rep = analyse_remote(clone, Config(), "team/fork/main", BranchFilters())
    names = _names(rep)
    assert "team/fork/main" not in names
    assert "team/fork/master" not in names
    assert "team/fork/feature" in names


def test_merged_uses_local_branch_name_with_slash_remote(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\nb\n")
    commit(src, "base")
    run(src, "checkout", "-b", "done")
    (src / "f.txt").write_text("a\nDONE\n")
    commit(src, "work")
    run(src, "checkout", "main")
    run(src, "merge", "--squash", "done")
    commit(src, "merge done")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "remote", "rename", "origin", "team/fork")
    run(clone, "fetch", "--all", "--prune")
    run(clone, "branch", "--no-track", "done", "team/fork/done")
    run(clone, "checkout", "done")
    (clone / "local-only.txt").write_text("mine\n")
    commit(clone, "local only")
    rep = analyse_merged_candidates(clone, Config(), "team/fork/main", BranchFilters())
    finding = next(x for x in rep.findings if x.branch == "team/fork/done")
    assert finding.status is Status.UNSAFE_TO_DELETE
    assert "local 'done'" in finding.detail


@pytest.fixture
def filtered_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A merged branch, live branches by two authors, and a whitelisted branch."""
    src = make_repo(tmp_path / "src")
    (src / "base.txt").write_text("base\n")
    commit(src, "base")
    for name, author in (
        ("ABC-done", FRAN),
        ("DEF-open", FRAN),
        ("ABC-other", OTHER),
        ("ZZZ-open", FRAN),
        ("ABC-ignored", FRAN),
    ):
        run(src, "checkout", "-b", name, "main")
        (src / f"{name}.txt").write_text(f"{name}\n")
        commit(src, f"work on {name}", author=author)
        run(src, "checkout", "main")
    run(src, "merge", "--squash", "ABC-done")
    commit(src, "merge ABC-done")
    clone = clone_local(src, tmp_path / "clone")
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        'author = ["fran@z.com"]\n[whitelist]\npatterns = ["ABC-ignored"]\n'
    )
    monkeypatch.setattr(config, "DEFAULT_CONFIG_PATH", config_path)
    return clone


def _reported_names(output: str) -> set[str]:
    return {
        line.split("`")[1]
        for line in output.splitlines()
        if line.startswith("- ") and "`origin/" in line
    }


@pytest.mark.parametrize("command", ["remote", "merged"])
@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (list[str](), {"origin/ABC-done", "origin/DEF-open", "origin/ZZZ-open"}),
        (["ABC"], {"origin/ABC-done"}),
        (["ABC", "DEF"], {"origin/ABC-done", "origin/DEF-open"}),
        (["ABC,DEF"], {"origin/ABC-done", "origin/DEF-open"}),
        pytest.param(
            ["BC-do,EF-op"], {"origin/ABC-done", "origin/DEF-open"}, id="substring"
        ),
        ([" , ABC, ", " DEF,, "], {"origin/ABC-done", "origin/DEF-open"}),
        (["ABC", "", " , "], {"origin/ABC-done"}),
        (["", " , "], {"origin/ABC-done", "origin/DEF-open", "origin/ZZZ-open"}),
        (["ABC,ABC", "ABC"], {"origin/ABC-done"}),
        pytest.param(["abc", "missing"], {"origin/ABC-done"}, id="case-insensitive"),
    ],
)
def test_branch_filters_match_any_pattern(
    filtered_repo: Path, command: str, values: list[str], expected: set[str]
):
    args = [command, str(filtered_repo), "--no-fetch"]
    for value in values:
        args.extend(["--branch", value])
    result = runner.invoke(build_parser(), args)
    assert result.exit_code == 0, result.output
    assert _reported_names(result.stdout) == expected
    assert "\x1b[" not in result.stdout
    assert result.stdout.count("`origin/ABC-done`") <= 1


@pytest.mark.parametrize("command", ["remote", "merged"])
def test_branch_patterns_combine_with_cli_author_and_override_config(
    filtered_repo: Path, command: str
):
    result = runner.invoke(
        build_parser(),
        [
            command,
            str(filtered_repo),
            "--no-fetch",
            "--branch",
            "ABC,DEF",
            "--author",
            "o@x.com",
        ],
    )
    assert result.exit_code == 0, result.output
    assert _reported_names(result.stdout) == {"origin/ABC-other"}


@pytest.mark.parametrize("command", ["remote", "merged"])
def test_author_filter_is_case_insensitive(filtered_repo: Path, command: str):
    result = runner.invoke(
        build_parser(),
        [command, str(filtered_repo), "--no-fetch", "--author", "FRAN@Z.COM"],
    )
    assert result.exit_code == 0, result.output
    assert _reported_names(result.stdout) == {
        "origin/ABC-done",
        "origin/DEF-open",
        "origin/ZZZ-open",
    }


@pytest.mark.parametrize("command", ["remote", "merged"])
def test_programmatic_single_branch_filter_still_works(
    filtered_repo: Path, command: str, capsys: pytest.CaptureFixture[str]
):
    run_command(
        command, RunOptions(path=filtered_repo, no_fetch=True, branch_filter="DEF")
    )
    assert _reported_names(capsys.readouterr().out) == {"origin/DEF-open"}


def test_multiple_patterns_preserve_merge_verdicts_and_unpushed_gate(
    filtered_repo: Path,
):
    args = [
        "merged",
        str(filtered_repo),
        "--no-fetch",
        "--branch",
        "ABC",
        "--branch",
        "DEF",
    ]
    result = runner.invoke(build_parser(), args)
    assert result.exit_code == 0, result.output
    assert "`origin/ABC-done` [SAFE TO DELETE]" in result.stdout
    assert "`origin/DEF-open` [NOT MERGED]" in result.stdout

    run(filtered_repo, "checkout", "-b", "ABC-done", "origin/ABC-done")
    (filtered_repo / "local-only.txt").write_text("unpushed\n")
    commit(filtered_repo, "local only")
    result = runner.invoke(build_parser(), args)
    assert result.exit_code == 0, result.output
    assert "`origin/ABC-done` [UNSAFE TO DELETE]" in result.stdout
    assert "`origin/DEF-open` [NOT MERGED]" in result.stdout


def _local_noon(day: date) -> str:
    return datetime(day.year, day.month, day.day, 12, 0).astimezone().isoformat()


@pytest.fixture
def dated_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A clone with branches dated before, on, and after 2026-10-16.

    The author date is deliberately old on every branch commit, so a filter
    reading the author date would drop them all; only the committer date varies.
    """
    src = make_repo(tmp_path / "src")
    (src / "base.txt").write_text("base\n")
    commit(src, "base")
    monkeypatch.setenv("GIT_AUTHOR_DATE", "2020-01-01T12:00:00+00:00")
    for name, author, day in (
        ("old", FRAN, date(2026, 10, 15)),
        ("old-other", OTHER, date(2026, 10, 15)),
        ("boundary", FRAN, date(2026, 10, 16)),
        ("newer", OTHER, date(2026, 10, 17)),
    ):
        run(src, "checkout", "-b", name, "main")
        (src / f"{name}.txt").write_text(f"{name}\n")
        monkeypatch.setenv("GIT_COMMITTER_DATE", _local_noon(day))
        commit(src, f"work on {name}", author=author)
        run(src, "checkout", "main")
    monkeypatch.delenv("GIT_AUTHOR_DATE")
    monkeypatch.delenv("GIT_COMMITTER_DATE")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "fetch", "--all", "--prune")
    config_path = tmp_path / "config.toml"
    config_path.write_text('author = ["fran@z.com", "o@x.com"]\n')
    monkeypatch.setattr(config, "DEFAULT_CONFIG_PATH", config_path)
    return clone


@pytest.mark.parametrize("command", ["remote", "merged"])
def test_since_filters_by_committer_date_and_includes_the_boundary_date(
    dated_repo: Path, command: str
):
    result = runner.invoke(
        build_parser(),
        [command, str(dated_repo), "--no-fetch", "--since", "2026-10-16"],
    )
    assert result.exit_code == 0, result.output
    assert _reported_names(result.stdout) == {"origin/boundary", "origin/newer"}
    lines = {
        line.split("`")[1]: line
        for line in result.stdout.splitlines()
        if line.startswith("- ") and "`origin/" in line
    }
    _assert_commit_metadata(lines["origin/boundary"], r"Fran \<fran@z.com\>")
    _assert_commit_metadata(lines["origin/newer"], r"Other \<o@x.com\>")


@pytest.mark.parametrize("command", ["remote", "merged"])
@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        (["--author", "o@x.com"], {"origin/newer"}),
        (["--branch", "old"], set[str]()),
        (["--branch", "boundary"], {"origin/boundary"}),
    ],
    ids=["author", "branch-excluded", "branch-kept"],
)
def test_since_combines_with_author_and_branch_filters_by_and(
    dated_repo: Path, command: str, extra: list[str], expected: set[str]
):
    result = runner.invoke(
        build_parser(),
        [command, str(dated_repo), "--no-fetch", "--since", "2026-10-16", *extra],
    )
    assert result.exit_code == 0, result.output
    assert _reported_names(result.stdout) == expected
