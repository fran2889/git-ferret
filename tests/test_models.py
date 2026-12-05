# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only

"""Tests for the shared finding and report models."""

import unicodedata
from datetime import UTC, datetime
from pathlib import Path

from git_ferret.models import Finding, RepoReport, Status


def test_finding_defaults():
    f = Finding(branch="feat/x", status=Status.NOT_PUSHED)
    assert f.detail == ""
    assert f.emoji == ""


def test_repo_report_is_empty_by_default():
    r = RepoReport(path=Path("/tmp/r"))
    assert r.findings == []
    assert r.worktrees == []
    assert r.skipped_reason is None


def test_status_values_are_exactly_the_documented_set():
    assert {s.name for s in Status} == {
        "OK",
        "NOT_PUSHED",
        "NOT_MERGED",
        "DIVERGED",
        "UPSTREAM_DELETED",
        "CONFLICTS",
        "UNKNOWN",
        "DIRTY",
        "DETACHED",
        "STASH",
        "SHELF",
        "UNREACHABLE",
        "NO_BASE",
        "SAFE_TO_DELETE",
        "UNSAFE_TO_DELETE",
    }


def test_marker_text_distinguishes_a_deletion_candidate_from_a_kept_branch():
    # Both are merged branches. Reporting either of them as [OK] told the reader
    # nothing about which one they were being invited to delete.
    assert Status.SAFE_TO_DELETE.marker == "[SAFE TO DELETE]"
    assert Status.UNSAFE_TO_DELETE.marker == "[UNSAFE TO DELETE]"
    assert Status.OK.marker == "[OK]"


def test_status_is_a_str_enum():
    # StrEnum so markers and statuses compare as strings without conversion.
    assert Status.OK == "OK"
    assert f"{Status.NOT_PUSHED}" == "NOT_PUSHED"


def test_status_marker_texts():
    assert Status.OK.marker == "[OK]"
    assert Status.NOT_PUSHED.marker == "[NOT PUSHED]"
    assert Status.UPSTREAM_DELETED.marker == "[UPSTREAM DELETED]"
    assert Status.SHELF.marker == "[SHELF]"
    assert Status.NO_BASE.marker == "[NO BASE]"


def test_every_status_has_an_emoji():
    # The table is keyed by the enum, so a status added without a glyph would
    # raise here rather than render a blank space in the report.
    assert all(status.emoji for status in Status)


def test_no_two_statuses_share_an_emoji():
    # Sharing is what made the glyphs useless: seven findings wearing a warning
    # sign look alike at a glance, which is the only glance there is.
    glyphs = [status.emoji for status in Status]
    assert len(set(glyphs)) == len(glyphs)


def test_every_status_glyph_is_a_single_wide_codepoint():
    # The report puts one space after the glyph and relies on it being two
    # terminal cells wide. A text-presentation character promoted with U+FE0F
    # is drawn two cells wide but advanced one on some terminals, which eats
    # that space; single-codepoint East Asian Wide emoji advance two cells
    # everywhere, so the gap stays identical across terminals.
    for status in Status:
        glyph = status.emoji
        assert len(glyph) == 1, f"{status}: {glyph!r} is not one codepoint"
        assert unicodedata.east_asian_width(glyph) == "W", (
            f"{status}: {glyph!r} is not wide"
        )


def test_marker_and_emoji_are_separate_concerns():
    # The marker carries the meaning; the emoji is decoration and may be lost.
    assert Status.OK.marker == "[OK]"
    assert Status.OK.emoji == "🟢"


def test_repo_report_is_stale_only_when_nothing_was_refreshed():
    # A successful fetch is fresh; an unfetched or failed one is not.
    assert RepoReport(path=Path("/tmp/r")).is_stale is True
    assert RepoReport(path=Path("/tmp/r"), fetch_attempted=False).is_stale is True
    assert RepoReport(path=Path("/tmp/r"), fetch_failed=True).is_stale is True
    fresh = RepoReport(
        path=Path("/tmp/r"), fetched_at=datetime(2026, 10, 16, tzinfo=UTC)
    )
    assert fresh.is_stale is False
    # No remote means nothing could have been refreshed: local-only is not
    # stale, however long it has been since anything touched it.
    local_only = RepoReport(
        path=Path("/tmp/r"), fetch_attempted=False, has_remote=False
    )
    assert local_only.is_stale is False
