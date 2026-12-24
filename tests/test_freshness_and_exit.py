# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only

"""Tests for fetch-age reporting and CLI exit codes.

Fetch age comes from ``FETCH_HEAD``, loose remote-tracking refs, or the reflog
clone entry, never from ``packed-refs``: a fresh clone has a known time and a
repack or ``git gc`` must not move it. The exit-code tests pin that an
unrecognised command or flag exits 1, the documented usage-error contract.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from git_ferret.cli import RunOptions, run_command
from git_ferret.gitops import fetch_head_mtime, refs_updated_at
from tests.helpers import clone_local, commit, make_repo, run

REPO_ROOT = Path(__file__).resolve().parent.parent


def _cli(*args: str) -> subprocess.CompletedProcess[str]:
    # The CLI reconfigures its streams to UTF-8 whatever the console locale
    # says. Decode as UTF-8 here too: with the locale default (cp1252 on
    # Windows) the parent would otherwise raise UnicodeDecodeError on the first
    # emoji marker instead of returning the report.
    return subprocess.run(
        [sys.executable, "-m", "git_ferret.cli", *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=REPO_ROOT,
    )


# --- fetch age ----------------------------------------------------------------


def test_fresh_clone_has_a_timestamp(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    clone = clone_local(src, tmp_path / "clone")
    assert fetch_head_mtime(clone) is None
    assert refs_updated_at(clone) is not None


def test_fresh_clone_timestamp_is_recent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # The clone entry records when the clone ran, not when HEAD's commit was
    # authored; an old upstream commit must not make a fresh clone look stale.
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2020-01-02T03:04:05+00:00")
    monkeypatch.setenv("GIT_AUTHOR_DATE", "2020-01-02T03:04:05+00:00")
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    monkeypatch.delenv("GIT_COMMITTER_DATE")
    monkeypatch.delenv("GIT_AUTHOR_DATE")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "pack-refs", "--all")
    stamp = refs_updated_at(clone)
    assert stamp is not None
    assert (time.time() - stamp.timestamp()) < 300


def test_clone_timestamp_is_the_reflog_entry_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # Packed refs have no trustworthy time, so an old clone must still report
    # the timestamp recorded in its reflog rather than the current clock.
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    cloned_at = 1577934245
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{cloned_at} +0000")
    clone = clone_local(src, tmp_path / "clone")
    monkeypatch.delenv("GIT_COMMITTER_DATE")
    run(clone, "pack-refs", "--all")
    stamp = refs_updated_at(clone)
    assert stamp is not None
    assert stamp.timestamp() == cloned_at


def test_loose_remote_tracking_ref_gives_a_refs_timestamp(tmp_path: Path):
    repo = make_repo(tmp_path / "repo")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "update-ref", "refs/remotes/origin/side", "main")
    assert fetch_head_mtime(repo) is None
    assert refs_updated_at(repo) is not None


def test_refs_timestamp_is_recent_for_a_loose_remote_ref(tmp_path: Path):
    repo = make_repo(tmp_path / "repo")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "update-ref", "refs/remotes/origin/side", "main")
    stamp = refs_updated_at(repo)
    assert stamp is not None
    assert (time.time() - stamp.timestamp()) < 300


def test_symbolic_remote_ref_is_not_a_timestamp(tmp_path: Path):
    repo = make_repo(tmp_path / "repo")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/heads/main")
    assert refs_updated_at(repo) is None


def test_refs_updated_at_none_for_a_repo_with_no_refs(tmp_path: Path):
    repo = make_repo(tmp_path / "r")
    assert refs_updated_at(repo) is None


def test_local_only_packed_branches_and_empty_fetch_head_are_not_a_fetch(
    tmp_path: Path,
):
    repo = make_repo(tmp_path / "solo")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "pack-refs", "--all")
    # Some git versions create this file even when there is no remote to fetch.
    (repo / ".git" / "FETCH_HEAD").touch()

    result = _cli("local", str(repo))

    assert result.returncode == 0, result.stderr
    assert "never fetched · base: main" in result.stdout
    assert "[UNREACHABLE] no remote configured" in result.stdout
    assert "stale local state" not in result.stdout
    assert fetch_head_mtime(repo) is None


def _clone_bare_origin(tmp_path: Path) -> Path:
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    origin = tmp_path / "origin.git"
    run(tmp_path, "clone", "--bare", str(src), str(origin))
    return clone_local(origin, tmp_path / "clone")


def test_packed_remote_refs_and_empty_fetch_head_are_not_a_fetch(tmp_path: Path):
    repo = make_repo(tmp_path / "repo")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "update-ref", "refs/remotes/origin/side", "main")
    run(repo, "pack-refs", "--all")
    packed = repo / ".git" / "packed-refs"
    os.utime(packed, (1609459200, 1609459200))
    (repo / ".git" / "FETCH_HEAD").touch()

    assert refs_updated_at(repo) is None


def test_gc_does_not_report_its_time_as_a_fetch(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    clone = clone_local(src, tmp_path / "clone")
    assert fetch_head_mtime(clone) is None
    run(clone, "pack-refs", "--all")
    packed = clone / ".git" / "packed-refs"
    assert packed.exists()
    old = time.time() - 86400
    os.utime(packed, (old, old))
    for ref in (clone / ".git" / "refs" / "remotes").rglob("*"):
        if ref.is_file():
            os.utime(ref, (old, old))
    before = refs_updated_at(clone)
    assert before is not None

    run(clone, "gc", "-q")

    assert packed.stat().st_mtime > old
    assert fetch_head_mtime(clone) is None
    assert refs_updated_at(clone) == before
    result = _cli("local", str(clone), "--no-fetch")
    assert result.returncode == 0, result.stderr
    assert f"fetched {before:%Y-%m-%d %H:%M:%S} · base:" in result.stdout
    assert "never fetched" not in result.stdout


@pytest.mark.parametrize("skip_setting", [None, "skipFetchAll", "skipDefaultUpdate"])
def test_local_scan_preserves_fetch_without_an_eligible_remote(
    tmp_path: Path, skip_setting: str | None
):
    clone = _clone_bare_origin(tmp_path)
    run(clone, "fetch")
    if skip_setting is None:
        run(clone, "remote", "remove", "origin")
    else:
        run(clone, "config", f"remote.origin.{skip_setting}", "true")
    record = clone / ".git" / "FETCH_HEAD"
    # Make the fetch record distinguishable from a clone's older tracking refs.
    for ref in (clone / ".git" / "refs" / "remotes").rglob("*"):
        if ref.is_file():
            os.utime(ref, (1609459000, 1609459000))
    os.utime(record, (1609459200, 1609459200))
    previous = fetch_head_mtime(clone)
    assert previous is not None

    result = _cli("local", str(clone))

    assert result.returncode == 0, result.stderr
    assert fetch_head_mtime(clone) == previous
    assert f"fetched {previous:%Y-%m-%d %H:%M:%S}" in result.stdout
    if skip_setting is None:
        assert "stale local state" not in result.stdout
    else:
        assert "1 of 1 repositories analysed from stale local state" in result.stdout
        assert "[UNREACHABLE]" not in result.stdout


def test_an_active_remote_is_fetched_when_another_is_skipped(tmp_path: Path):
    clone = _clone_bare_origin(tmp_path)
    empty = tmp_path / "empty.git"
    run(tmp_path, "init", "--bare", str(empty))
    run(clone, "remote", "add", "empty", empty.as_uri())
    run(clone, "config", "remote.origin.skipFetchAll", "true")
    run(clone, "config", "remote.empty.skipFetchAll", "false")
    # Keep origin's refs old and skipped: the active remote is empty, so the
    # only record of this run's fetch is the empty FETCH_HEAD it writes.
    old = 1609459000
    for ref in (clone / ".git" / "refs" / "remotes").rglob("*"):
        if ref.is_file():
            os.utime(ref, (old, old))

    result = _cli("local", str(clone))

    assert result.returncode == 0, result.stderr
    assert "fetched 2021-01-01" not in result.stdout
    assert "\nfetched " in result.stdout
    assert "stale local state" not in result.stdout


def test_successful_fetch_from_an_empty_remote_is_fresh(tmp_path: Path):
    repo = make_repo(tmp_path / "repo")
    run(repo, "init", "--bare", str(tmp_path / "empty.git"))
    run(repo, "remote", "add", "origin", (tmp_path / "empty.git").as_uri())

    result = _cli("local", str(repo))

    assert result.returncode == 0, result.stderr
    assert "\nfetched " in result.stdout
    assert "stale local state" not in result.stdout


def test_fetched_repo_uses_fetch_head(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "fetch")
    assert fetch_head_mtime(clone) is not None
    assert refs_updated_at(clone) is not None


def test_fresh_clone_reports_when_its_refs_were_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    clone_local(src, tmp_path / "clone")

    run_command("local", RunOptions(path=tmp_path / "clone", no_fetch=True))
    out = capsys.readouterr().out
    # A fresh clone has no FETCH_HEAD: the timestamp must come from its clone
    # record rather than claiming the repository was never fetched.
    assert "never fetched" not in out
    assert "fetched " in out
    # --no-fetch still warns, because no fetch happened this run.
    assert "stale" in out.lower()


def test_genuinely_stale_state_is_still_flagged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    clone = clone_local(src, tmp_path / "clone")
    run(clone, "fetch")
    # Age every timestamp this tool could read.
    old = time.time() - 90 * 86400
    git_dir = clone / ".git"
    for path in [git_dir / "FETCH_HEAD", *git_dir.glob("refs/remotes/**/*")]:
        if path.is_file():
            os.utime(path, (old, old))

    run_command("local", RunOptions(path=tmp_path / "clone", no_fetch=True))
    assert "stale" in capsys.readouterr().out.lower()


def test_fetch_failure_is_reported_unreachable_and_stale(tmp_path: Path):
    # A failing fetch is the one way a run reads state it could not refresh, so
    # it must surface as [UNREACHABLE] and must mark the run stale. The direct
    # analyse_* tests below this file call the analysis without the CLI's fetch
    # step, so this is the path that actually ships.
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    run(repo, "remote", "add", "origin", "/nonexistent/path.git")

    result = _cli("local", str(repo))

    assert result.returncode == 0, result.stderr
    assert "[UNREACHABLE]" in result.stdout
    assert "fetch failed" in result.stdout
    assert "stale" in result.stdout.lower()


def test_stale_warning_names_the_true_count(tmp_path: Path):
    # The warning names how many of how many. It read "1 of 1" for any run
    # because it was rendered from the first repository alone.
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    scan = tmp_path / "scan"
    for name in ("a", "b"):
        clone_local(src, scan / name)

    result = _cli("local", str(scan), "--no-fetch")

    assert "2 of 2 repositories" in result.stdout


def test_a_local_only_repository_is_not_counted_as_stale(tmp_path: Path):
    # There is nothing to refresh in a repository with no remote, so it must
    # not pad a warning that exists to flag state which could be out of date.
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")

    scan = tmp_path / "scan"
    clone_local(src, scan / "a-clone")
    local = make_repo(scan / "b-local")
    (local / "f.txt").write_text("a\n")
    commit(local, "base")

    result = _cli("local", str(scan), "--no-fetch")

    assert result.returncode == 0, result.stderr
    # Both were analysed; only the one with a remote could be stale, and
    # --no-fetch leaves it so.
    assert "1 of 2 repositories" in result.stdout


def test_a_scan_of_only_local_repositories_has_no_stale_warning(tmp_path: Path):
    repo = make_repo(tmp_path / "local")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")

    result = _cli("local", str(tmp_path), "--no-fetch")

    assert result.returncode == 0, result.stderr
    assert "stale local state" not in result.stdout


def test_stale_warning_fires_when_a_later_repository_is_stale(tmp_path: Path):
    # One stale repo among many is the case worth nagging about, and it is not
    # necessarily the first one. Here two fetches succeed and the last one
    # fails. Three repositories rather than two, so counting the wrong ones
    # changes the total and cannot pass by coincidence.
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")

    scan = tmp_path / "scan"
    clone_local(src, scan / "a-fresh")
    clone_local(src, scan / "b-fresh")
    broken = make_repo(scan / "c-broken")
    (broken / "f.txt").write_text("a\n")
    commit(broken, "base")
    run(broken, "remote", "add", "origin", "/nonexistent/path.git")

    result = _cli("local", str(scan))

    assert "stale" in result.stdout.lower()
    assert "1 of 3 repositories" in result.stdout


# --- exit codes ---------------------------------------------------------------


def test_unknown_command_exits_one():
    result = _cli("bogus-command")
    assert result.returncode == 1, result.stderr
    assert "bogus-command" in result.stderr


def test_unknown_flag_exits_one():
    result = _cli("local", "--bogus-flag")
    assert result.returncode == 1, result.stderr
    assert "bogus-flag" in result.stderr


def test_a_usage_error_is_one_line_and_not_a_traceback():
    # A typo is the user's mistake, not a crash. An unhandled exception would
    # also exit 1, which is why the exit code alone never caught this.
    result = _cli("local", "--bogus-flag")
    assert "Traceback" not in result.stderr
    assert len(result.stderr.strip().splitlines()) == 1


def test_missing_path_exits_one(tmp_path: Path):
    result = _cli("local", str(tmp_path / "nope"), "--no-fetch")
    assert result.returncode == 1, result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("command", ["remote", "merged"])
@pytest.mark.parametrize("value", ["not-a-date", "30d", "2026-1-2", "2026-13-01"])
def test_invalid_since_date_exits_one_without_a_report(
    tmp_path: Path, command: str, value: str
):
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")

    result = _cli(command, str(repo), "--no-fetch", "--since", value)

    assert result.returncode == 1, result.stderr
    assert result.stdout == ""
    assert len(result.stderr.strip().splitlines()) == 1
    assert "--since" in result.stderr
    assert "Traceback" not in result.stderr


def test_a_git_that_cannot_run_exits_two_with_one_line(tmp_path: Path):
    # The tool depends on git, but a machine without it should get a readable
    # failure and the documented "run stopped" code, not a traceback.
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")
    empty_path = tmp_path / "empty-path"
    empty_path.mkdir()

    result = subprocess.run(
        [sys.executable, "-m", "git_ferret.cli", "local", str(repo), "--no-fetch"],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=REPO_ROOT,
        env={**os.environ, "PATH": str(empty_path)},
    )

    assert result.returncode == 2, result.stderr
    assert "Traceback" not in result.stderr
    assert len(result.stderr.strip().splitlines()) == 1


def test_help_exits_zero():
    assert _cli("--help").returncode == 0


def test_findings_alone_exit_zero(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    run(src, "branch", "never-pushed")
    result = _cli("local", str(tmp_path / "src"), "--no-fetch")
    assert result.returncode == 0, result.stderr


def test_valid_run_exits_zero(tmp_path: Path):
    src = make_repo(tmp_path / "src")
    (src / "f.txt").write_text("a\n")
    commit(src, "base")
    for cmd in ("local", "remote", "merged"):
        assert _cli(cmd, str(tmp_path / "src"), "--no-fetch").returncode == 0
