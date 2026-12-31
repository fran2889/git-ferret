# AGENTS.md

Agent-specific operating rules for this repository. Read
[CONTRIBUTING.md](./CONTRIBUTING.md) first: it is the primary source for setup,
commands, branch and PR rules, tests, and issue bodies. This file adds the
constraints agents tend to violate or that are easy to miss, plus pointers to
the code that owns each rule.

**git-ferret** is an auditing tool for many local git repositories. It finds
branches that are merged, unpushed, diverged, or safe to delete, and it never
deletes anything itself. No branch, index, or worktree is modified except by an
explicit `local --update`, which fast-forwards a clean worktree or a clean
unchecked-out branch behind its upstream; the unchecked-out path is skipped
while a rebase, am, or bisect is in progress in the repository. Every run's
`git fetch` updates remote-tracking refs, and `git merge-tree --write-tree`
writes unreachable tree objects.

Stack: Python 3.14, typer and rich for the CLI, pytest for tests, ruff for
formatting and linting, pyright in strict mode for types, and uv for the locked
environment. uv installs Python 3.14 when it is missing. There is no Node.js
toolchain and there must not be one.

## Change discipline

- Make the smallest change that satisfies the request. Do not add unrequested
  files, abstractions, or scope. Tests and documentation that the repository
  rules require are part of the request, not unrequested additions.
- Cite paths and line ranges. Do not paste or restate code the reader can open.
- Report the behavior change and the verification. Do not enumerate every edit
  or restate the plan.
- When a rule lives in a config or another document, link to it instead of
  copying it.
- Run the smallest relevant check while iterating; `make check` is the fast
  gate. Before claiming a change is complete or pushing, run `make check-full`
  as the completion gate. If tooling or network is unavailable, state which
  gates you did not run. Read the `Makefile` for the targets and
  [CONTRIBUTING.md](./CONTRIBUTING.md) for the prerequisites.
- Do not claim a change has shipped. release-please cuts a GitHub release only
  when its release PR is merged; PyPI publishing is a separate manual step (see
  Releases).

## Hard constraints

- No branch, index, or worktree is modified by default. `local --update` is the
  only path that modifies them, and only for a clean worktree or a clean
  unchecked-out branch behind its upstream. The unchecked-out path is skipped
  while a rebase, am, or bisect is in progress in the repository. Do not add
  another write to branches, the index, or worktrees.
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

## Engineering conventions

- License header: every Python file under `src/git_ferret/` and `tests/` starts
  with:
  ```python
  # SPDX-FileCopyrightText: 2026 Fran
  # SPDX-License-Identifier: GPL-3.0-only
  ```
  Ruff enforces the header through `CPY001` with an anchored `notice-rgx`.
- Ruff enforces the strict gate in `pyproject.toml`: 88 columns, five
  parameters, complexity 10, security, pathlib, timezone-aware timestamps, and
  the SPDX header. Tests are exempt from return annotations, docstrings, boolean
  traps, magic values, subprocess/tmp-path security rules, and private access as
  listed under `[tool.ruff.lint.per-file-ignores]`.
- Keep Pyright strict clean. Add explicit types at boundaries and avoid `Any`
  unless it is genuinely the type.
- Timestamps are timezone-aware. Convert with
  `datetime.fromtimestamp(value, tz=UTC).astimezone()` when displaying local
  wall time.
- Line endings are LF: `.gitattributes` covers every text file, and the Ruff
  formatter covers Python.
- Markdown is formatted by `mdformat` at 80 columns; YAML is linted by
  `yamllint` at 120 columns; TOML is formatted by `taplo`; JSON is formatted by
  `python -m json.tool` at 4-space indentation. `CHANGELOG.md` and `uv.lock` are
  generated and excluded.
- `RunOptions` carries the analysis run options. `local --update` keeps its own
  loop; do not move the update write path into `_run`.
- Imports are sorted by Ruff (`I`), and `E402` keeps them above module code.
  Type-only imports go inside `if TYPE_CHECKING:` (`TC`). In `src/git_ferret/`,
  a function-level import is reserved for a deliberate lazy import or an import
  cycle; the lazy `rich` imports in `report.emit` are the reference.
- Do not include `Generated by ...` or `Co-Authored-By:` footers in commit
  messages.

### Code ordering

