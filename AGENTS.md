# AGENTS.md

Instructions for AI agents working in this repository. Read this before changing
code. Human contributor guidance lives in [CONTRIBUTING.md](./CONTRIBUTING.md);
if the two disagree, follow `CONTRIBUTING.md` and fix this file.

**git-ferret** is a read-only reporting tool for auditing many local git
repositories at once. It finds branches that are merged, unpushed, diverged, or
safe to delete, and it never deletes anything itself. The only write path is an
explicit `local --update`, which fast-forwards a clean worktree or a clean
unchecked-out branch behind its upstream; the unchecked-out path is skipped
while a rebase, am, or bisect is in progress in the repository.

Stack: Python 3.14, typer and rich for the CLI, pytest for tests, ruff for
formatting and linting, pyright in strict mode for types, and uv for the locked
environment. uv installs Python 3.14 when it is missing. There is no Node.js
toolchain and there must not be one.

## Commands

Run these from the repository root.

- Set up a checkout: `make install` (or `uv sync --all-extras --locked`)
- Run the CLI from the checkout: `uv run --no-sync git-ferret ...`
- Run a Make target: `make <target>`
- Fast local check: `make check`
- Workflow and link checks alone: `make check-repo`
- Docs and config checks alone: `make check-docs`
- Full local check before a PR: `make check-full`
- Install hooks: `make hooks`
- List targets: `make help`
- Try the latest commit:
  `uvx --from git+https://github.com/fran2889/git-ferret git-ferret ...`
- Install the latest commit:
  `uv tool install git+https://github.com/fran2889/git-ferret`

Every target and its exact definition lives in the `Makefile`. Read it rather
than trusting a copy.

### Interpreter and environment

`make install` builds `.venv` from the lockfile. Every Python-backed target runs
through `PYTHON`, which defaults to `uv run --no-sync python`, so plain `make`
uses that environment without activating it or resolving the lockfile again.
Pass `PYTHON=python` only inside an environment you have already activated. The
import package lives under `src/`, so the checkout has to be installed before
Python code can import it; `make install` is what installs it.

`uvx` and `uv tool install` resolve the GitHub repository, not the checkout. Use
`uv run` to test local edits, and `uvx` only to reproduce the released command.

`make check` runs the fast checks while you iterate. `make check-full` is the
full local check to run before opening or updating a pull request; it adds
coverage, the build, the wheel smoke test, the dependency audit, workflow
linting and security, and documentation links. It needs actionlint, zizmor,
lychee, and optionally shellcheck on `PATH`, plus network for the audit and
zizmor's online audits; the CI workflow pins the versions. zizmor runs online
when `GH_TOKEN` or `GITHUB_TOKEN` is set, offline otherwise. For workflow or
documentation changes only, `make check-repo` runs the workflow and link checks.
The nightly macOS and Windows runs, dependency review, and CodeQL are CI-only.
The pre-push hook runs `make type-check test check-docs`, and the pre-commit
hook formats and lints staged Python files.

## Hard constraints

- Read-only by default. `local --update` is the only write path, and only for a
  clean worktree or a clean unchecked-out branch behind its upstream. The
  unchecked-out path is skipped while a rebase, am, or bisect is in progress in
  the repository. Do not add another write.
- Python 3.14 or newer, and git 2.38 or newer because the merge test uses
  `merge-tree --write-tree`.
- Existing README promises must keep holding: read-only behaviour, exit codes,
  and markdown output.
- No product feature should arrive without tests. No new dependency without a
  reason.
- Preserve unrelated working-tree changes in any file you edit.

### Git boundary

- In `src/git_ferret/`, every git invocation goes through
  `src/git_ferret/gitcmd.py`. It is the only module that starts a process; keep
  it that way so the rest of the package stays testable.
- Tests use real git repositories, never a mocked git. Fixtures are built with
  `tests.helpers`, which goes through the same `gitcmd` seam.
- Decode subprocess output as UTF-8 and build paths with `pathlib`, so the
  nightly macOS and Windows runs stay honest.

### Report output

- The report is markdown with no ANSI escapes and no tables in the file.
  Terminal styling happens only in `report.emit` when stdout is a TTY.
- Emoji are decorative. The bracketed marker (`[NOT PUSHED]`,
  `[SAFE TO DELETE]`) carries the meaning on its own. Never move information
  into the emoji.

### Exit codes

- Findings never change the exit code. `0` means the run completed; `1` is a
  usage error, including an unusable config file; `2` is a run that could not
  start or finish, for example because `git` cannot be executed or an unexpected
  error stopped it. Do not turn a finding into a failing exit code.

## Superpowers plans

