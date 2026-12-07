# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only

"""User-defined gitlint rules for the project's subject conventions.

These cover the part of the commit subject that no standard gitlint rule
checks: the description must start lowercase and must not open with a known
non-imperative verb form. gitlint skips merge, revert, fixup, ``fixup=amend``
and ``squash!`` commits before any rule runs, so those need no handling here.
"""

from __future__ import annotations

import re
from typing import Any

from gitlint.rules import CommitRule, RuleViolation

SUBJECT_RE = re.compile(
    r"^(?P<type>[a-z]+)(?:\((?P<scope>[a-z0-9._/-]+)\))?!?: (?P<description>.+)$"
)

# A small, explicit list rather than a suffix rule: "process" and "address" are
# imperative and end in "s", so rejecting every such word would reject good
# subjects. These are the forms that actually turn up in a commit subject.
NON_IMPERATIVE = frozenset(
    {
        "added",
        "adds",
        "adding",
        "bumped",
        "bumps",
        "bumping",
        "changed",
        "changes",
        "changing",
        "created",
        "creates",
        "creating",
        "documented",
        "documents",
        "documenting",
        "fixed",
        "fixes",
        "fixing",
        "implemented",
        "implements",
        "implementing",
        "improved",
        "improves",
        "improving",
        "made",
        "makes",
        "making",
        "moved",
        "moves",
        "moving",
        "ran",
        "refactored",
        "refactors",
        "refactoring",
        "removed",
        "removes",
        "removing",
        "renamed",
        "renames",
        "renaming",
        "replaced",
        "replaces",
        "replacing",
        "tested",
        "tests",
        "testing",
        "updated",
        "updates",
        "updating",
    }
)


class SubjectImperative(CommitRule):
    """Enforce a lowercase, imperative description after the type prefix."""

    name = "subject-imperative"
    id = "UC1"

    def validate(self, commit: Any) -> list[RuleViolation]:  # noqa: ANN401
        """Return a violation for a non-lowercase or non-imperative description.

        gitlint ships no type marker, so *commit* is genuinely untyped here.
        """
        title = commit.message.title.strip()
        match = SUBJECT_RE.match(title)
        if match is None:
            # CT1 reports the missing or unknown type prefix.
            return []

        description = match.group("description").strip()
        if description and description[0].isupper():
            msg = "the description must start lowercase"
            return [RuleViolation(self.id, msg, title)]

        first_word = description.split()[0].strip("`'\"").lower() if description else ""
        if first_word in NON_IMPERATIVE:
            msg = f"the description must be imperative; '{first_word}' is not"
            return [RuleViolation(self.id, msg, title)]
        return []
