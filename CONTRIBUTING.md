# Contributing to git-ferret

Thanks for taking the time to improve the tool. This guide covers the
development setup, the local checks, and the pull request process for human
contributors. If you are an AI agent, read [`AGENTS.md`](AGENTS.md) first: it is
the agent-facing counterpart to this guide, and this file is authoritative if
the two disagree.

## Development setup

You need git 2.38 or newer, GNU make, and [uv](https://docs.astral.sh/uv/). uv
installs Python 3.14 for you when it is missing.

1. **Clone the repository:**

   ```bash
   git clone https://github.com/fran2889/git-ferret.git
   cd git-ferret
   ```

2. **Install dependencies:**

   ```bash
   uv sync --all-extras --locked
   make hooks
   ```

   The lockfile is committed, and CI installs with `uv sync --locked`, so a
   dependency change has to update `uv.lock` in the same pull request.
   Dependabot uses the `uv` ecosystem for that reason.

   `make hooks` installs the git hooks for this checkout; see
   [Git hooks](#git-hooks).

3. **Run the tests:**

   ```bash
   uv run --no-sync make test           # the pytest suite
   uv run --no-sync make test-coverage  # same tests with a coverage report
   ```

   The suite runs under pytest-xdist by default (`-n auto` in the Makefile), so
   local runs and CI share scheduling. For a serial run, clear the arguments:

   ```bash
   uv run --no-sync make test PYTEST_ARGS=
   ```

4. **Lint and format:**

   The project uses ruff for formatting and linting, and pyright in strict mode
   for types. Run the read-only checks first:

   ```bash
   uv run --no-sync make format-check
   uv run --no-sync make lint
   uv run --no-sync make check-spdx
   uv run --no-sync make type-check
   ```

   Apply fixes with:

   ```bash
   uv run --no-sync make format
   uv run --no-sync make lint-fix
   ```

   Code ordering follows the [code ordering rules](./AGENTS.md#code-ordering);
   ruff enforces import order, and the rest is reviewed by hand. The Ruff rule
   set is strict: 88 columns, five parameters, docstrings, security, pathlib,
   and timezone rules. Suppress a finding with a coded `# noqa` and a reason,
   never a bare one.

The `uv run --no-sync` prefix uses the environment that `uv sync` just built,
without resolving it again or requiring activation. Run every Python-backed Make
target through it; do not activate `.venv`. `make check` must pass before you
open a pull request. On Windows, `make` is not installed by default; install it,
or run the underlying `python -m ...` commands through `uv run`.

If the environment breaks, rebuild it. Every script in `.venv/bin` records the
absolute path of the interpreter that created it, so uninstalling or upgrading
that Python makes all of them fail:

```bash
rm -rf .venv
uv sync --all-extras --locked
```

## Make targets

`make help` lists every target, and the `Makefile` is authoritative.
`make check` runs the fast local checks while you iterate; `make check-repo`
runs the workflow and link checks alone; and `make check-full` is the full gate
before a pull request, adding the repository checks, coverage, the build, the
wheel smoke test, and the dependency audit.

`make check-docs` runs the Markdown, YAML, and TOML checks alone. Markdown is
reflowed at 80 columns, YAML is linted at 120, and TOML is formatted with
taplo's defaults. `CHANGELOG.md` and `uv.lock` are generated and excluded.

Every Python target runs `python -m ...`, so `PYTHON` selects the interpreter.
Run targets through uv so they use the locked environment:

```bash
uv run --no-sync make check
```

CI sets `PYTHON=python` because its interpreter is already prepared by the
workflow. The extra tools and network access `check-full` needs are listed in
[`AGENTS.md`](AGENTS.md#interpreter-and-environment).

## Git hooks

`make hooks` installs the [`pre-commit`](https://pre-commit.com) hooks for this
repository. It does not change your global git configuration. `pre-commit`
refuses to install while a `core.hooksPath` is set. A checkout that used the
previous `make hooks` has a local one pointing at the deleted `.githooks`; clear
it once with `git config --local --unset-all core.hooksPath` before installing.

The hooks are declared in `.pre-commit-config.yaml`:

- `pre-commit` runs `ruff check --fix` and `ruff format` on staged Python files.
  It stashes unstaged changes so the hooks see only the staged content, and it
  leaves fixes in the worktree: add them and commit again.
- `pre-push` runs `make type-check test check-docs`, so the slower gates fail
  before CI sees them.
- `commit-msg` runs `gitlint` with the checked-in `.gitlint` configuration. It
  enforces the Conventional Commits shape, the default types, a lowercase first
  character, no trailing punctuation, and no leading or trailing whitespace,
  hard tabs, or "WIP" in the subject. A body is optional; when present, it
  checks the blank line after the subject, 80-column lines, and no trailing
  whitespace or hard tabs. Write the imperative description for review; gitlint
  cannot check grammar. Give a `git merge --squash` commit a Conventional Commit
  subject of its own.

The hooks run their tools through `uv run --no-sync`, so they use the locked
environment without activating it. `SKIP=ruff-check git commit` skips one hook.

## Issue and PR bodies

Every issue and pull request template under [`.github/`](.github/) follows these
rules.

- Reference related issues and pull requests by number, for example `#123`.
  Write `Resolves #123` so the issue closes when the pull request merges. Do not
  point at "previous work" or "remaining changes", and give the context in the
  body instead of naming another document.
- Keep the body short. Stay under roughly 1500 characters for an issue and 1000
  for a pull request; write at length only when the problem is genuinely
  complex. Pasted diagnostics, headings, and the bug form's fixed fields do not
  count.
- In a Markdown template, omit a section that does not apply instead of leaving
  it empty.
- Issues state acceptance criteria as plain `-` bullets: what must be true, not
  which file changes. Do not add checkbox items (`- [ ]`) to a body; they belong
  to a pull request Test Plan, where each box records a check that was run.

## Pull request process

1. **Create a feature branch:** Name branches `type/kebab-case-slug`, where
   `type` is a Conventional Commits type (for example `feat`, `fix`, `docs`, or
   `test`). Match the branch prefix to the type in your PR title.

   ```bash
   git checkout -b feat/report-local-upstreams
   ```

2. **Conventional Commits:** We follow the
   [Conventional Commits](https://www.conventionalcommits.org/) specification,
   and the checked-in `commit-msg` hook enforces the shape, the default types, a
   lowercase first character, and no trailing punctuation. It also rejects
   leading or trailing whitespace, hard tabs, and "WIP" in the subject. Merge,
   revert, fixup, and amend commits pass through, as do `squash!` autosquash
   subjects. The default types are `build`, `chore`, `ci`, `docs`, `feat`,
   `fix`, `perf`, `refactor`, `revert`, `style`, and `test`. Example commit
   message: `feat: report local upstreams`.

   Write the description in the lowercase imperative mood. gitlint enforces the
   lowercase first character; reviewers check the imperative wording. A body is
   optional; when present, wrap it at 80 columns.

   A pull request title is squash-merged and parsed by release-please, so it
   must also be a Conventional Commit. Do not add `Generated by` or
   `Co-Authored-By` footers to commit messages.

3. **Write tests:** Add or update tests for behaviour changes. A bug fix needs a
   test that failed before the fix; a feature needs tests for the new path. The
   suite builds real git repositories; see [Tests](#tests).

4. **Run the checks:** Run the local equivalents of the
   [CI checks](.github/workflows/ci.yml) before you push:

   ```bash
   uv run --no-sync make check-full
   ```

   `make check` runs the fast checks while you iterate. See
   [Make targets](#make-targets) for the gates and
   [`AGENTS.md`](AGENTS.md#interpreter-and-environment) for the tools they need.
   For workflow or documentation changes only, `make check-repo` runs the
   workflow and link checks.

5. **Submit your PR:** Push your branch and open a Pull Request against the
   `main` branch. Follow the [body template](.github/PULL_REQUEST_TEMPLATE.md)
   and its inline guidance. `gh pr create` does not apply the template
   automatically; pass a filled copy with `--body-file`.

   Issue templates for [bugs](.github/ISSUE_TEMPLATE/bug-report.yml) and
   [enhancements](.github/ISSUE_TEMPLATE/enhancement.md) live in
   `.github/ISSUE_TEMPLATE/`. They apply the `bug` and `enhancement` labels. Add
   any other label deliberately. Do not hand-apply Dependabot's automation
   labels.

## Tests

The suite builds real git repositories and runs real git commands. Mocking git
would test the mock, and the behaviour worth protecting here is git's own.
Fixture builders live in `tests/helpers.py`; there is no `conftest.py`.

Coverage is measured over `src/git_ferret/`, including branch coverage, with a
floor of 90 in `pyproject.toml`. Cover a distinct path or failure mode rather
than duplicating an existing test to move the number. New scripts under
`scripts/` need tests too. The cross-platform rules, test naming, and fixture
details are in [`AGENTS.md`](AGENTS.md#testing).

Warnings fail the suite (`filterwarnings = ["error"]` in `pyproject.toml`). Fix
a warning that points at our own code, including a `ResourceWarning` from a
subprocess or file handle. A warning raised inside a dependency is an upgrade
signal: upgrade or pin first, and add a filter scoped to the package, category,
and message only when no fixed release exists, with a comment naming the removal
condition. Never add a blanket `ignore`.

## Layout

The import package lives under `src/`, so an editable install is required to
import it from a checkout. The layout is:

- `src/git_ferret/cli.py`: typer commands, usage errors, and the run loop.
- `src/git_ferret/gitcmd.py`: the only module that calls `subprocess`; every git
  invocation goes here.
- `src/git_ferret/discovery.py`: finding repositories and worktrees without
  descending into them.
- `src/git_ferret/gitops.py`: fetch, base refs, branch state, and the merge
  test.
- `src/git_ferret/analysis/`: the verdicts for `local`, `remote`, and `merged`.
- `src/git_ferret/report.py`: markdown rendering and the TTY-only rich path.
- `tests/`: the suite and its fixture builders.
- `scripts/`: SPDX checker.
- `.gitlint`: the rules the `commit-msg` hook runs.
- `.pre-commit-config.yaml`: the git hooks `make hooks` installs.
- `.github/`: CI, release automation, and the issue and pull request templates.

## Documentation

Update `README.md` when user-facing behaviour changes. The README is the user
manual. Do not restate the `Makefile` targets or the `pyproject.toml`
configuration in prose; point at them instead.

## CI

`.github/workflows/ci.yml` is the merge gate; dependency review and CodeQL are
required separately in the `Protect main` ruleset. The test job runs on Linux on
every pull request, and a nightly workflow repeats it on macOS and Windows and
checks external documentation links. The lint job also runs the Markdown, YAML,
and TOML checks. Run the local equivalent, `make check-full`, before you push.

## Releases

release-please is the only release path; do not hand-edit versions or tags. The
flow and the recovery procedure for a failed build are in
[docs/PYPI_PUBLISHING.md](docs/PYPI_PUBLISHING.md).

## Licence

git-ferret is GPL-3.0-only. By contributing, you agree that your contribution is
licensed under the same terms. See [LICENSE](LICENSE).

## Licence headers

Every Python file under `src/git_ferret/`, `tests/`, and `scripts/` starts with:

```python
# SPDX-FileCopyrightText: 2026 Fran
# SPDX-License-Identifier: GPL-3.0-only
```

`make check` enforces the header.
