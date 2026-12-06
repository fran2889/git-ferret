# Extended quality gate: Markdown, YAML, TOML, and dead code

Status: proposed.

Issue: #87, a follow-up to
[`2026-12-04-strict-quality-gate-design.md`](./2026-12-04-strict-quality-gate-design.md).

## Intent

The strict Python gate is merged and green. The files that describe and
configure the project are still unchecked: 18 tracked Markdown files, 12
YAML files, and 2 TOML files. The earlier design deferred them to this
issue, together with docstring coverage and dead-code detection.

The decisions taken in this round:

- Markdown prose is reflowed to one width, in a commit of its own.
- Docstrings are addressed separately, so no docstring tool lands here.
- Dead code is handled by a written decision plus the one real finding,
  not by a new tool.

## Goals

- Gate the tracked Markdown, YAML, and TOML files in `make check` and
  `make check-full`, in CI, and in the pre-push hook.
- Reflow Markdown prose once, at a documented width, without a Node
  toolchain.
- Keep every check read-only in the gate; only `make format` rewrites
  files.
- Document the new gate in `AGENTS.md` and `CONTRIBUTING.md`.
- Leave untracked working files alone, including `docs/REVIEW.md` and
  `docs/ci-comparison.md`.

## Non-goals

- Docstring coverage or docstring formatting. This is a separate change.
- A dead-code detector. Vulture is rejected below.
- JSON tooling. Release-please parses its own two files.
- Formatting `CHANGELOG.md` or `uv.lock`. Release-please generates the
  first; uv generates the second.
- Any change to runtime behavior, exit codes, report output, or the
  read-only promise.

## Anti-goals

- A gate that rewrites files while checking them. Checks must be
  deterministic and read-only.
- A tool that reorders `pyproject.toml` keys or changes packaging
  metadata semantics.
- A Node.js toolchain, now or later.
- Filler docstrings added to satisfy a number.

## Constraints

- Python 3.14 and the locked uv environment.
- Python files keep the 88-column Ruff width; Markdown, YAML, and TOML
  get their own widths.
- Prose is ASCII and avoids em-dashes.
- LF line endings.
- Tools run from the repository root against tracked files only.
- CI runs on Linux x86_64; nightly runs on macOS arm64 and Windows. Local
  development is expected to work on those platforms too.
- The existing contract stays: findings do not change the exit code,
  `local --update` is the only write path, and the report stays Markdown
  without ANSI escapes.

## Current state

Counts from `HEAD`:

| Kind     | Tracked | Notes                                            |
| -------- | ------- | ------------------------------------------------ |
| Markdown | 18      | 17 excluding `CHANGELOG.md`                      |
| YAML     | 12      | workflows, issue forms, dependabot, tool configs |
| TOML     | 2       | `pyproject.toml`, `.lychee.toml`                 |
| JSON     | 2       | release-please config and manifest               |

Existing coverage:

- `actionlint` 1.7.12 checks workflow expressions, shells, and syntax.
- `zizmor` 1.33.1 checks workflow security.
- `lychee` checks documentation links.
- Ruff's `D` rules require docstrings at the public surface.
- Nothing checks Markdown style, the YAML files actionlint does not read,
  or TOML style.

Measured findings on the current tree:

- `mdformat` structural pass, `--wrap keep --number`: 467 changed lines
  across 12 files, including 49 `---` thematic breaks.
- `mdformat --wrap 80 --number`: 3,208 changed lines across 15 files.
  Width 88 gives 3,147; width 100 gives 1,615.
- Prettier 3.10.1 at 80 for comparison: about 4,100 changed lines.
- `yamllint` defaults: 38 line-length, 12 document-start, 24 comment
  spacing, and 6 truthy-key findings.
- `yamllint` tuned: 2 line-length findings, both in
  `.github/ISSUE_TEMPLATE/bug-report.yml`.
- `taplo fmt --check`: `pyproject.toml` fails, 149 mechanical lines;
  `.lychee.toml` already passes.
- `vulture` with test files as usage context: one real finding,
  `WorktreeInfo.dirty_detail`. The rest are deliberate test seams.

## Approaches considered

### Chosen: per-format defaults with the smallest useful overrides

Use one tool per format, install it through uv where possible, and keep
the configuration close to the tool default:

- Markdown: `mdformat` plus the GFM and frontmatter plugins.
- YAML: `yamllint`.
- TOML: `taplo`.
- Dead code: no tool, one field removed, decision recorded.

This gives a small dependency surface, real fixes, and a gate that is
fast enough for `make check` and the pre-push hook.

### Rejected: Prettier or markdownlint

