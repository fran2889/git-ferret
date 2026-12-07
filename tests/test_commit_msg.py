# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only

"""Tests for the committed .gitlint configuration and its user-defined rules.

These run the real gitlint CLI on message files, which is how the commit-msg
hook uses it. The hook itself, and the way git hands it a message, is covered
in tests/test_githooks.py.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def gitlint_bin() -> str:
    """Return the gitlint console script installed next to the interpreter."""
    for name in ("gitlint", "gitlint.exe"):
        candidate = Path(sys.executable).with_name(name)
        if candidate.is_file():
            return str(candidate)
    found = shutil.which("gitlint")
    assert found is not None, "gitlint is missing; run make install"
    return found


def _message(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "COMMIT_EDITMSG"
    path.write_text(body, encoding="utf-8")
    return path


def lint(tmp_path: Path, body: str) -> subprocess.CompletedProcess[str]:
    """Lint *body* as a commit message file and return gitlint's result."""
    path = _message(tmp_path, body)
    return subprocess.run(
        [gitlint_bin(), "--msg-filename", str(path)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    "body",
    [
        "feat: add --version\n",
        "fix(cli): handle a missing path\n",
        "feat(api)!: drop the legacy flag\n",
        "docs: update the readme\n",
        "ci: run the suite on windows\n",
        "revert: restore the old parser\n",
        "chore: bump the lockfile\n",
        "test: cover the commit checker\n",
        "build: pin the build backend\n",
        "perf: avoid a second fetch\n",
        "refactor: split the report renderer\n",
        "style: wrap the long line\n",
        # A word ending in "s" is not automatically rejected.
        "chore: process the report\n",
        # A body is optional.
        "feat: add a thing\n\nA longer explanation.\n",
    ],
)
def test_valid_messages_pass(tmp_path: Path, body: str) -> None:
    assert lint(tmp_path, body).returncode == 0


@pytest.mark.parametrize(
    "body",
    [
        "feat add --version\n",
        "feature: add a thing\n",
        "Feat: add a thing\n",
        "feat: Add a thing\n",
        "feat: add a thing.\n",
        "feat: added a thing\n",
        "feat: adds a thing\n",
        "feat: adding a thing\n",
        "fix: fixed the bug\n",
        "fix: fixes the bug\n",
        "fix: fixing the bug\n",
        "docs(scope): updated the docs\n",
        "chore: bumping the version\n",
        "ci: ran the suite\n",
        "feat: \n",
        "feat:  \n",
    ],
)
def test_invalid_messages_are_rejected(tmp_path: Path, body: str) -> None:
    assert lint(tmp_path, body).returncode != 0


@pytest.mark.parametrize(
    "body",
    [
        "Merge branch 'main'\n",
        "Merge pull request #12 from fran2889/feat/x\n",
        'Revert "feat: add a thing"\n',
        "fixup! feat: add a thing\n",
        "squash! fix: repair the parser\n",
        "amend! docs: rewrite the guide\n",
    ],
)
def test_git_generated_subjects_pass_through(tmp_path: Path, body: str) -> None:
    assert lint(tmp_path, body).returncode == 0


def test_a_squash_merge_template_needs_the_hook_guard(tmp_path: Path) -> None:
    """gitlint does not recognise the subject ``git merge --squash`` writes.

    The commit-msg hook passes that template through before calling gitlint;
    this pins the upstream behaviour the guard exists for.
    """
    body = "Squashed commit of the following:\n\ncommit abc\n"
    assert lint(tmp_path, body).returncode != 0


def test_an_empty_message_is_rejected(tmp_path: Path) -> None:
    assert lint(tmp_path, "\n# only comments\n").returncode != 0


def test_the_imperative_rule_explains_a_non_imperative_verb(tmp_path: Path) -> None:
    result = lint(tmp_path, "feat: adds a thing\n")
    assert "must be imperative" in result.stderr
