# Strict Python quality gate for git-ferret

Issue: <https://github.com/fran2889/git-ferret/issues/87> (follow-up only; this
design covers the Python gate)

## Intent

git-ferret's local and CI gate is narrower than the one the same owner runs on
flix-monkey. Ruff checks a small rule set, pytest has almost no strictness, and
Pyright's strict mode is the only deep check. This change closes that gap with
Python tools and Python conventions, not by copying TypeScript-only rules.

The tool stays read-only outside `local --update`. Report text, exit codes, and
the only write path do not change.

## Goals

- Make Ruff catch whole classes of defects: annotations, security, path
  handling, timezone handling, type-only imports, docstrings, naming,
  complexity, and parameter count.
- Keep Ruff's default five-argument limit and cap cyclomatic complexity at ten.
  The five-argument limit is Ruff's default, not flix-monkey's four; the two
  internal functions that exceed it are refactored.
- Adopt Ruff's 88-column default instead of the existing 100. This is the Python
  ecosystem default, not a PEP 8 literal, and it is a separate mechanical
  reformat.
- Make pytest strict: unknown config keys, unknown markers, unexpected warnings,
  and xpasses fail.
- Keep the 90 percent branch-coverage floor, so the gate does not encourage
  tests for trivial getters.
- Enforce LF line endings in both `.gitattributes` for every text file and the
  Ruff formatter for Python files.
- Tighten Pyright without replacing it: report unnecessary ignores and stop bare
  `type: ignore` comments from silencing errors.
- Keep every exception explicit, local, and explained. A blanket ignore is a
  failure of this change.
- Keep `make check` and `make check-full` as the entry points; no contributor
  has to learn a second command.

## Non-goals

- No Markdown, YAML, or TOML formatting or linting. That is issue #87.
- No new type checker, no mypy in addition to Pyright, and no separate bandit;
  Ruff's `S` rules cover the same ground for this codebase.
- No new runtime dependency. The existing `lint`, `type`, and `test` extras
  already carry every tool this change needs.
- No report wording, exit-code, or command behaviour change.
- No rewrite of historical design notes in `docs/superpowers/specs/`.
- No changes to the untracked `docs/REVIEW.md` or `docs/ci-comparison.md`
  working files.

## Anti-goals

- A gate that is green because a whole directory or rule family was ignored.
- `# noqa` without a rule code, or with a code that no longer fires.
- Bundling Typer's command-line parameters into a struct just to satisfy a
  counter, which would make the CLI surface less obvious.
- Filler tests or filler docstrings written only to move a number.
- Changing displayed timestamps while making them timezone-aware. The same
  wall-clock text must render as before.

## Constraints

- Python 3.14, Ruff 0.17.x, Pyright 1.1.414, pytest 8 or newer, and the locked
  `uv` environment.
- Every git call still goes through `git_ferret/gitcmd.py`.
- Tests still build real git repositories through `tests/helpers.py`; no mocked
  git.
- The gate must stay green on Linux, macOS, and Windows, so no POSIX-only path
  or shell assumption.
- Every Python file keeps its SPDX header. Prose is ASCII and avoids em-dashes.
- Unrelated working-tree changes are preserved.

## Current state

- `[tool.ruff.lint] select` is `E`, `F`, `I`, `UP`, `B`, `RUF`, `PLW1510`, with
  one per-file ignore for Typer in `cli.py`.
- `[tool.ruff] line-length = 100`. At 88, `ruff format` reformats 25 files, and
  7 comment or docstring lines still exceed 88 and must be rewrapped by hand.
- There is no `.gitattributes`; all 80 tracked files are currently `i/lf w/lf`.
- `[tool.pyright]` is already `strict` and currently reports zero errors.
- `[tool.pytest.ini_options]` sets only `testpaths`.
- `[tool.coverage.report] fail_under = 90`, matching `CONTRIBUTING.md`. The
  untracked `docs/ci-comparison.md` says 95 and will need correcting if it is
  ever committed. Current measured coverage is 98.53 percent with branch
  coverage, so 90 is a floor, not a target.