Ruff and Pyright have no member-ordering rule, so the class and member group
order is review guidance, not a gate. The general manual ordering rules
(step-down order, module-level declarations, and positional parameters) live in
[CONTRIBUTING.md](./CONTRIBUTING.md#code-conventions). Apply both the group
order stated here and the manual conventions when adding or moving code, and do
not reorder untouched code to satisfy them.

The field source-order and override rules below stay here because human
contributors are unlikely to reorder existing fields, while agents may.

- Class groups: fields; special methods and the constructor; the remaining
  methods in step-down order.
- Fields keep source order within their group. Do not reorder initialized
  fields.
- An override keeps the base class order.

### Docstrings

- Every public module, class, function, and method has a docstring. Ruff's `D`
  rules and `make docstring-check` (interrogate at 100 percent over
  `src/git_ferret/`) enforce it. Private helpers, nested functions, and tests
  are out of scope.
- The summary is one sentence. `make format` reflows docstrings with
  docformatter: summaries and descriptions at 88 columns.
- docformatter 1.7.8 can split a Sphinx inline literal or corrupt a two-sentence
  summary followed by a description, and it accepts the result. Review the diff
  and reword; do not lower the gate.

## Testing

Testing conventions live in [CONTRIBUTING.md](./CONTRIBUTING.md#testing). Agents
must also:

- Do not test what Pyright already enforces, such as annotations, field types,
  or trivial getter and method existence.
- Do not duplicate coverage across tests or layers; each behavior has one test
  that proves it.
- Do not add a test for a trivial accessor only to raise coverage.

## GitHub

### Issue and PR titles and bodies

Follow [CONTRIBUTING.md](./CONTRIBUTING.md#issue-and-pr-titles-and-bodies) for
the title and body rules. The issue and pull request templates in
[`.github/`](.github/) add the per-template shape. Bug reports use an issue
form, which only renders on the web: `gh issue create --template` cannot read
it, so write a body matching the form's fields and pass it with `--body-file`.
The enhancement and PR templates are Markdown; `gh` can start from one with
`--template`, but that flag cannot combine with `--body-file`, so write a filled
copy to a file and pass `--body-file`.

- Do not cite a plan, review, scratch note, or committed design spec as context;
  restate the relevant point in the body.

### CI and required checks

- The `merge-gate` job in `.github/workflows/ci.yml` aggregates the required CI
  jobs. The `Protect main` ruleset also requires `dependency-review`,
  `semantic-pull-request`, and CodeQL; CodeQL is GitHub-managed. `merge-gate`
  covers the jobs in `ci.yml`; run `make check-full` locally to match them.
- The `Semantic Pull Request` workflow is a required check and runs on `opened`,
  `reopened`, `edited`, and `synchronize`. It uses the action's default
  Conventional Commits types; the title rules are in
  [CONTRIBUTING.md](./CONTRIBUTING.md#pull-request-process).
- CI uses the composite action in `.github/actions/setup`, which installs with
  `uv sync --locked` and the requested extra. Dependabot uses the `uv` ecosystem
  so its pull requests update `uv.lock` as well as `pyproject.toml`.
- The test job runs on Linux; the nightly workflow repeats it on macOS and
  Windows and checks external documentation links, and it is not part of the
  gate.

### Releases

- release-please is the only release path. Do not hand-edit versions, tags, or
  the release manifest; it opens the release pull request and the release
  workflow publishes the draft. The release flow and the recovery procedure for
  a failed build are in
  [docs/PYPI_PUBLISHING.md](./docs/PYPI_PUBLISHING.md#recovering-a-failed-release-build).
- PyPI publishing is manual and lives in
  `.github/workflows/publish-to-pypi.yml`. Do not add a stored token; it uses
  trusted publishing through the protected `pypi` environment.

## Where to look

- `Makefile`: every local command and what each gate includes.
- `pyproject.toml`: dependencies, extras, ruff, pyright, pytest, and the
  coverage floor.
- `src/git_ferret/`: the package. `cli.py` is the entry point, `config.py` reads
  user configuration, `discovery.py` finds repositories and worktrees,
  `gitcmd.py` is the only module that shells out to git, `gitops.py` handles
  fetch, base refs, branch state, and the merge test, `report.py` renders the
  markdown, and `analysis/` holds the verdicts.
- `tests/`: the suite plus `tests/helpers.py`, the real-repository fixture
  builders.
- `.gitlint`: the rules the `commit-msg` hook runs.
- `.pre-commit-config.yaml`: the git hooks `make hooks` installs.
- `.github/`: workflows, the composite setup action, the actionlint and zizmor
  configs, issue and pull request templates, and Dependabot configuration.
- [`CONTRIBUTING.md`](CONTRIBUTING.md) and
  [`docs/PYPI_PUBLISHING.md`](docs/PYPI_PUBLISHING.md): contributor and
  publishing guidance.
