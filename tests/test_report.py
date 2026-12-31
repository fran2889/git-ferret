# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only

"""Tests for markdown report rendering."""

import io
import os
import re
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import override

import pytest
from typer.testing import CliRunner

from git_ferret.cli import build_parser
from git_ferret.models import Finding, RepoReport, Status
from git_ferret.report import (
    WARNING_EMOJI,
    emit,
    render_repo,
    render_report,
    render_stale_warning,
)
from tests.helpers import commit, make_repo


def _repo(
    *,
    fetched_at: datetime | None = None,
    fetch_failed: bool = False,
) -> RepoReport:
    return RepoReport(
        path=Path("/tmp/api"),
        base_ref="origin/main",
        fetched_at=fetched_at,
        fetch_failed=fetch_failed,
    )


class _Terminal(io.StringIO):
    """A stream that claims to be a terminal, so ``emit`` takes the rich path."""

    @override
    def isatty(self) -> bool:
        return True


def _on_screen(*blocks: str) -> list[str]:
    """*blocks* as a terminal shows them, one list entry per line.

    The styling is stripped and the right-hand padding that ``rich`` adds to
    fill the width is trimmed, so a test can assert on layout.
    """
    buffer = _Terminal()
    for block in blocks:
        emit(block, buffer)
    plain = re.sub(r"\x1b\[[0-9;]*m", "", buffer.getvalue())
    return [line.rstrip() for line in plain.split("\n")]


def test_render_includes_repo_heading_and_findings():
    rep = _repo()
    rep.findings.append(
        Finding(branch="feat/x", status=Status.NOT_PUSHED, detail="3 commits ahead")
    )
    out = render_report([rep], stale_count=0)
    assert "## /tmp/api" in out
    assert "[NOT PUSHED]" in out
    assert "feat/x" in out


def test_render_uses_absolute_fetch_timestamp():
    rep = _repo(fetched_at=datetime(2026, 10, 16, 9, 41, 2, tzinfo=UTC))
    out = render_report([rep], stale_count=0)
    assert "2026-10-16 09:41:02" in out


def test_finding_line_puts_the_marker_straight_after_the_branch():
    rep = _repo()
    rep.findings.append(
        Finding(
            branch="feat/x",
            status=Status.NOT_PUSHED,
            emoji=Status.NOT_PUSHED.emoji,
            detail="3 commits ahead",
        )
    )
    out = render_report([rep], stale_count=0)
    assert "- ⏫ `feat/x` [NOT PUSHED] 3 commits ahead\n" in out


def test_render_contains_no_ansi_escapes():
    rep = _repo()
    rep.findings.append(Finding(branch="b", status=Status.OK))
    out = render_report([rep], stale_count=0)
    assert "\x1b[" not in out


def test_render_emits_stale_warning_once():
    out = render_report([_repo()], stale_count=2)
    assert "stale" in out.lower()
    assert out.lower().count("stale") == 1


def test_stale_warning_glyph_is_a_single_wide_codepoint():
    # Same rule as the status glyphs: the warning's one space is only reliable
    # if the terminal advances the glyph two cells, which a wide single
    # codepoint guarantees and a U+FE0F promotion does not.
    assert len(WARNING_EMOJI) == 1
    assert unicodedata.east_asian_width(WARNING_EMOJI) == "W"


def test_render_omits_stale_warning_when_none():
    out = render_report([_repo()], stale_count=0)
    assert "stale" not in out.lower()


def test_render_has_no_markdown_tables():
    rep = _repo()
    rep.findings.append(Finding(branch="b", status=Status.OK))
    out = render_report([rep], stale_count=0)
    assert "|" not in out


def test_marker_survives_without_emoji():
    # Emoji are decorative; the marker alone must carry the meaning.
    rep = _repo()
    rep.findings.append(Finding(branch="b", status=Status.CONFLICTS, emoji="❌"))
    out = render_report([rep], stale_count=0)
    assert "[CONFLICTS]" in out


def test_a_missing_emoji_falls_back_to_the_status_glyph():
    # Every call site need not remember to pass one: the status supplies it,
    # so a list reads by shape regardless of who built the finding.
    rep = _repo()
    rep.findings.append(Finding(branch="b", status=Status.DIRTY))
    out = render_report([rep], stale_count=0)
    assert f"- {Status.DIRTY.emoji} `b` [DIRTY]" in out