Prettier would reproduce the style already used in `flix-monkey`: 80
columns for Markdown prose, 120 for code and YAML, 4-space indentation.
But it requires Node, which the project forbids. `markdownlint` is also a
Node tool and does not reflow prose by itself.

### Rejected: rumdl

`rumdl` lints and fixes Markdown structure, but it does not reflow
paragraphs. The user asked for prose reflow, so a lint-only tool would
not meet the requirement. Its default rule set also produced over 1,200
findings, mostly line length, before tuning.

### Rejected: pyproject-fmt or tombi

`pyproject-fmt` sorts keys and inserts classifiers, which changes
packaging metadata rather than only formatting it. `tombi` moves sections
and sorts keys by default. `taplo` preserves key order and comments and
still normalizes indentation and arrays, so it is the narrower tool.

### Rejected: vulture with an allowlist

Vulture reported eight items at 60 percent confidence: four deliberate
test seams, three Typer command functions hidden behind decorators, and
`dirty_detail`. An allowlist would encode the test seams as permanent
exceptions. The seams are real, and only one item is genuinely dead, so
the tool would add maintenance without adding much signal.

### Deferred: interrogate and docformatter

`interrogate` reports docstring coverage only; it has no formatter.
Docstring formatting would require `docformatter`, a separate tool and a
separate decision. The user chose to address docstrings separately, so
neither lands here.

## Decisions

### Markdown

Tool set:

- `mdformat~=1.0`
- `mdformat-gfm~=1.0`
- `mdformat-frontmatter~=2.2`

`mdformat` 1.0 reads the nearest `.mdformat.toml`, so an ambient config
can change the result or silently exclude files. A config containing
`exclude = ["*.md"]` makes `mdformat --check` exit 0 without checking
anything, and a config in a subdirectory overrides the repository root.

The repository therefore tracks one `.mdformat.toml` at the root:

```toml
wrap = 80
number = true
extensions = ["gfm", "frontmatter"]
```

The root config shadows any config in the contributor's home directory.
The Markdown targets reject tracked or untracked nested
`.mdformat.toml` files, so a subdirectory cannot override it. The file
has no `exclude` key: the gate selects files with `git ls-files` instead,
so a config cannot silently skip the corpus.

Tables keep their padding, which matches Prettier and `flix-monkey`.

`CHANGELOG.md` is excluded with a Git pathspec. Release-please owns it,
and reformatting it would conflict with generated release notes.

The frontmatter plugin is required. Without it, `mdformat` turns the
`---` block in `.github/ISSUE_TEMPLATE/enhancement.md` into a thematic
break and a heading, destroying the issue template.

The work is split into two commits, as the user asked:

1. Structural pass with `--wrap keep --number`.
2. Prose reflow with `--wrap 80 --number`.

The gate runs `mdformat --check` with the root config over tracked
Markdown except `CHANGELOG.md`.

Known style changes, accepted:

- `---` becomes 70 underscores.
- Tables are padded.
- Nested lists indent two or three spaces, not four.
- Ordered lists are renumbered consecutively because of `--number`.
- A blank line between two bullet lists makes one loose list in
  CommonMark, so some plan sections gain blank lines between items.

The structural commit is reviewed first, then the reflow commit. The
reflow commit is large by nature; reviewing the tool and the width
matters more than reading every wrapped line.

### YAML

Tool: `yamllint~=1.38`.

Configuration lives in `.yamllint.yml` because yamllint does not read
`pyproject.toml`. The file is:

```yaml
extends: default
rules:
    document-start: disable
    line-length:
        max: 120
    truthy:
        check-keys: false
    comments:
        min-spaces-from-content: 1
```

Each override has a reason:

- `document-start`: GitHub files do not start with `---`.
- `line-length`: 120 matches the `flix-monkey` Prettier width for YAML.
  At 120, only two findings remain.
- `truthy`: GitHub Actions uses the `on:` key, which the default check
  flags as a boolean.
- `comments`: the repository and Prettier both use one space before an
  inline comment.

The two remaining findings are long descriptions in
`.github/ISSUE_TEMPLATE/bug-report.yml` at lines 21 and 83. They become
folded scalars (`>-`) with the same text.

YAML stays lint-only. `yamllint` has no fixer, Prettier is unavailable,
and `yamlfmt` is a separate Go binary. The file set is small, and the
linter prints the exact line and rule, so manual fixes are acceptable.

The gate lints every tracked `*.yml` and `*.yaml` file. That includes the
actionlint and zizmor configuration files, which those tools do not
validate as data.

### TOML

Tool: `taplo~=0.9.3`, the official CLI from the Taplo project.