- A trial of the proposed Ruff selection produced 58 findings in `git_ferret/`
  and `scripts/`, and 42 in `tests/`. With the per-file ignores below, the test
  findings fall to 34. At 88 columns, the formatter resolves all but seven long
  comment or docstring lines. The later additions of `FBT`, `ERA`, and `PLR0915`
  add no current findings once the stated exemptions are applied. Most of the
  remainder is mechanical: docstring mood, type-only imports, timezone-aware
  timestamps, and split assertions.
- `filterwarnings = ["error"]` already passes on the current suite.

## Approaches considered

### Chosen: comprehensive Python gate

Enable the rule families that map to flix-monkey's depth, exempt tests from the
rules that do not fit test code, and pay the refactoring cost where the strict
rule finds a real improvement. This is the middle option: it is thorough, but it
leaves prose and config formatting to the follow-up.

### Rejected: focused hardening

Add only the cheap, low-signal-risk families (`C4`, `N`, `PERF`, `PIE`, `PT`,
`PTH`, `RET`, `SIM`, `TC`) plus pytest strictness. It is a small diff, but it
leaves security, annotations, docstrings, complexity, and parameter count
unchecked, which is most of what makes flix-monkey's gate thorough.

### Deferred: whole-repository hygiene

Add Markdown, YAML, and TOML tooling, `interrogate`, and `vulture`. This is
closest to Prettier's scope in flix-monkey, but it is a large prose diff, adds
dependencies, and has more false positives. It is filed as issue #87 so it does
not block this work.

## Rule mapping

| flix-monkey rule                                 | Python equivalent                                                              |
| ------------------------------------------------ | ------------------------------------------------------------------------------ |
| `complexity: 10`, `sonarjs/cognitive-complexity` | `C901` at Ruff's default `max-complexity = 10`                                 |
| `max-params: 4`                                  | `PLR0913` and `PLR0917` at Ruff's default of 5; flix-monkey's 4 is not adopted |
| `no-explicit-any`, explicit return types         | Pyright strict plus `ANN`                                                      |
| `consistent-type-imports`                        | `TC001`, `TC002`, `TC003`                                                      |
| `no-unused-vars`, unused imports                 | `F401`, `F841`, `ARG`, `B007`                                                  |
| `no-console`                                     | `T20`, with the CLI and scripts as documented entry-point exceptions           |
| `no-shadow`                                      | `A` (builtin shadowing), `PLW0621`                                             |
| `eqeqeq`                                         | `E711`, `E712`                                                                 |
| `simple-import-sort`                             | `I001`                                                                         |
| `jsdoc` on the exported surface                  | `D` on public functions, classes, and modules                                  |
| `headers/header-format`                          | `scripts/check_spdx.py` (unchanged)                                            |
| `ban-ts-comment`                                 | `PGH003`, `PGH004`, and Pyright's unnecessary-ignore report                    |

## Decided configuration

### Ruff

Set `line-length = 88` and `target-version = "py314"`. Select:

```toml
select = [
    "E", "W", "F", "I", "N", "UP", "B", "A", "C4", "C901", "D", "DTZ",
    "ERA", "FA", "FBT", "FURB", "G", "ICN", "ISC", "LOG", "PERF", "PIE",
    "PGH", "PLC0415", "PLR0913", "PLR0915", "PLR0917", "PLR2004", "PLW",
    "PT", "PTH", "RET", "RSE", "RUF", "S", "SIM", "SLF", "T10", "T20",
    "TC", "TID", "TRY", "ANN", "ARG", "BLE", "INP",
]
ignore = [
    "D203",   # conflicts with D211
    "D213",   # conflicts with D212
    "D417",   # docstrings are prose, not Google-style argument lists
    "TRY003", # raise-vanilla-args is a style preference, not a defect
]
```