Plans live in [`docs/superpowers/plans/`](docs/superpowers/plans/) and track
work with `- [ ]` checkboxes. Tick a step only when it is complete: verification
steps once they pass, and artifact steps once the file, commit, branch, or tag
exists. Do not leave finished work unchecked or batch the updates at the end.

Design notes live in [`docs/superpowers/specs/`](docs/superpowers/specs/). They
record decisions at the time; do not rewrite them to match later code.

## Conventions

- Every Python file under `src/git_ferret/` and `tests/` starts with:
  ```python
  # SPDX-FileCopyrightText: 2026 Fran
  # SPDX-License-Identifier: GPL-3.0-only
  ```
- Comments and docstrings explain why the code or configuration is the way it
  is: a git behaviour, a platform difference, or a failure mode the next line
  does not show. Delete text that restates the code, a default, or the rules, or
  explains what the reader can see in the file.
- Keep each reason at the narrowest scope that needs it rather than repeating it
  in the module docstring, the function docstring, and the inline comment.
- Do not leave commented-out code, a `TODO`, or a note about what was removed or
  never implemented; git keeps the history and an issue or a plan tracks planned
  work. Explaining why the present code skips a step is allowed when the skip is
  the behaviour.
- Write a module docstring and docstrings at public-function boundaries, in the
  imperative mood. Omit a docstring on a private helper or a self-evident
  signature; a test module docstring names the behaviour or failure path it
  protects.
- Keep pyright strict clean. Add explicit types at boundaries and avoid `Any`
  unless it is genuinely the type.
- Ruff enforces the strict gate in `pyproject.toml`: 88 columns, five
  parameters, complexity 10, security, pathlib, timezone-aware timestamps, and
  the SPDX header (`CPY001` with an anchored `notice-rgx`). Tests are exempt
  from the annotation, argument, docstring, boolean-trap, and private-access
  rules listed under `[tool.ruff.lint.per-file-ignores]`; do not add a blanket
  ignore.
- Suppress a finding with the narrowest rule code and a reason, for example
  `# noqa: BLE001` or `# pyright: ignore[reportPrivateUsage]`; never use a bare
  `# noqa`. `RUF100` fails a stale suppression, so remove it once the reason no
  longer holds.
- Timestamps are timezone-aware. Convert with
  `datetime.fromtimestamp(value, tz=UTC).astimezone()` when displaying local
  wall time.
- Line endings are LF: `.gitattributes` covers every text file, and the Ruff
  formatter covers Python.
- Markdown is formatted by `mdformat` at 80 columns; YAML is linted by
  `yamllint` at 120 columns; TOML is formatted by `taplo`. `CHANGELOG.md` and
  `uv.lock` are generated and excluded.
- Dead code: there is no vulture pass. Ruff (`F401`, `F841`, `ARG`) and Pyright
  strict cover the mechanical cases; review covers unused dataclass fields and
  deliberate test seams.
- `RunOptions` carries the read-only run options. `local --update` keeps its own
  loop; do not move the only write path into `_run`.
- Imports are sorted by ruff: standard library, third-party, then local. Use
  `from __future__ import annotations` in modules that benefit from it.
- Prose, including comments and docstrings, is ASCII and avoids em-dashes; use a
  colon, a semicolon, or two sentences. Do not cite a plan, spec, review, or
  scratch note as the authority for a rule; state the reason itself.
- Commits use Conventional Commits: `type(scope)?: description`, with the
  default types `build`, `chore`, `ci`, `docs`, `feat`, `fix`, `perf`,
  `refactor`, `revert`, `style`, and `test`. The description starts lowercase
  and is imperative, with no trailing punctuation. The subject has no leading or
  trailing whitespace, hard tabs, or "WIP", and is at most 72 characters. A body
  is optional; when present, put a blank line after the subject, wrap it at 80
  columns, and avoid trailing whitespace and hard tabs.
- gitlint enforces these rules on ordinary commits; reviewers check the
  imperative wording. This applies to pull request titles too.
- Do not add `Generated by` or `Co-Authored-By` footers to commits.
- Update `README.md` when behaviour is user-facing. Do not restate the Makefile
  targets or `pyproject.toml` configuration in the README's prose; point at
  them. The command list above is orientation, and the `Makefile` stays
  authoritative.

### Code ordering

- Imports are the enforced part: ruff sorts them (`I`) and `E402` keeps them
  above module code. In `src/git_ferret/`, a function-level import is reserved
  for a deliberate lazy import or an import cycle; the lazy `rich` imports in
  `report.emit` are the reference.
- Within a class, put fields before methods and dunder methods before other
  methods. ruff has no member-ordering rule, so this is review guidance, not a
  gate.
- Do not alphabetize declarations or reorder untouched code. Keep a private
  helper next to its first caller rather than imposing a caller-before-callee
  order.

