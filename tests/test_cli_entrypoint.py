# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only

"""Tests for what the entry point does around a run.

The exit code itself is covered end to end in ``test_freshness_and_exit.py``,
but those run the CLI in a subprocess and coverage of a subprocess run is not
collected. What is pinned here is the other half: that the output streams are
UTF-8 whatever the console says, that one unreadable repository does not cost
you the other twenty-nine, and that the tool's own usage errors reach the
caller as exit 1.
"""

import io
import os
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import typer

from git_ferret import __version__, cli
from git_ferret.gitcmd import GitError, GitUnavailableError
from tests.helpers import commit, make_repo

if TYPE_CHECKING:
    from collections.abc import Callable

    from git_ferret.config import Config

REPO_ROOT = Path(__file__).resolve().parent.parent


def _main(argv: list[str]) -> int:
    """Run ``main`` with *argv* as its command line; return the exit code."""
    sys.argv = ["git-ferret", *argv]
    try:
        cli.main()
    except SystemExit as exc:
        return int(exc.code or 0)
    return 0


def _hide_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Put an empty directory on PATH so no git can be found."""
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))


def test_a_successful_run_returns_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    make_repo(tmp_path / "r")
    assert _main(["local", str(tmp_path)]) == 0
    assert capsys.readouterr().err == ""


def test_version_is_printed_without_running_a_scan(capsys: pytest.CaptureFixture[str]):
    # The bug report template asks for this, so it has to work without a path
    # and without touching a repository.
    assert _main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"git-ferret {__version__}"


def test_version_matches_the_installed_distribution():
    assert __version__ == version("git-ferret")


def test_version_still_works_when_git_cannot_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    # A broken install is exactly when the version is needed for a bug report,
    # so the environment check must stay out of the way of `--version`.
    _hide_git(tmp_path, monkeypatch)
    assert _main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"git-ferret {__version__}"


@pytest.mark.parametrize("command", ["local", "remote", "merged"])
def test_a_missing_git_is_one_line_and_exit_two(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
):
    # A scan without git cannot produce a trustworthy report. It must say so
    # once and stop, rather than traceback or print every repository as stale.
    make_repo(tmp_path / "r")
    _hide_git(tmp_path, monkeypatch)

    assert _main([command, str(tmp_path), "--no-fetch"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "error: cannot run git" in captured.err
    assert "Traceback" not in captured.err


def test_a_bad_path_is_a_usage_error_even_when_git_cannot_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    # Argument validation comes before the environment check: a typo is still a
    # usage error and exit 1.
    _hide_git(tmp_path, monkeypatch)
    assert _main(["local", str(tmp_path / "nope")]) == 1
    assert "error:" in capsys.readouterr().err


def test_git_disappearing_mid_scan_stops_the_run_with_exit_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    # The per-repository handlers skip a broken repository, so GitUnavailableError
    # must not be one of the errors they catch: a git that vanishes mid-scan has
    # to stop the run rather than leave a partial report that looks complete.
    make_repo(tmp_path / "r")

    def vanish(*_args: object, **_kwargs: object) -> None:
        raise GitUnavailableError("cannot run git")

    monkeypatch.setattr(cli, "analyse_local", vanish)
    assert _main(["local", str(tmp_path)]) == 2
    captured = capsys.readouterr()
    assert "error: cannot run git" in captured.err
    assert "Traceback" not in captured.err


def test_a_missing_path_is_a_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    # A mistyped path must not read as "nothing to report": an empty, exit-0
    # report is indistinguishable from a quiet week.
    assert _main(["local", str(tmp_path / "nope")]) == 1
    assert "error:" in capsys.readouterr().err


def test_a_path_that_is_a_file_is_a_usage_error(tmp_path: Path):
    target = tmp_path / "not-a-directory"
    target.write_text("x")
    assert _main(["local", str(target)]) == 1


def test_an_unknown_flag_is_one_line_and_not_a_traceback(
    capsys: pytest.CaptureFixture[str],
):
    # A typo is the user's mistake, not a crash. The exit code was always 1 --
    # an unhandled exception exits 1 too -- so only the output can tell them
    # apart, which is why this asserts the stderr rather than the code.
    assert _main(["local", "--nonsense"]) == 1
    err = capsys.readouterr().err
    assert "No such option" in err
    assert "Traceback" not in err
    assert len(err.strip().splitlines()) == 1


def test_an_unknown_command_is_one_line_and_not_a_traceback(
    capsys: pytest.CaptureFixture[str],
):
    assert _main(["sideways"]) == 1
    err = capsys.readouterr().err
    assert "sideways" in err
    assert "Traceback" not in err
    assert len(err.strip().splitlines()) == 1


def test_an_interrupt_is_reported_and_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    # Silently exiting 0 would make an interrupted scan indistinguishable from a
    # clean one, which is the one thing a report you script against must not be.
    def interrupted(
        root: Path, warn: Callable[[str], None] | None = None
    ) -> list[Path]:
        del root, warn
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "discover_repos", interrupted)
    assert _main(["local", str(tmp_path)]) == 1
    assert "aborted" in capsys.readouterr().err


def test_an_interrupt_in_a_remote_run_is_reported_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    def interrupted(
        root: Path, warn: Callable[[str], None] | None = None
    ) -> list[Path]:
        del root, warn
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "discover_repos", interrupted)
    assert _main(["remote", str(tmp_path)]) == 1
    assert "aborted" in capsys.readouterr().err


def test_an_explicit_exit_code_from_a_command_is_honoured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Under standalone_mode=False typer hands the code back as a return value
    # rather than raising it, so nothing in main() ever sees a typer.Exit to
    # catch. A command that asked for a code of its own has to get it; dropping
    # the return would silently give it 0 instead.
    app = typer.Typer()

    @app.command()
    def boom() -> None:
        raise typer.Exit(7)

    # A second command so typer keeps this a group: with one command it
    # collapses into a root command that takes no subcommand name, and `boom`
    # below would be read as an unexpected argument rather than run.
    @app.command()
    def other() -> None:
        pass

    monkeypatch.setattr(cli, "app", app)
    assert _main(["boom"]) == 7


def test_one_unreadable_repository_does_not_stop_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    # Auditing thirty repositories and losing all thirty because the twelfth is
    # in a state git cannot read is the wrong trade. The bad one is named, and
    # the good one is still reported.
    broken = make_repo(tmp_path / "broken")
    make_repo(tmp_path / "healthy")
    real = cli.analyse_local

    def refuse(repo: Path, config: Config, base_ref: str | None):
        if repo == broken:
            raise GitError(["status"], 128, "git said no")
        return real(repo, config, base_ref)

    monkeypatch.setattr(cli, "analyse_local", refuse)
    assert _main(["local", str(tmp_path)]) == 0
    err = capsys.readouterr().err
    assert "error analysing" in err
    assert str(broken) in err


@pytest.mark.parametrize("command", ["local", "remote"])
def test_an_unreadable_directory_warning_reaches_stderr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: str
):
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    blocked.chmod(0)
    try:
        try:
            list(blocked.iterdir())
        except PermissionError:
            pass
        else:
            pytest.skip("cannot enforce directory permissions for this user")
        assert _main([command, str(tmp_path), "--no-fetch"]) == 0
    finally:
        blocked.chmod(0o700)
    err = capsys.readouterr().err
    assert "warning: cannot read directory" in err
    assert str(blocked) in err


def test_the_good_repository_is_still_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    healthy = make_repo(tmp_path / "healthy")
    real = cli.analyse_local

    def refuse(repo: Path, config: Config, base_ref: str | None):
        if repo != healthy:
            raise GitError(["status"], 128, "git said no")
        return real(repo, config, base_ref)

    broken = make_repo(tmp_path / "broken")
    monkeypatch.setattr(cli, "analyse_local", refuse)
    assert _main(["local", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert f"## {healthy.name}" in out
    assert broken.name not in out


def test_one_unreadable_repository_does_not_stop_a_remote_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    # `remote` and `merged` share one path through _run, so one case covers
    # both commands.
    make_repo(tmp_path / "r")

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise GitError(["status"], 128, "git said no")

    monkeypatch.setattr(cli, "ANALYSES", {"remote": refuse, "merged": refuse})
    assert _main(["remote", str(tmp_path)]) == 0
    assert "error analysing" in capsys.readouterr().err


def test_a_malformed_config_is_one_line_and_not_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    # A broken config file is a mistake the user can fix, exactly like a typo
    # in a flag, so it gets the same one-line treatment instead of a traceback.
    config = tmp_path / "bad.toml"
    config.write_text("author = [\n")
    monkeypatch.setattr("git_ferret.config.DEFAULT_CONFIG_PATH", config)

    assert _main(["local", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert len(err.strip().splitlines()) == 1
    assert str(config) in err


def test_an_unexpected_failure_is_one_line_and_exits_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    # Exit 1 is reserved for what the caller typed. A run that could not finish
    # is the documented 2, so a script can tell "fix your command" from "come
    # back later" without parsing stderr.
    def boom(root: Path, warn: Callable[[str], None] | None = None) -> list[Path]:
        del root, warn
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(cli, "discover_repos", boom)
    assert _main(["local", str(tmp_path)]) == 2
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert len(err.strip().splitlines()) == 1
    assert "disk on fire" in err


class _RecordingStream:
    """A stream that records how the entry point asks it to encode."""

    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []

    def reconfigure(self, **kwargs: str) -> None:
        self.calls.append(kwargs)


def test_the_entry_point_reconfigures_both_streams_as_utf8(
    monkeypatch: pytest.MonkeyPatch,
):
    # The markers are emoji and a branch name can be any UTF-8, but a redirected
    # Windows stream encodes cp1252 and would raise on the first line. Both
    # streams matter: an unreadable repository reports on stderr.
    out, err = _RecordingStream(), _RecordingStream()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)

    cli._configure_output()  # pyright: ignore[reportPrivateUsage]

    assert out.calls == [{"encoding": "utf-8", "errors": "replace"}]
    assert err.calls == [{"encoding": "utf-8", "errors": "replace"}]


def test_a_stream_that_cannot_be_reconfigured_is_left_alone(
    monkeypatch: pytest.MonkeyPatch,
):
    # StringIO and streams owned by a wrapper have no reconfigure; that is not
    # a reason to fail the run.
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    cli._configure_output()  # pyright: ignore[reportPrivateUsage]


def test_a_closed_stream_does_not_stop_the_run(monkeypatch: pytest.MonkeyPatch):
    # A detached or closed stream raises ValueError from reconfigure. Nothing
    # in main can close one first, but that is no reason to turn an encoding
    # detail into a traceback instead of a report.
    stream = io.TextIOWrapper(io.BytesIO())
    stream.close()
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(sys, "stderr", io.StringIO())

    cli._configure_output()  # pyright: ignore[reportPrivateUsage]


def test_cli_writes_utf8_even_when_the_environment_names_a_legacy_encoding(
    tmp_path: Path,
):
    # A redirected Windows stream picks up the console code page, and forcing
    # cp1252 here reproduces that anywhere. The entry point has to reconfigure
    # both streams, otherwise the first emoji marker stops the run.
    repo = make_repo(tmp_path / "r")
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")

    result = subprocess.run(
        [sys.executable, "-m", "git_ferret.cli", "local", str(tmp_path), "--no-fetch"],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=REPO_ROOT,
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
    )

    assert result.returncode == 0, result.stderr
    assert "🔌" in result.stdout
