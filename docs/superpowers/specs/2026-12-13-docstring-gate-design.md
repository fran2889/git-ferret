# Docstring coverage and formatting gate

Status: proposed.

Issue: #93, a follow-up to
[`2026-12-06-extended-quality-gate-design.md`](./2026-12-06-extended-quality-gate-design.md).

## Intent

Ruff's `D` rules already require a docstring on every public module, class,
function, and method in `src/git_ferret/`, and the package passes. What is
missing is a visible coverage number, a formatter that reflows the prose, and
the gate wiring. The earlier round deferred both tools so that no filler
docstrings would be written just to satisfy a percentage.

This round keeps the public surface as the boundary. It does not ask for
docstrings on private helpers, nested functions, or tests, and it does not lower
the number to make the current tree pass.

## Goals

- Measure docstring coverage over the public surface of `src/git_ferret/` and
  fail below 100 percent.
- Reflow and format docstrings with one formatter, in `make format` and
  `make format-check`.
- Run the gate in `make check` and `make check-full`, in the CI lint job, in the
  pre-commit hook for formatting, and in the pre-push hook for coverage.
- Describe the gate in `AGENTS.md` and `CONTRIBUTING.md`.
- Keep the existing Ruff `D` rules as the style authority.

## Non-goals

- Docstrings on private helpers, nested functions, or tests.
- Google or NumPy argument sections. Docstrings stay prose; `D417` stays off.
- Reflowing comments, string literals, or code blocks.
- A second formatter or linter for the code itself.
- A custom checker for the one-sentence summary convention. It is prose guidance
  enforced by review, not a third gate.
- Any change to runtime behavior, report output, exit codes, or the write path.

## Anti-goals

- Filler docstrings added to move a coverage number.
- Lowering the floor or excluding a public name to get green.
- A coverage tool whose definition of public contradicts Ruff's, so the two
  gates disagree about the same function.
- A formatter that rewrites prose into something a reader has to repair, such as
  splitting a Sphinx inline literal across lines or mis-indenting a body after a
  two-sentence summary.

## Constraints

- Python 3.14 and the locked uv environment.
- Python stays at 88 columns; LF endings; ASCII prose; no Node toolchain.
- Checks are read-only. Only `make format` writes files.
- `src/git_ferret/` is the measured set. Tests stay out.
- CI runs on Linux x86_64; nightly runs on macOS arm64 and Windows.
- The existing contract stays: findings do not change the exit code,
  `local --update` is the only write path, and the report stays Markdown without
  ANSI escapes.

## Current state

Ruff's `D` rules are selected in `pyproject.toml`. `D203`, `D213`, and `D417`
are ignored for the reasons already recorded there, and there are no `D10x`
ignores. `ruff check --select D src/git_ferret` passes, so every public
definition already has a docstring.

`interrogate` 1.7.0 with its defaults reports 117 definitions, 13 missed, and
88.9 percent coverage. Every miss is a private helper or a nested function, for
example `gitops._ref_exists`, `analysis.remote._detail_for`, and
`cli._aborts_on_interrupt.wrapper`. With `--ignore-semiprivate`,
`--ignore-private`, and `--ignore-nested-functions`, which reproduce Ruff's
public surface, it reports 100 percent.

`docformatter` 1.7.8 at 88 columns for both summaries and descriptions changes
ten files. It splits two Sphinx inline literals across lines, at
`analysis/merged.py` and `config.py`, because it wraps without protecting `...`
spans. At 80 columns for descriptions and 88 for summaries it changes seven
files and about 95 lines, keeps every inline literal intact, and passes
`ruff format --check` and `ruff check`.

The formatter has a second defect the gate cannot see. When a summary line
contains two sentences and the docstring has a description, `docformatter` folds
the second sentence into the description and mis-indents the existing body, or
injects runs of spaces into it. The result is stable on the next run and
`--check` accepts it, and no Ruff `D` rule rejects it. The trigger only needs a
two-sentence summary before a description, so the remedy is a summary
convention, not a repair pass:

- The summary line is one sentence. A second sentence belongs in the
  description.

Three summaries break the convention today: `Config.load`,
`analysis.remote.analyse_remote`, and `cli._toplevel`. The reformat rewords
them, and with that rule the tree is clean and the formatter is idempotent.
`non-cap = ["git"]` also keeps the command name lowercase in
`GitUnavailableError`.

## Approaches considered

### Ruff `D` only

Keep the presence rules and add nothing. This is the smallest change, but it
leaves the issue's measured coverage and prose reflow unaddressed, and it has no
answer for a `# noqa: D` or a future relaxation of the rule set.

### `interrogate` over every definition

Count private helpers and nested functions too, with a floor at the current 88.9
percent. This gives the number more work to do, but it rewards exactly the
filler docstrings the issue warns against, and every new private helper lowers
the score or needs a comment that earns nothing for a reader.

