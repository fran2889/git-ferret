# Contributing to git-ferret

Thank you for your interest in contributing to git-ferret! This is the primary
contributor guide.

## Development setup

You need Python 3.14 or newer, git 2.38 or newer because the merge test uses
`merge-tree --write-tree`, GNU make, and [uv](https://docs.astral.sh/uv/). uv
installs Python 3.14 for you when it is missing.

1. **Clone the repository:**

   ```bash
   git clone https://github.com/fran2889/git-ferret.git
   cd git-ferret
   ```

2. **Install dependencies:**

   ```bash
   make install
   make hooks
   ```

   `make install` runs `uv sync --all-extras --locked`, so a fresh checkout is
   ready for the Python-backed targets. The lockfile is committed, and CI
   installs with `uv sync --locked`, so a dependency change has to update
   `uv.lock` in the same pull request. Dependabot uses the `uv` ecosystem for
   that reason. The import package lives under `src/`, so the checkout has to be
   installed before Python code can import it; `make install` is what installs
   it.

   `make hooks` installs the git hooks for this checkout. See the Git hooks note
   below.

3. **Run the tests:**

   ```bash
   make test           # the pytest suite
   make test-coverage  # same tests with a coverage report
   ```

   The suite runs under pytest-xdist by default (`-n auto` in the Makefile), so
   local runs and CI share scheduling. For a serial run, clear the arguments:

   ```bash
   make test PYTEST_ARGS=
   ```

4. **Lint and format:**

   The project uses Ruff for formatting and linting, Pyright in strict mode for
   types, docformatter for docstrings, and interrogate for coverage. Run the
   read-only checks first:

   ```bash
   make format-check
   make lint
   make docstring-check
   make type-check
   ```

   The SPDX header check is part of `make lint`.

   Apply fixes with:

   ```bash
   make format
   make lint-fix
   ```

   The Ruff rule set is strict: 88 columns, five parameters, docstrings,
   security, pathlib, and timezone rules. The conventions the tools cannot check
   are in [Code conventions](#code-conventions).

5. **Run and build:**

   From a checkout, run the CLI with `uv run --no-sync git-ferret ...`. Build
   and smoke-test the wheel with `make smoke`.

`make help` lists every target, and the `Makefile` is authoritative.
`make check` runs the fast local checks while you iterate and must pass before
you continue; `make check-repo` runs the workflow and link checks alone;
`make check-docs` runs the Markdown, YAML, and TOML checks alone; and
`make check-full` is the full gate before you open or push a pull request.
`make check-full` adds coverage, the build, the wheel smoke test, the dependency
audit, workflow linting and security, and documentation links.

Every Python-backed target runs through `uv run --no-sync python`, so plain
`make` uses the environment `make install` built, without resolving it again or
requiring activation. Set `PYTHON` to select a different interpreter; CI sets
`PYTHON=python`. On Windows, `make` is not installed by default; install it, or
run the underlying `uv run --no-sync python -m ...` commands.

If the environment breaks, rebuild it. Every script in `.venv/bin` records the
absolute path of the interpreter that created it, so uninstalling or upgrading
that Python makes all of them fail:

```bash
rm -rf .venv
make install
```

**Git hooks.** `make hooks` installs the [`pre-commit`](https://pre-commit.com)
hooks declared in `.pre-commit-config.yaml`:

- `pre-commit` runs `ruff check --fix` and `ruff format` on staged Python files,
  and `docformatter` on staged files under `src/git_ferret/`. A hook that
  rewrites a file aborts the commit; re-stage and commit again.
- `pre-push` runs `make type-check test check-docs docstring-check`, so the
  slower gates fail before CI sees them.
- `commit-msg` runs `gitlint` with the checked-in `.gitlint` configuration. See
  [Pull request process](#pull-request-process) for the commit rules.

`pre-commit` refuses to install while a `core.hooksPath` is set. A checkout that
used the previous `make hooks` has a local one pointing at the deleted
`.githooks`; clear it once with `git config --local --unset-all core.hooksPath`
before installing. The hooks do not change your global git configuration. The
pre-push hook runs its tools through `make`, which uses the locked environment
without activating it. The per-file hooks call their console scripts through uv
directly. `SKIP=ruff-check git commit` skips one hook.

## Code conventions

Most code conventions are enforced by Ruff and Pyright. Run `make lint`,
`make format-check`, and `make type-check`, and read `pyproject.toml` for the
full rule set; it covers the SPDX header, import order, the five-parameter
limit, docstring presence, complexity, security, pathlib, and timezone rules.

The conventions the tools cannot check are reviewed by hand:

- Step-down order inside a member group: primary entry point first, then its
  helpers in first-use order, then secondary workflows, then teardown. Never
  group by visibility. Place a property and its setter together, ordered by
  first use.
- Module-level declarations: after the module docstring and imports, place types
  and classes, constants, the primary public function or class, then helpers. Do
  not alphabetize.
- Positional parameters: infrastructure dependencies first, then the subject or
  data, then configuration, then callbacks and optional arguments.
- A callable that would exceed the five-parameter limit takes one dependency or
  options object; `RunOptions` is the pattern.
- Public APIs document the contract a caller needs, including injected
  dependencies. Treat untrusted input as `object` and narrow it before use.
- Docstrings: `make docstring-check` measures coverage over the public surface
  of `src/git_ferret/` and fails below 100 percent. Private helpers, nested
  functions, and tests are out of scope. `make format` reflows docstrings with
  docformatter at 88 columns for the summary and 80 for the description. The
  summary is one sentence. docformatter 1.7.8 can split an inline literal or
  corrupt a two-sentence summary followed by a description, and it accepts the
  corrupted result; read the diff and reword rather than lowering the gate.
- Use `from __future__ import annotations` in modules that benefit from it.
- Prose: no em dashes; use a colon, a semicolon, or two sentences. Use the
  Oxford comma.

## Testing

- Add or update tests for every behavior change.
- Name a test for the behavior it proves: third-person present tense, no leading
  `should`, and a title that reads as a statement.
- Use one test module per module under test, named `tests/test_<module>.py`.
  Group with classes or nested functions by behavior or operation in lower-case
  sentence case, and add a group only when it holds several related tests or a
  parameterized group. Group by method or function only when it is the public
  boundary; move a test to the group it belongs to instead of renaming it to
  fit.
- Collapse repeated cases into `pytest.mark.parametrize`, with IDs that read
  correctly after interpolation.
- Pair an output or log assertion with the observable result or side effect it
  accompanies, and assert the side effect before the output. An output call
  alone does not prove the behavior.
- Build real git repositories with `make_repo`, `commit`, `clone_local`, and
  `run` from `tests.helpers`. Mocking git tests the mock, and the behavior worth
  protecting is git's own. Shared fixture builders live in `tests/helpers.py`;
  there is deliberately no `conftest.py`.
- The suite runs on Linux on every pull request and on macOS and Windows
  nightly. Keep subprocess decoding on UTF-8, build paths with `pathlib` rather
  than joining strings with `/`, and let the entry point own the output
  encoding: the CLI reconfigures its streams to UTF-8 rather than the console
  code page.
- Coverage is measured over `src/git_ferret/`, including branch coverage, with a
  floor of 90 in `pyproject.toml`.

## Issue and PR titles and bodies

Every issue and pull request template under [`.github/`](.github/) follows these
rules. Issue templates for [bugs](.github/ISSUE_TEMPLATE/bug-report.yml) and
[enhancements](.github/ISSUE_TEMPLATE/enhancement.md) live in
`.github/ISSUE_TEMPLATE/`; choose the template that matches the report and fill
in the requested details.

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
- Issue titles start with a capital letter, are imperative and descriptive, and
  carry no Conventional Commits type prefix or trailing period. Example:
  `Add dependency review as a required check`.
- Pull request titles are Conventional Commits; see
  [Pull request process](#pull-request-process).
- Issue templates apply `bug` and `enhancement`; add other labels deliberately.
- Issues state acceptance criteria as plain `-` bullets: what must be true, not
  which file changes. Do not use "CI passes" as an acceptance criterion; the
  required checks are the gate. Do not add Markdown checkbox items (`- [ ]`) to
  an issue body; they belong to a pull request Test Plan, where each box records
  a check that was run.

## Pull request process

1. **Create a feature branch:** Name branches `type/kebab-case-slug`, 2 to 4
   words, where `type` is a Conventional Commits type (for example `feat`,
   `fix`, `docs`, or `test`). Match the branch prefix to the type in your PR
   title.

   ```bash
   git checkout -b feat/report-local-upstreams
   ```

2. **Conventional Commits:** We follow the
   [Conventional Commits](https://www.conventionalcommits.org/) specification. A
   subject is `type(scope)?: description`, with the default types `build`,
   `chore`, `ci`, `docs`, `feat`, `fix`, `perf`, `refactor`, `revert`, `style`,
   and `test`. The description starts lowercase and is imperative, with no
   trailing punctuation. The subject has no leading or trailing whitespace, hard
   tabs, or "WIP", and is at most 72 characters. A body is optional; when
   present, put a blank line after the subject, wrap it at 80 columns, and avoid
   trailing whitespace and hard tabs. Match the scope to the module or area you
   changed, for example `cli`, `report`, or `analysis`.

   gitlint enforces these rules on ordinary commits; reviewers check the
   imperative wording. Example commit message: `feat: report local upstreams`.

   A pull request title is squash-merged and parsed by release-please, so it
   must also be a Conventional Commit. The `Semantic Pull Request` workflow
   validates the title and rejects a subject that starts with an uppercase
   letter or ends with a period, except for an ellipsis.

3. **Write tests and update docs:** See [Testing](#testing) for the test
   location and conventions. Update [`README.md`](README.md) when the change is
   user-facing.

4. **Run the checks:** Run the local equivalents of the
   [CI checks](.github/workflows/ci.yml) before you push:

   ```bash
   make check-full
   ```

   `make check` runs the fast checks while you iterate. See
   [Development setup](#development-setup) for the gates and the tools they
   need. `make check-full` needs actionlint, zizmor, lychee, and optionally
   shellcheck on `PATH`, plus network for the audit and zizmor's online audits;
   the CI workflow pins the versions. zizmor runs online when `GH_TOKEN` or
   `GITHUB_TOKEN` is set, offline otherwise. For workflow or documentation
   changes only, `make check-repo` runs the workflow and link checks.

5. **Submit your PR:** Push your branch and open a Pull Request against the
   `main` branch. Follow the [body template](.github/PULL_REQUEST_TEMPLATE.md)
   and its inline guidance. `gh pr create` does not apply the template
   automatically; pass a filled copy with `--body-file`.

## PyPI publishing

PyPI publishing is a separate manual deployment from the GitHub release. See
[docs/PYPI_PUBLISHING.md](docs/PYPI_PUBLISHING.md) for the release flow, the tag
check, the failed-build recovery procedure, and how to publish the released
artifacts.

## License

git-ferret is GPL-3.0-only. By contributing, you agree that your contribution is
licensed under the same terms. See [LICENSE](LICENSE).