The pylint rules are selected individually rather than through `PL`, so each can
land in its own commit and `PLR0911`/`PLR0912` stay out entirely; `C901` is the
complexity gate.

`EM` (exception-message style) and `TRY003` (raise-vanilla-args) are
deliberately not adopted: they are style preferences and would force churn
without preventing a class of bug. `T20` stays enabled except at entry points
because a library that prints to stdout is a real problem. `FBT` is enabled, but
`cli.py` and tests are exempt because Typer needs one parameter per flag and
tests are not production code; internal functions should use keyword-only
booleans. `ERA` is enabled and has no current findings; it catches commented-out
code. `PLR0915` is enabled at Ruff's default of 50 statements because, unlike
`C901`, it catches long straight-line functions.

The remaining families are not enabled. `ASYNC`, `TD`, `FIX`, `PYI`, `EXE`, and
`INT` have no current findings and no relevant code, so they add no value until
that code appears. `COM` and `Q` conflict with the formatter. Preview rules are
not enabled because they change between releases.

`BLE` is selected even though it has one current finding, because the top-level
handler is the one place a blind except is deliberate; the rule keeps a second
one from appearing elsewhere. `INP` is selected so a new Python package
directory without `__init__.py` fails, with `scripts/` exempt because those
files are run as entry points, not imported.

Configuration:

- `[tool.ruff.lint.mccabe] max-complexity = 10`
- No `[tool.ruff.lint.pylint]` override; Ruff's default `max-args = 5` and
  `max-positional-args = 5` stay.
- `[tool.ruff.lint.isort] known-first-party = ["git_ferret"]`
- `[tool.ruff.lint.flake8-tidy-imports] ban-relative-imports = "all"`
- `[tool.ruff.format] docstring-code-format = true`, `line-ending = "lf"`
- A new `.gitattributes` with `* text=auto eol=lf`.

Values checked against the tool defaults:

- `line-length = 88` is Ruff's and Black's default, and the de facto Python
  ecosystem value. PEP 8 says 79; 88 is the practical compromise. It replaces
  the existing 100, reformats 25 files, and leaves 7 comment or docstring lines
  to rewrap by hand. The reformat lands as its own commit.
- `max-complexity = 10` is Ruff's default for `C901`, so it is not a copied
  value.
- `max-args` and `max-positional-args` are not overridden. Ruff's default is 5.
  flix-monkey's `max-params: 4` is deliberately not adopted; only `_run` and
  `run_command` exceed five and they are refactored.
- Line endings are enforced twice. `.gitattributes` with `* text=auto eol=lf`
  covers every text file in every checkout. Ruff's `line-ending = "lf"` covers
  Python formatting, so a CRLF file fails `format-check` and is normalized by
  `format` even if an editor wrote CRLF after checkout. The two agree; neither
  replaces the other. `.gitattributes` needs a `*.bat text eol=crlf` exception
  only if a batch file is ever tracked; none is today.
- `docstring-code-format = true` is a Ruff option whose default is disabled. It
  is a Python-specific addition, not a flix-monkey copy.
- `fail_under = 90` is the existing floor and the one `CONTRIBUTING.md` states.
  flix-monkey also uses 90. The measured 98.53 percent is headroom, not a
  target, and the floor stays at 90 so trivial getters do not need tests.

#### Prose and long lines

`E501` is the enforcement. It covers comments, docstrings, and string literals,
so any line over 88 fails the gate. Reflow is manual. The seven current lines
are five string literals, one trailing comment, and one docstring.

No prose reflower is added. `docformatter` can wrap docstrings at 88 and has a
`--check` mode, but it would reformat 20 files here and does not touch comments,
so adopting it is a separate decision. A `tokenize`-based comment reflower is
rejected: docstrings carry reST roles and code examples, and comments carry URLs
and structured text, so automated wrapping is more likely to damage meaning than
to help. Long string literals are split with implicit concatenation or shortened
by hand.