## Testing

- Tests live in `tests/test_<module>.py`, named for the module or behaviour they
  cover. Shared fixture builders live in `tests/helpers.py`; there is
  deliberately no `conftest.py`.
- Build real repositories with `make_repo`, `commit`, `clone_local`, and `run`
  from `tests.helpers`. The behaviour worth protecting is git's own, so mocking
  git tests nothing useful.
- Coverage is measured over `src/git_ferret/`, including branch coverage, with a
  floor of 90 in `pyproject.toml`. Do not duplicate an existing test just to
  move the number; cover a distinct path or a distinct failure mode.
- The suite runs on Linux on every pull request and on macOS and Windows
  nightly. Keep subprocess decoding on UTF-8, build paths with `pathlib` rather
  than joining strings with `/`, and let the entry point own the output
  encoding: the CLI reconfigures its streams to UTF-8 rather than the console
  code page.
- The git hooks are the `pre-commit` framework configured in
  `.pre-commit-config.yaml` and installed by `make hooks`. Keep hook behaviour
  out of the suite; the framework owns it.

## GitHub

### Issue and PR bodies

Shared with human contributors:
[CONTRIBUTING.md](./CONTRIBUTING.md#issue-and-pr-bodies). The issue and pull
request templates in [`.github/`](.github/) add the per-template shape. Bug
reports use an issue form, which only renders on the web:
`gh issue create --template` cannot read it, so write a body matching the form's
fields and pass it with `--body-file`. The enhancement and PR templates are
Markdown; `gh` can start from one with `--template`, but that flag cannot
combine with `--body-file`, so write a filled copy to a file and pass
`--body-file`.

- Do not cite a plan, review, scratch note, or committed design spec as context;
  restate the relevant point in the body.
- Respect the body length guidance in `CONTRIBUTING.md`; a short body is
  correct, so do not pad it.
- An acceptance criterion never says "CI passes": the CI jobs below are the
  merge gate.

### Branches, titles, and CI

- Branches: `type/kebab-case-slug`, 2 to 4 words, where `type` matches the PR
  title type. Match the prefix to the title (`refactor/`, not `feat/`, for a
  `refactor:` PR).
- PR titles are squash-merged and parsed by release-please, so they use
  Conventional Commits.
- The `merge-gate` job in `.github/workflows/ci.yml` aggregates the required CI
  jobs; `dependency-review` and `CodeQL` are required separately. Its `needs`
  list is the authoritative set of required jobs. The test job runs on Linux;
  the nightly workflow repeats it on macOS and Windows and checks external
  documentation links, and it is not part of the gate. Run `make check-full`
  locally.
- The `Semantic Pull Request` workflow in
  `.github/workflows/semantic-pull-request.yml` validates the title on `opened`,
  `reopened`, `edited`, and `synchronize`. It uses the action's default
  Conventional Commits types and rejects a subject that starts with an uppercase
  letter or ends with a period, except for an ellipsis. Add its
  `semantic-pull-request` check to the `Protect main` ruleset so it blocks
  merges.
- Issue titles: imperative, descriptive, no trailing period. Issue templates
  apply `bug` and `enhancement`; add other labels deliberately, and never apply
  Dependabot's automation labels by hand.
- Dependabot uses the `uv` ecosystem so its pull requests update `uv.lock` as
  well as `pyproject.toml`.

### Releases

- release-please is the only release path. Do not hand-edit versions, tags, or
  the release manifest; it opens the release pull request and the release
  workflow publishes the draft. The release flow and the recovery procedure for
  a failed build are in `docs/PYPI_PUBLISHING.md`.
- PyPI publishing is manual and lives in
  `.github/workflows/publish-to-pypi.yml`. Do not add a stored token; it uses
  trusted publishing through the protected `pypi` environment.

## Where to look

Read these instead of a copy in this file:

- `Makefile`: every local command and what each gate includes.
- `pyproject.toml`: dependencies, extras, ruff, pyright, pytest, and the
  coverage floor.
- `src/git_ferret/`: the package. `cli.py` is the entry point, `config.py` reads
  user configuration, `gitcmd.py` is the only module that shells out to git,
  `report.py` renders the markdown, and `analysis/` holds the verdicts.
- `tests/`: the suite plus `tests/helpers.py`, the real-repository fixture
  builders.
- `.gitlint`: the rules the `commit-msg` hook runs.
- `.pre-commit-config.yaml`: the git hooks `make hooks` installs.
- `.github/`: workflows, the composite setup action, the actionlint and zizmor
  configs, issue and pull request templates, and Dependabot configuration.
- `docs/PYPI_PUBLISHING.md`: the release flow, the tag check, the failed-build
  recovery procedure, and how to publish the released artifacts to PyPI.