def test_render_survives_missing_emoji_entirely():
    # And an explicitly blank emoji is the same as none: still a line, still a
    # marker, and still the status's own glyph rather than a bare dash.
    rep = _repo()
    rep.findings.append(Finding(branch="b", status=Status.DIRTY, emoji=""))
    out = render_report([rep], stale_count=0)
    assert f"- {Status.DIRTY.emoji} `b` [DIRTY]" in out


def test_every_finding_separates_the_emoji_from_the_branch():
    # Every status goes through the same formatter, so the one space after the
    # glyph is always there; the glyph table itself is held to wide single
    # codepoints in test_models.
    for status in Status:
        rep = _repo()
        rep.findings.append(Finding(branch="b", status=status))
        out = render_report([rep], stale_count=0)
        assert f"- {status.emoji} `b` {status.marker}" in out


def test_render_shows_base_ref():
    out = render_report([_repo()], stale_count=0)
    assert "origin/main" in out


@pytest.mark.parametrize(
    ("branch", "rendered"),
    [
        ("feat`<x>", "``feat`<x>``"),
        ("`edge`", "`` `edge` ``"),
    ],
    ids=["embedded-backtick-and-angle-brackets", "edge-backticks"],
)
def test_branch_names_are_escaped_as_safe_code_spans(branch: str, rendered: str):
    rep = _repo()
    rep.findings.append(Finding(branch=branch, status=Status.OK))
    out = render_report([rep], stale_count=0)
    assert f"- {Status.OK.emoji} {rendered} [OK]\n" in out


def test_finding_detail_control_characters_stay_on_one_line():
    rep = _repo()
    rep.findings.append(
        Finding(
            branch="b",
            status=Status.SHELF,
            detail='IntelliJ shelf "bad\n\x1b[31m", modified unknown',
        )
    )
    out = render_report([rep], stale_count=0)
    assert "\x1b" not in out
    findings = [line for line in out.splitlines() if line.startswith("- ")]
    assert len(findings) == 1
    assert "\\n" in findings[0]
    assert "\\x1b" in findings[0]


@pytest.mark.skipif(
    os.name != "posix", reason="POSIX allows newline and escape in directory names"
)
def test_repository_path_controls_are_escaped_in_the_heading(tmp_path: Path):
    name = "repo\nwith-\x1b[31m-control"
    repo = make_repo(tmp_path / name)
    (repo / "f.txt").write_text("a\n")
    commit(repo, "base")

    res = CliRunner().invoke(build_parser(), ["local", str(tmp_path), "--no-fetch"])

    assert res.exit_code == 0, res.output
    assert "\x1b" not in res.stdout
    heading = res.stdout.splitlines()[0]
    assert heading.startswith("## ")
    assert "repo" in heading
    assert "control" in heading
    assert "\\n" in heading
    assert "\\x1b" in heading


def test_render_shows_skipped_reason():
    rep = RepoReport(
        path=Path("/tmp/web"), base_ref=None, skipped_reason="no base branch"
    )
    out = render_report([rep], stale_count=0)
    assert "no base branch" in out


def test_every_repo_gets_a_heading_even_when_clean():
    out = render_report(
        [_repo(), RepoReport(path=Path("/tmp/clean"), base_ref="origin/main")],
        stale_count=0,
    )
    assert "/tmp/api" in out
    assert "/tmp/clean" in out


def test_report_has_no_document_title():
    # The first line is the repository itself, not a heading that repeats the
    # tool's name.
    out = render_report([_repo()], stale_count=0)
    assert not out.startswith("# ")
    assert out.startswith("## /tmp/api\n")


def test_safe_to_delete_reason_is_shown():
    rep = _repo()
    rep.findings.append(
        Finding(
            branch="origin/done",
            status=Status.SAFE_TO_DELETE,
            detail="safe to delete: merged into origin/main",
            emoji=Status.SAFE_TO_DELETE.emoji,
        )
    )
    out = render_report([rep], stale_count=0)
    assert "safe to delete" in out
    assert (
        "- 🪣 `origin/done` [SAFE TO DELETE] safe to delete: merged into origin/main\n"
        in out
    )


def test_empty_report_list_renders_nothing():
    out = render_report([], stale_count=0)
    assert out == ""


def test_fetch_failure_is_flagged():
    rep = _repo(fetch_failed=True)
    out = render_report([rep], stale_count=1)
    assert "fetch failed" in out
    # A failed fetch means the run is reading state it could not refresh.
    assert "stale" in out.lower()