Per-file ignores, each with a comment in `pyproject.toml`:

- `tests/**`: `ANN`, `ARG`, `D`, `FBT`, `S101`, `S108`, `S603`, `S607`,
  `SLF001`, `PLR2004`. Test functions do not need return annotations or
  docstrings, pytest fixtures are intentionally unused arguments, assertions are
  the test mechanism, boolean literals in test calls are test data, the `/tmp`
  paths are display labels rather than written files, tests exercise the
  subprocess seam, tests reach private helpers on purpose, and test data is full
  of literal numbers.
- `git_ferret/cli.py`: `B008` (Typer options are declared in defaults), `FBT`
  (Typer needs one parameter per flag, and the boolean flags are the command
  surface), and `T20` (the entry point's stderr warning is the deliberate
  console boundary).
- `git_ferret/report.py`: `PLC0415` (the lazy `rich` imports exist so non-TTY
  output never imports it; `AGENTS.md` names them as the reference case).
- `git_ferret/gitcmd.py`: `S603` and `S607` (the module is the subprocess seam
  and runs `git` from `PATH` with a fixed argument list).
- `scripts/**`: `INP001` (scripts are entry points, not an importable package)
  and `T20` (printing is their output).

`RUF100` stays enabled, so a stale inline `# noqa` fails the gate. Ruff has no
equivalent check for per-file ignores; those stay narrow and are reviewed in the
config diff.

### Pyright

Keep `strict`, the existing include list, Python 3.14, and
`reportMissingTypeStubs = false`. Add:

- `reportUnnecessaryTypeIgnoreComment = true`
- `enableTypeIgnoreComments = false`, so a bare `# type: ignore` cannot hide a
  real error; precise `# pyright: ignore[...]` comments still work.

### pytest

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = ["-ra", "--strict-config", "--strict-markers"]
xfail_strict = true
filterwarnings = ["error"]
```

No marks are defined today, so `--strict-markers` has no current cost and makes
an unregistered marker fail before it silently changes selection.

### Coverage

Keep `source = ["git_ferret"]`, `branch = true`, and `fail_under = 90`. Do not
raise the floor; 90 is deliberate so trivial getters do not need tests. Add
`relative_files = true` and `precision = 1`. Exclude only `pragma: no cover` and
`if TYPE_CHECKING:` lines; do not exclude whole modules.

## Commit strategy

- Land the 88-column reformat first as `style: reformat at 88 columns`, with the
  seven remaining long lines fixed (five string literals, one comment, one
  docstring). Every later rule commit is reviewed against a stable baseline.
- Then one rule family per commit, split further when a family has independent
  fix types (for example `D103` and `D401`). Each commit adds only that rule to
  `select`, adds any per-file ignore it needs, and fixes its findings, so the
  tree is green at every commit.
- Rule families with no findings may share one config-only commit. A no-op rule
  does not need its own review surface.
- Behavior-preserving refactors that a rule depends on land first as their own
  commits: `RunOptions`, the `Status` property renames, the
  `GitUnavailableError` rename, timezone-aware timestamps, type-only imports,
  and docstrings. The rule commit then contains only the config change.
- pytest, Pyright, coverage, and `.gitattributes` are separate config commits.
  The Ruff formatter settings (`line-length`, `line-ending`, and
  `docstring-code-format`) land with the reformat commit.
- Do not combine two rule families in one commit just because they touch the
  same file.

## Source changes forced by the gate

- Introduce `RunOptions` in `cli.py` holding `path`, `no_fetch`, `author`,
  `branch_filter`, `quiet`, and `hide_unmerged`. `_run` and `run_command` take
  it instead of seven and six parameters. This is the only parameter-count
  refactor: the three analysis functions keep their five parameters because
  Ruff's limit is five.
- Do not put `update` in `RunOptions` and do not move the update and summary
  logic into `_run`. `local` keeps its own scan loop because that loop owns the
  only write path and its `## fast-forwarded` summary. `_run` stays the
  read-only path used by `remote`, `merged`, and `run_command`. This keeps the
  safety boundary and the existing test seam exactly where they are:
  `run_command("local", ...)` still exercises read-only local analysis, and the
  `--update` path stays covered through `CliRunner` against the real command, as
  it is today.