### Public surface plus `docformatter`

Chosen. `interrogate` mirrors the set Ruff already treats as public, and
`docformatter` supplies the reflow. The coverage check is a guard rather than a
new source of style: it catches a suppressed `D` finding or a weakened rule set,
which Ruff alone would not. A floor of 100 is honest because the current public
surface already meets it without filler.

## Decisions

### Coverage

- Tool: `interrogate~=1.7.0`, in the `lint` extra.
- Config in `pyproject.toml`: `fail-under = 100`, `ignore-private = true`,
  `ignore-semiprivate = true`, `ignore-nested-functions = true`.
- The Makefile target also passes `--fail-under 100`, so a config that is not
  discovered cannot fall back to interrogate's default of 80 percent.
- Magic methods and `__init__` stay counted, matching `D105` and `D107`.
- The measured set is `src/git_ferret/` only. `tests/` stays exempt from `D` and
  out of the coverage run.

### Formatting

- Tool: `docformatter~=1.7.8`, in the `lint` extra.
- Config in `pyproject.toml`: `wrap-summaries = 88`, `wrap-descriptions = 80`,
  `non-cap = ["git"]`, `recursive = true`.
- Descriptions wrap at 80, not 88, because 88 splits the two inline literals
  above. The 80 width also matches the Markdown prose width the repository
  already uses. Summaries stay at 88 so a one-line summary can use the Python
  width.
- The summary is one sentence. This is the only reliable way to keep
  `docformatter` from corrupting a docstring that also has a description. A
  second sentence goes in the description.
- The formatter runs before `ruff format` in `make format`, so the code
  formatter has the last word.
- `docformatter --in-place` exits 3 when it changes a file. `make format` treats
  3 as success and 1 or 2 as failure. `--check` keeps 3 as a failure.
- The reformat rewrites the three summary lines above. The inline-literal and
  two-sentence-summary limitations are recorded in `CONTRIBUTING.md`.

### Wiring

- `pyproject.toml`: add both tools to the `lint` extra, the two config sections,
  and refresh `uv.lock`.
- `Makefile`: add `docstring-check` for `interrogate` over `src/git_ferret/`.
  Add `docformatter` to `format-py` and `format-py-check` over the same tree.
  Add `docstring-check` to `check` and `check-full`.
- `.github/workflows/ci.yml`: add `docstring-check` to the lint job's `make`
  line. The job is already in `merge-gate.needs`, so the required-job list does
  not change.
- `.pre-commit-config.yaml`: add a `docformatter` hook limited to
  `src/git_ferret/` at the pre-commit stage, and add `docstring-check` to the
  pre-push `local-gates`.
- `AGENTS.md` and `CONTRIBUTING.md`: state the 100 percent floor, the
  public-only scope, the 88/80 wrap, the one-sentence summary rule, and the
  inline-literal and two-sentence-summary limitations.

## Commit strategy

1. Add both tools to the `lint` extra, add the config sections, and refresh
   `uv.lock`.
2. Reword the three two-sentence summaries and run `docformatter` once in a
   dedicated reformat commit.
3. Add the `docstring-check` target and wire it into `check`, `check-full`, CI,
   and the pre-push hook; add the pre-commit hook.
4. Document the gate in `AGENTS.md` and `CONTRIBUTING.md`.

Each commit keeps the checks it already has green. The reformat is separate so
the wiring diff stays readable.

## Verification

- `make format-py-check` passes after the reformat, and a second
  `docformatter --in-place` run changes nothing.
- `make docstring-check` passes at 100 percent. Removing one public docstring
  makes it fail.
- A one-off AST scan finds no summary line that contains a second sentence.
- `make check` and `make check-full` pass.
- The test suite is unchanged by the reformat.

## Risks

- `docformatter` can split an inline literal, or corrupt a two-sentence summary
  followed by a description, after a future prose edit. The 80 width and the
  one-sentence summary rule avoid both on the current tree; the limitations are
  documented, and the repair is a reword.
- `interrogate` lags new syntax. It failed on PEP 758 under Python 3.12 but
  parses the tree under the project's Python 3.14, which the gate uses. A future
  syntax needs a tool upgrade, the same as any parser.
- The coverage gate duplicates Ruff `D` by design. The duplication is the guard:
  the two tools fail for different reasons, and a suppressed Ruff finding is
  still visible to the AST-based check.

## Left to the builder

- The exact `make` recipe for tolerating `docformatter` exit 3.
- Whether the pre-commit hook uses a `files:` filter or relies on the configured
  tree.
- The commit split where it does not affect reviewability.
- The wording of the `AGENTS.md` and `CONTRIBUTING.md` paragraphs.