def test_fetch_failure_without_a_timestamp_says_so():
    rep = _repo(fetch_failed=True)
    out = render_report([rep], stale_count=1)
    assert "no local refs" in out


def test_heading_is_followed_directly_by_the_fetch_line():
    # The title and the line under it are one unit; only repositories are
    # separated from each other.
    rep = _repo(fetched_at=datetime(2026, 10, 16, 9, 41, 2, tzinfo=UTC))
    out = render_report([rep], stale_count=0)
    assert "## /tmp/api\nfetched 2026-10-16 09:41:02" in out


def test_findings_are_separated_from_the_fetch_line():
    rep = _repo()
    rep.findings.append(Finding(branch="b", status=Status.OK))
    out = render_report([rep], stale_count=0)
    assert "base: origin/main\n\n- " in out


def test_repos_are_separated_by_a_blank_line():
    out = render_report(
        [_repo(), RepoReport(path=Path("/tmp/web"), base_ref="origin/main")],
        stale_count=0,
    )
    assert "## /tmp/api\n" in out
    assert "\n\n## /tmp/web\n" in out


def test_a_skipped_repo_is_separated_from_the_previous_one():
    out = render_report(
        [
            _repo(),
            RepoReport(
                path=Path("/tmp/web"), base_ref=None, skipped_reason="no base branch"
            ),
        ],
        stale_count=0,
    )
    assert "## /tmp/api\n" in out
    assert "\n\n## /tmp/web\n" in out


def test_a_skip_reason_shares_the_header_line():
    # On a second source line it would be one paragraph with the header above
    # it, and the renderer would join them into one line on screen.
    rep = RepoReport(
        path=Path("/tmp/web"), base_ref=None, skipped_reason="no base branch"
    )
    out = render_report([rep], stale_count=0)
    assert "## /tmp/web\nnever fetched · skipped: no base branch\n" in out


def test_a_repo_that_was_never_fetched_is_not_called_empty():
    # fetched_at is None means there are no refs to date the state, which is a
    # local-only repository, not one without commits. "no commits yet" used to
    # contradict the `base: main` printed right beside it.
    rep = RepoReport(
        path=Path("/tmp/local"), base_ref="main", fetched_at=None, fetch_attempted=False
    )
    out = render_report([rep], stale_count=1)
    assert "no commits yet" not in out
    assert "never fetched" in out


def test_stale_warning_is_separated_from_the_last_repo():
    out = render_report([_repo()], stale_count=1)
    assert "base: origin/main\n\n> " in out


def test_repo_heading_is_relative_to_the_scan_root():
    rep = RepoReport(path=Path("/home/dev/src/api"), base_ref="origin/main")
    out = render_report([rep], stale_count=0, root=Path("/home/dev/src"))
    assert "## api\n" in out
    assert "/home/dev/src" not in out


def test_nested_repo_heading_keeps_its_path_below_the_root():
    rep = RepoReport(path=Path("/home/dev/src/work/api"), base_ref="origin/main")
    out = render_report([rep], stale_count=0, root=Path("/home/dev/src"))
    assert "## work/api\n" in out


def test_the_scan_root_itself_is_named_as_dot():
    rep = RepoReport(path=Path("/home/dev/src"), base_ref="origin/main")
    out = render_report([rep], stale_count=0, root=Path("/home/dev/src"))
    assert "## .\n" in out


def test_a_repo_outside_the_root_keeps_its_full_path():
    # Discovery cannot produce one, but a report that lost its own subject
    # because of a relative-path calculation would be worse than a long path.
    rep = RepoReport(path=Path("/elsewhere/api"), base_ref="origin/main")
    out = render_report([rep], stale_count=0, root=Path("/home/dev/src"))
    assert "## /elsewhere/api\n" in out


def test_without_a_root_the_full_path_is_shown():
    out = render_report([_repo()], stale_count=0)
    assert "## /tmp/api\n" in out


def test_streaming_one_repository_at_a_time_equals_the_whole_document():
    # The CLI streams and the document renderer batches. If they ever disagree
    # about spacing, a report looks right on screen and wrong in a file.
    api = _repo()
    api.findings.append(Finding(branch="feat/x", status=Status.NOT_PUSHED))
    web = RepoReport(
        path=Path("/tmp/web"), base_ref=None, skipped_reason="no base branch"
    )

    streamed = render_repo(api, root=Path("/tmp")) + render_repo(web, root=Path("/tmp"))
    streamed += render_stale_warning(stale_count=0, total=2)

    assert streamed.rstrip() + "\n" == render_report(
        [api, web], stale_count=0, root=Path("/tmp")
    )