- The `remote` and `merged` Typer commands keep their five parameters and need
  no suppression. The `local` command keeps its four.
- Add `.gitattributes` with `* text=auto eol=lf` and set Ruff's
  `line-ending = "lf"`. Every tracked file is already LF, so this is a guard,
  not a renormalization.
- Rename `Status.MARKER` and `Status.EMOJI` to lowercase `marker` and `emoji`,
  and update every call site.
- Rename `GitUnavailable` to `GitUnavailableError` and update imports, catches,
  and tests.
- Make commit and shelf timestamps timezone-aware with
  `datetime.fromtimestamp(value, tz=UTC).astimezone()`. The displayed wall-clock
  text is unchanged.
- Move type-only imports behind `if TYPE_CHECKING:` in source and tests.
- Rewrite the 15 non-imperative public docstrings, add the five missing
  public-function docstrings and the missing package and `__init__` docstrings,
  and add the one missing annotation.
- Replace the four magic `2` comparisons with named constants, use `Path()`
  instead of `Path(".")`, rename unused lambda parameters with a leading
  underscore, and apply the small `PERF401`, `ISC004`, and `RSE102` fixes.
- Add one inline `# noqa: BLE001` to the top-level exception handler with a
  comment explaining that the entry point must turn any unexpected failure into
  exit code 2.

## Test changes

- Update `run_command` calls to build `RunOptions`. Direct analysis calls are
  unchanged. Add a small local helper where that keeps a test readable.
- Add `tzinfo=UTC` to fixed datetimes, split the ten composite assertions, move
  the eleven function-local imports to module scope, and apply the one `PERF401`
  and one `TC003` fix.
- Do not add tests for configuration itself. The gate is verified by running it.

## Documentation

- `AGENTS.md`: describe the rule families, Ruff's five-argument limit and the
  `RunOptions` refactor, the test exemptions, the no-bare-`noqa` policy,
  imperative docstrings, timezone-aware timestamps, and LF line endings through
  `.gitattributes`.
- `CONTRIBUTING.md`: leave the 90 percent floor as it is; note that `make lint`
  now enforces the strict set.
- `README.md`: no change; user-facing behaviour is unchanged.
- Do not touch the untracked review and comparison documents.

## Verification

1. `uv run --no-sync make format-check lint check-spdx typecheck`
2. `uv run --no-sync python -m pytest -W error`
3. `uv run --no-sync make coverage`, confirming the 90 floor and branch coverage
4. `uv run --no-sync make check-full`
5. A pull request run, including the nightly macOS and Windows jobs after merge

## Risks

- The 88-column reformat touches 25 files. Land it alone so the rule commits
  stay reviewable.
- The `RunOptions` refactor touches the CLI test seam. Land it as a separate
  commit so a failure is easy to isolate. It is deliberately confined to the
  read-only path; the `local --update` loop and its summary are not moved.
- `filterwarnings = ["error"]` can surface a new third-party warning on a
  dependency bump. Fix it or add a narrowly scoped filter with a reason, never a
  blanket ignore.
- The timezone change is behaviour-preserving only if `astimezone()` is applied
  after the UTC conversion. Tests assert the rendered strings, not the internal
  datetime.
- `D401` rewrites can change meaning. Keep the prose, change only the mood of
  the first line.

## Left to the builder

- Exact wording of the inline `noqa` comments and the rewritten docstrings.
- Whether `RunOptions` is a frozen dataclass.
- Whether the change lands as one branch with several commits or as a short
  stack.
- Whether to add a local `make fix` alias; the existing `format` and `lint-fix`
  targets are enough.