The gate runs `taplo fmt --check --no-auto-config` over tracked
`*.toml` files. `--no-auto-config` keeps the result deterministic and
independent of configuration in a parent directory; the project does not
add a `.taplo.toml`. An explicit `TAPLO_CONFIG` environment variable
still wins, as it does for any CLI flag; CI does not set one.

`taplo` defaults are used: two-space indentation, 80 columns, key order
and comments preserved. The one-time reformat changes `pyproject.toml`
by 149 lines, mostly reindenting arrays and expanding the keywords array
because that line is 110 characters. `.lychee.toml` already passes.

`taplo lint` is not added. `taplo fmt` already parses the file, so a
syntax error fails the check; a separate lint pass adds no coverage.

`uv.lock` is excluded because `git ls-files '*.toml'` does not match it.
This is deliberate: uv owns that file.

Platform caveat: the PyPI wheels cover Linux x86_64 and i686, macOS
x86_64 and arm64, and Windows x86 and amd64. There is no Linux arm64
wheel, and the source distribution builds Rust. The `lint` extra
therefore marks taplo as installable only on macOS, Windows, and Linux
x86. `uv sync --all-extras` still succeeds on Linux arm64, but
`make docs-check` needs the pinned release binary there, like
`actionlint` and `zizmor`.

Nightly does not run `docs-check`; it keeps running the test suite on
macOS and Windows. The wheels mean a local `make docs-check` works on
those platforms once the `lint` extra is installed.

### Dead code

`WorktreeInfo.dirty_detail` is never read. It is set in
`analysis/local.py` and never used by the report or by any test. Remove
the field from `models.py` and the constructor argument from
`analysis/local.py`. Keep `worktree_status` returning `(dirty, detail)`
because the detail string is still used by the `DIRTY` finding.

No dead-code tool is added. The written decision:

> Ruff (`F401`, `F841`, `ARG`) and Pyright in strict mode cover unused
> imports, unused locals, unused arguments, and unresolved references.
> Neither sees an unused dataclass field or a module-level function that
> only tests call. Those stay review territory, and the deliberate test
> seams stay as they are.

This decision is recorded in `AGENTS.md` and `CONTRIBUTING.md`, so the
next person does not reopen vulture without new evidence.

### Docstrings

No tool. Docstring coverage and formatting are a separate change. Ruff's
`D` rules already keep the public surface documented, which is the part
that matters for this gate.

## Wiring

### Dependencies

Add the tools to the existing `lint` extra in `pyproject.toml`:

```toml
lint = [
    "mdformat~=1.0",
    "mdformat-frontmatter~=2.2",
    "mdformat-gfm~=1.0",
    "ruff~=0.17.1",
    # Taplo has no Linux arm64 wheel; its sdist builds Rust.
    "taplo~=0.9.3; sys_platform != 'linux' or platform_machine == 'x86_64' or platform_machine == 'i686'",
    "yamllint~=1.38",
]
```

The comment above the extra already says the extras are split by tool.
The `lint` job is the job that runs these checks, so the tools belong
there. `uv lock` refreshes `uv.lock` in the same commit.

### Makefile

Add `TAPLO ?= taplo` next to the other external binaries. Add these
targets:

```make
md-format: ## Format and reflow Markdown with mdformat
md-check: ## Check Markdown formatting with mdformat
yaml-lint: ## Lint YAML with yamllint
toml-format: ## Format TOML with taplo
toml-check: ## Check TOML formatting with taplo
docs-check: md-check yaml-lint toml-check ## Check Markdown, YAML, and TOML
```

Recipes enumerate files with `git ls-files`, never a directory walk:

```make
git ls-files -z -- '*.md' ':!:CHANGELOG.md' | xargs -0 $(PYTHON) -m mdformat --check
git ls-files -z -- '*.yml' '*.yaml' | xargs -0 $(PYTHON) -m yamllint -c .yamllint.yml
git ls-files -z -- '*.toml' | xargs -0 $(TAPLO) fmt --check --no-auto-config
```

Both Markdown targets first reject a nested config with
`test -z "$$(git ls-files -co --exclude-standard -- '*/.mdformat.toml')"`,
which covers tracked and untracked files and respects `.gitignore`.

`mdformat` and `yamllint` have `-m` entry points, so they run through
`$(PYTHON)` like Ruff. `taplo` ships a binary console script and has no
`-m` module, so it uses `$(TAPLO)` like `actionlint` and `zizmor`.

`format` becomes an aggregate over Ruff, `md-format`, and `toml-format`.
`format-check` stays Python-only; `docs-check` covers the other two.

