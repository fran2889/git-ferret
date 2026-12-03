# Contributing to git-ferret

Thank you for your interest in contributing to git-ferret! This document provides guidelines for
human contributors to ensure a smooth development process.

## Development Setup

You need git 2.38 or newer, GNU make, and [uv](https://docs.astral.sh/uv/). uv installs Python 3.14
for you when it is missing.

1.  **Clone the repository:**

    ```bash
    git clone https://github.com/fran2889/git-ferret.git
    cd git-ferret
    ```

2.  **Install dependencies:**

    ```bash
    uv sync --all-extras --locked
    make hooks
    ```

    The lockfile is committed, and CI installs with `uv sync --locked`, so a dependency change has
    to update `uv.lock` in the same pull request. Dependabot uses the `uv` ecosystem for that
    reason.

    `make hooks` points this repository's `core.hooksPath` at the checked-in `.githooks/` directory,
    and the hooks chain to any global hooks you already have, so nothing is hidden.

    On Windows, `make` is not installed by default; install it, or run the underlying
    `python -m ...` commands through `uv run`.

3.  **Run the tests:**

    ```bash
    uv run --no-sync make test      # the pytest suite
    uv run --no-sync make coverage  # same tests with a coverage report
    ```

4.  **Lint and format:**

    The project uses ruff for formatting and linting, and pyright in strict mode for types. Run the
    read-only checks first:

    ```bash
    uv run --no-sync make format-check
    uv run --no-sync make lint
    uv run --no-sync make check-spdx
    uv run --no-sync make typecheck
    ```

    Apply fixes with:

    ```bash
    uv run --no-sync make format
    uv run --no-sync make lint-fix
    ```

    Code ordering follows the [code ordering rules](./AGENTS.md#code-ordering); ruff enforces import
    order, and the rest is reviewed by hand.

The `uv run --no-sync` prefix uses the environment that `uv sync` just built, without resolving it
again or requiring activation. Run every Python-backed Make target through it; do not activate
`.venv`. `make check` must pass before you open a pull request.

If the environment breaks, rebuild it. Every script in `.venv/bin` records the absolute path of the
interpreter that created it, so uninstalling or upgrading that Python makes all of them fail:

```bash
rm -rf .venv
uv sync --all-extras --locked
```

## Make targets

`make help` lists every target, and the `Makefile` is authoritative. The gates are:

- `make check`: the fast local checks: format, lint, SPDX headers, pyright, and tests.
- `make check-repo`: the workflow and link checks alone, for workflow or documentation changes.
- `make check-full`: the full local check before a PR: the fast checks, the workflow and link
  checks, coverage, the build, the wheel smoke test, and the dependency audit.

Every Python target runs `python -m ...`, so `PYTHON` selects the interpreter. Run targets through
uv so they use the locked environment:

```bash
uv run --no-sync make check
```

CI sets `PYTHON=python` because its interpreter is already prepared by the workflow.

## Git hooks

`make hooks` sets `core.hooksPath` to `.githooks` for this repository only. It does not change your
global git configuration, and it does not install anything outside the checkout.

- `pre-commit` runs `ruff format` and `ruff check --fix` on staged Python files, then re-stages
  them. Only the staged files are touched.
- `pre-push` runs `make typecheck test`, so the two slower gates fail before CI sees them.
- `commit-msg` runs `scripts/check_commit_msg.py`, which enforces the Conventional Commits shape
  and rejects a description that is uppercase, non-imperative, or ends with a period.

The hooks call a configured global `core.hooksPath` first, because setting a local path otherwise
hides the hooks a person already had. The global hook must succeed before the local work runs.

The commit-message checker has unit tests in `tests/test_check_commit_msg.py`. It is code that runs
on every commit, so its edge cases are worth covering.

## Issue and PR bodies

Every issue and pull request template under [`.github/`](.github/) follows these rules.

- Reference related issues and pull requests by number, for example `#123`. Write `Resolves #123`
  so the issue closes when the pull request merges. Do not point at "previous work" or "remaining
  changes", and give the context in the body instead of naming another document.
- Keep the body short. Stay under roughly 1500 characters for an issue and 1000 for a pull request;
  write at length only when the problem is genuinely complex. Pasted diagnostics, headings, and the
  bug form's fixed fields do not count.
- In a Markdown template, omit a section that does not apply instead of leaving it empty.
- Issues state acceptance criteria as plain `-` bullets: what must be true, not which file changes.
  Do not add checkbox items (`- [ ]`) to a body; they belong to a pull request Test Plan, where each
  box records a check that was run.

## Pull Request Process

1.  **Create a feature branch:** Name branches `type/kebab-case-slug`, where `type` is a
    Conventional Commits type (for example `feat`, `fix`, `docs`, or `test`). Match the branch
    prefix to the type in your PR title.

    ```bash
    git checkout -b feat/report-local-upstreams
    ```

2.  **Conventional Commits:** We follow the
    [Conventional Commits](https://www.conventionalcommits.org/) specification. The checked-in
    `commit-msg` hook enforces this. PR titles follow the same format, since PRs are squash-merged
    and the title becomes the commit message. The allowed types are `build`, `chore`, `ci`, `docs`,
    `feat`, `fix`, `perf`, `refactor`, `revert`, `style`, and `test`. Example commit message:
    `feat: report local upstreams`.

    Do not add `Generated by` or `Co-Authored-By` footers to commit messages.

3.  **Write tests:** Add or update tests for behaviour changes. A bug fix needs a test that failed
    before the fix; a feature needs tests for the new path. The suite builds real git repositories;
    see [Tests](#tests).

4.  **Run the checks:** Run the local equivalents of the
    [CI checks](.github/workflows/ci.yml) before you push:

    ```bash
    uv run --no-sync make check-full
    ```

    `make check` runs the fast local checks: format, lint, SPDX headers, pyright, and tests.
    `make check-full` adds the workflow and link checks, coverage, the build, the wheel smoke test,
    and the dependency audit; it needs actionlint, zizmor, lychee, and optionally shellcheck on
    `PATH`, plus network for the audit and zizmor's online audits. The CI workflow pins the
    versions. zizmor runs online when `GH_TOKEN` or `GITHUB_TOKEN` is set, offline otherwise. For
    workflow or documentation changes only, `make check-repo` runs the workflow and link checks.

5.  **Submit your PR:** Push your branch and open a Pull Request against the `main` branch. Follow
    the [body template](.github/PULL_REQUEST_TEMPLATE.md) and its inline guidance. `gh pr create`
    does not apply the template automatically; pass a filled copy with `--body-file`.

    Issue templates for [bugs](.github/ISSUE_TEMPLATE/bug-report.yml) and
    [enhancements](.github/ISSUE_TEMPLATE/enhancement.md) live in `.github/ISSUE_TEMPLATE/`. They
    apply the `bug` and `enhancement` labels. Add any other label deliberately. Do not hand-apply
    Dependabot's automation labels.

## Tests

- The suite builds real git repositories and runs real git commands. Mocking git would test the
  mock, and the behaviour worth protecting here is git's own.
- Fixture builders live in `tests/helpers.py`: `make_repo`, `commit`, `clone_local`, and `run`.
  There is no `conftest.py`; a test calls the builder at the exact path it wants.
- Tests are named for the module or behaviour they cover, for example `tests/test_report.py` or
  `tests/test_end_to_end.py`.
- Coverage is measured over `git_ferret/`, including branch coverage, with a floor of 90 in
  `pyproject.toml`. Cover a distinct path or failure mode rather than duplicating an existing test
  to move the number.
- The suite runs on Linux on every pull request and on macOS and Windows in the nightly workflow.
  Subprocess output is decoded as UTF-8, paths are built with `pathlib`, and the CLI reconfigures
  its output to UTF-8 so redirected reports are lossless rather than limited to the console code
  page.
- New scripts under `scripts/` need unit tests. `scripts/check_spdx.py` and
  `scripts/check_commit_msg.py` are both covered.

## Layout

- `git_ferret/cli.py`: typer commands, usage errors, and the run loop.
- `git_ferret/gitcmd.py`: the only module that calls `subprocess`; every git invocation goes here.
- `git_ferret/discovery.py`: finding repositories and worktrees without descending into them.
- `git_ferret/gitops.py`: fetch, base refs, branch state, and the merge test.
- `git_ferret/analysis/`: the verdicts for `local`, `remote`, and `merged`.
- `git_ferret/report.py`: markdown rendering and the TTY-only rich path.
- `tests/`: the suite and its fixture builders.
- `scripts/`: commit-message checker and SPDX checker.
- `.github/`: CI, release automation, and the issue and pull request templates.

## Documentation

Update `README.md` when user-facing behaviour changes. The README is the user manual. Do not restate
the `Makefile` targets or the `pyproject.toml` configuration in prose; point at them instead.

## CI

The merge gate in `.github/workflows/ci.yml` requires lint (including workflow linting and security
scanning), doc-links, type-check, test, coverage, build, and audit. Dependency review and CodeQL are
separate checks; both must also be required in the `Protect main` ruleset. The test job runs on
Linux on every pull request; the nightly workflow repeats it on macOS and Windows and also checks
external documentation links, and it is not part of the gate. `make check-full` runs the local
equivalents of the CI checks. release-please is the only release path; do not hand-edit versions or
tags. The release flow and the recovery procedure for a failed build are in
[docs/releasing.md](docs/releasing.md).

## AI Agents

If you are an AI agent, please refer to [AGENTS.md](./AGENTS.md) for specialized instructions on
codebase conventions, architectural patterns, and tool usage. If this guide and `AGENTS.md`
disagree, follow this guide and fix `AGENTS.md`.

## License

git-ferret is GPL-3.0-only. By contributing, you agree that your contribution is licensed under the
same terms. See [LICENSE](LICENSE).

Every Python file under `git_ferret/`, `tests/`, and `scripts/` starts with the SPDX header:

```python
# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only
```

`make check` enforces it.