def test_streaming_a_stale_report_equals_the_whole_document():
    # The footer is part of the document, so its spacing has to survive the
    # streaming path too, not only the batched renderer.
    api = _repo()
    api.findings.append(Finding(branch="feat/x", status=Status.NOT_PUSHED))

    streamed = render_repo(api, root=Path("/tmp"))
    streamed += render_stale_warning(stale_count=1, total=1)

    assert streamed.rstrip() + "\n" == render_report(
        [api], stale_count=1, root=Path("/tmp")
    )


def test_screen_keeps_the_fetch_line_directly_under_the_title():
    # rich pads a heading with a blank line, which would split one header in
    # two and leave the reader wondering which repository the stamp belongs to.
    rep = _repo(fetched_at=datetime(2026, 10, 16, 9, 41, 2, tzinfo=UTC))
    lines = _on_screen(render_repo(rep))
    assert lines[0] == "/tmp/api"
    assert lines[1] == "fetched 2026-10-16 09:41:02 · base: origin/main"


def test_screen_separates_one_repository_from_the_next():
    lines = _on_screen(render_repo(_repo()), render_repo(_repo()))
    second = lines.index("/tmp/api", 1)
    assert lines[second - 1] == ""


def test_screen_separates_findings_from_the_line_above_them():
    rep = _repo()
    rep.findings.append(Finding(branch="b", status=Status.OK))
    lines = _on_screen(render_repo(rep))
    assert lines[2] == ""
    assert "[OK]" in lines[3]


def test_screen_keeps_the_gap_between_the_emoji_and_the_branch():
    # The gap is a terminal problem, so it has to survive rich's markdown
    # rendering as well as the raw text. Every glyph is a wide single
    # codepoint, so one space is enough and lands in the same place.
    for status in (Status.DIVERGED, Status.SHELF):
        rep = _repo()
        rep.findings.append(Finding(branch="b", status=status))
        lines = _on_screen(render_repo(rep))
        finding = next(line for line in lines if status.marker in line)
        assert f"{status.emoji} b {status.marker}" in finding


def test_screen_shows_a_skip_reason_where_the_file_does():
    rep = RepoReport(
        path=Path("/tmp/web"), base_ref=None, skipped_reason="no base branch"
    )
    lines = _on_screen(render_repo(rep))
    # Screen and file carry the same words, and the newline between them is
    # still a newline rather than a space.
    assert lines[1] == "never fetched · skipped: no base branch"
    assert lines[2] == ""


def test_screen_starts_at_the_first_repository():
    # There is no document title, so the first line is the first repository,
    # and it still hugs its own fetch stamp.
    lines = _on_screen(render_repo(_repo()))
    assert lines[0] == "/tmp/api"
    assert "git-ferret" not in "\n".join(lines)


def test_screen_shows_the_stale_warning_after_the_report():
    lines = _on_screen(
        render_repo(_repo()), render_stale_warning(stale_count=1, total=3)
    )
    assert any("1 of 3 repositories" in line for line in lines)
    assert lines.index("/tmp/api") < next(
        index for index, line in enumerate(lines) if "1 of 3 repositories" in line
    )


def test_a_failed_fetch_with_a_timestamp_names_the_state_it_read():
    # The two facts a reader needs: the refresh failed, and the report below is
    # from this timestamp rather than from now.
    rep = _repo(
        fetched_at=datetime(2026, 10, 16, 9, 41, 2, tzinfo=UTC), fetch_failed=True
    )
    out = render_report([rep], stale_count=1)
    assert "fetch failed; analysed from state as of 2026-10-16 09:41:02" in out


def _strict_stream(encoding: str) -> tuple[io.TextIOWrapper, io.BytesIO]:
    """A stream that enforces *encoding* on write, as a real stdout does."""
    raw = io.BytesIO()
    return io.TextIOWrapper(raw, encoding=encoding, errors="strict", newline=""), raw


def test_emit_leaves_utf8_output_untouched():
    # The entry point configures its streams as UTF-8, so emit writes text
    # unchanged rather than trying to encode it to the console's code page.
    stream, raw = _strict_stream("utf-8")
    text = "⏫ `b` [NOT PUSHED]\n"
    emit(text, stream)
    stream.flush()
    assert raw.getvalue() == text.encode()