Add `docs-check` to `check` and `check-full`. Both targets already run
Ruff's format check and lint, so the new checks sit beside them at the
same speed.

### CI

The `lint` job installs the `lint` extra and already runs
`make format-check lint check-spdx`. Extend that line with `docs-check`.
Because the job is already in `merge-gate.needs`, the required-job list
does not change.

A separate job would improve failure attribution but add a second setup
step for a check that takes milliseconds. Fold it into `lint`.
`nightly.yml` is unchanged.

### Hooks

`pre-commit` stays Python-only. It is the auto-formatting hook, and
rewriting prose on every commit would surprise authors. `pre-push` gains
`docs-check` beside `typecheck test`:

```bash
make typecheck test docs-check PYTHON="$python" TAPLO="$(dirname "$python")/taplo"
```

Passing `TAPLO` avoids relying on the venv being active when Git runs the
hook. The existing hooks already run under Git Bash on Windows, where the
same path resolves `taplo.exe`.

### Documentation

`AGENTS.md` and `CONTRIBUTING.md` describe:

- the three formats and their tools;
- the widths: Markdown 80, YAML 120, Python 88, TOML 80;
- the exclusions: `CHANGELOG.md`, `uv.lock`, untracked files;
- the dead-code decision.

`README.md` does not change. The commands and user-facing behavior are
the same, and the existing text already points at `make check` and
`make check-full`.

## Commit strategy

Logical commits:

1. Add the three dependencies to the `lint` extra and refresh
   `uv.lock`.
2. Add `.mdformat.toml`, the Markdown targets, and the structural pass.
3. Reflow Markdown prose to 80 columns in its own commit.
4. Add `yamllint`, its configuration, the two folded descriptions, and
   the target.
5. Add `taplo` and reformat `pyproject.toml`.
6. Add the `docs-check` aggregate and wire it into `check`,
   `check-full`, CI, and the pre-push hook.
7. Remove `WorktreeInfo.dirty_detail`.
8. Document the extended gate in `AGENTS.md` and `CONTRIBUTING.md`.

The aggregate lands after all three targets exist, so every intermediate
commit still passes the checks it has. The implementation plan may split
or merge adjacent steps as long as the reflow stays in its own commit.

## Verification

Run from the repository root:

- `uv run --no-sync make docs-check` passes.
- `uv run --no-sync make check` passes.
- `uv run --no-sync make check-full` passes, with the external tools
  needed by `check-repo` on `PATH`.
- `git status --short` shows only `docs/REVIEW.md` and
  `docs/ci-comparison.md` as untracked, both unmodified.
- The dependency commit updates `uv.lock`; `git ls-files '*.toml'` does
  not match it, so `taplo fmt` never rewrites it.
- `.mdformat.toml` is the only tracked mdformat config, and the nested
  config guard finds nothing.
- `mdformat --check` passes on
  `.github/ISSUE_TEMPLATE/enhancement.md` with the frontmatter plugin.
- `yamllint -c .yamllint.yml` reports no findings.
- `taplo fmt --check --no-auto-config` reports no findings on both TOML
  files.
- The CI `lint` job passes, and `merge-gate.needs` is unchanged.

## Risks

- The Markdown reflow is about 3,200 changed lines. Review the structural
  commit first and the width second; do not read every wrapped line.
- `mdformat` cannot reproduce Prettier exactly. The accepted differences
  are underscore thematic breaks, padded tables, and two- or three-space
  list indentation. If exact `flix-monkey` parity matters later, that
  requires Prettier and therefore Node.
- The frontmatter plugin is third-party. It is pinned, and the issue
  template is the one file that proves it works.
- An ambient `.mdformat.toml` could silently exclude files. The root
  config shadows parent configs, and the nested config guard rejects
  anything inside the tree.
- `yamllint` is lint-only. YAML contributors fix findings by hand, which
  is acceptable for 12 mostly static files.
- `taplo` has no Linux arm64 wheel. The `lint` extra skips it there so
  `uv sync` still works, and the fallback is the pinned release binary.
  Nightly does not run `docs-check`.
- Removing `dirty_detail` touches an internal dataclass. The package
  exports only `__version__`, and no test reads the field, so there is no
  external contract to break.
- The checks enumerate tracked files at run time. An untracked draft is
  not checked, which is intended.

## Left to the builder

- The exact commit split and messages.
- The exact target names if a clearer naming scheme emerges.
- The final wording of the two folded YAML descriptions.
- Whether the Makefile recipes use `xargs -0` directly or a small shell
  helper.
- How to phrase the new gate in the two contributor documents while
  keeping them under their existing length rules.
