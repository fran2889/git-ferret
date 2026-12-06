# Extended Quality Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Gate tracked Markdown, YAML, and TOML in the local and CI quality
gates, reflow Markdown prose at 80 columns, and remove the one dead dataclass
field.

**Architecture:** One tool per format, installed through the existing `lint`
extra where a wheel exists. `mdformat` formats and reflows Markdown, `yamllint`
lints YAML, and `taplo` formats TOML. The checks enumerate tracked files with
`git ls-files`; only `make format` writes. A root `.mdformat.toml` pins the
Markdown settings, and a guard rejects nested configs that could silently
exclude files. The Markdown structural pass and the prose reflow are separate
commits.

**Tech Stack:** Python 3.14, uv, GNU make, mdformat 1.0 with mdformat-gfm and
mdformat-frontmatter, yamllint 1.38, taplo 0.9.3.

**Spec:**
[`docs/superpowers/specs/2026-12-06-extended-quality-gate-design.md`](../specs/2026-12-06-extended-quality-gate-design.md)

## Global Constraints

- Work on branch `chore/extended-quality-gate`, created from `main`.
- Python stays at 88 columns. Markdown is 80, YAML is 120, TOML is taplo's
  default 80.
- `CHANGELOG.md` and `uv.lock` are generated files and must never be formatted.
- `docs/REVIEW.md` and `docs/ci-comparison.md` are untracked working files;
  leave them untouched.
- Enumerate files with `git ls-files`, never with a directory walk or `find`.
- Checks are read-only. Only `format`, `md-format`, and `toml-format` write
  files.
- There is no Node.js toolchain and no new Node dependency.
- Prose is ASCII and avoids em-dashes.
- Commits use Conventional Commits, lowercase imperative descriptions, no
  trailing period.
- Run targets through uv: `uv run --no-sync make <target>`.
- `yamllint` has no fixer; YAML findings are fixed by hand.
- Taplo is installed by the `lint` extra only on macOS, Windows, and Linux x86.

## Review Focus

1. An ambient `.mdformat.toml` in a subdirectory silently excludes or reflows
   files. Covered by the nested-config guard test in Task 4.
2. `CHANGELOG.md` or `uv.lock` is rewritten by a format pass. Covered by the
   `git diff --quiet` checks in Tasks 4 and 6.
3. YAML front matter in `.github/ISSUE_TEMPLATE/enhancement.md` is destroyed by
   mdformat. Covered by the frontmatter check in Task 4.
4. Taplo reorders `pyproject.toml` sections or keys, changing packaging
   metadata. Covered by the section-order check in Task 6.
5. Untracked review files are swept into a format pass. Covered by the
   `git status` check in Task 7.

______________________________________________________________________

### Task 1: Branch and record the design and plan

**Files:**

- Create: branch `chore/extended-quality-gate`
- Commit: `docs/superpowers/specs/2026-12-06-extended-quality-gate-design.md`
- Commit: `docs/superpowers/plans/2026-12-06-extended-quality-gate.md`

**Interfaces:**

- Consumes: the approved design.

- Produces: the branch and the two documents every later task assumes.

- [x] **Step 1: Create the branch**

```bash
git switch -c chore/extended-quality-gate
```

- [x] **Step 2: Commit the spec and plan**

```bash
git add docs/superpowers/specs/2026-12-06-extended-quality-gate-design.md \
  docs/superpowers/plans/2026-12-06-extended-quality-gate.md
git commit -m "docs: record the extended quality gate design and plan"
```

- [x] **Step 3: Verify the working tree**

Run: `git status --short` Expected: only `?? docs/REVIEW.md` and
`?? docs/ci-comparison.md`.

______________________________________________________________________

### Task 2: Add the docs and config tools

**Files:**

- Modify: `pyproject.toml` (`[project.optional-dependencies]`, the `lint` extra)
- Modify: `uv.lock`

**Interfaces:**

- Consumes: the locked uv environment from `main`.

- Produces: `mdformat`, `mdformat-gfm`, `mdformat-frontmatter`, `yamllint`, and
  `taplo` importable or executable through `uv run --no-sync`.

- [x] **Step 1: Replace the `lint` extra**

Replace the single line:

```toml
lint = ["ruff~=0.17.1"]
```

with:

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

The marker keeps `uv sync --all-extras` working on Linux arm64, where taplo
would otherwise build Rust from source.

- [x] **Step 2: Refresh the lockfile and install**

```bash
uv lock
uv sync --all-extras --locked
```

Expected: both commands exit 0 and `uv.lock` changes.

- [x] **Step 3: Verify each tool**

```bash
uv run --no-sync python -m mdformat --version
uv run --no-sync python -m yamllint --version
uv run --no-sync taplo --version
```

Expected: `mdformat 1.0.0` with `mdformat-gfm 1.0.0` and
`mdformat_frontmatter 2.2.0`, `yamllint 1.38.0`, and `taplo 0.9.3`. On Linux
arm64 the taplo command is absent; record that and continue.

- [x] **Step 4: Confirm the existing gate still passes**

Run: `uv run --no-sync make check` Expected: PASS. The new tools are installed
but not wired into anything yet.

- [x] **Step 5: Commit**

```bash
git add pyproject.toml uv.lock
git commit -m "build(deps): add the docs and config quality tools"
```

______________________________________________________________________

### Task 3: Normalize Markdown structure

**Files:**

- Create: `.mdformat.toml`
- Modify: every tracked `*.md` except `CHANGELOG.md`, as selected by
  `git ls-files`. The measured set is 12 existing files, including `AGENTS.md`,
  `CONTRIBUTING.md`, `README.md`, `docs/`, and
  `.github/ISSUE_TEMPLATE/enhancement.md`.

**Interfaces:**

- Consumes: mdformat and its plugins from Task 2.

- Produces: `.mdformat.toml` with `wrap = 80`, `number = true`, and
  `extensions = ["gfm", "frontmatter"]`; structurally normalized Markdown for
  Task 4 to reflow.

- [x] **Step 1: Create `.mdformat.toml`**

```toml
wrap = 80
number = true
extensions = ["gfm", "frontmatter"]
```

Do not add an `exclude` key. The gate selects files with `git ls-files`; a
config key that can skip files is the failure mode this file must not introduce.

- [x] **Step 2: Run the structural pass at the current wrapping**

```bash
git ls-files -z -- '*.md' ':!:CHANGELOG.md' |
  xargs -0 uv run --no-sync python -m mdformat --wrap keep
```

Expected: `git diff --stat` shows roughly 470 changed lines across about a dozen
files. The changes are blank lines around lists, table padding, three-space list
indentation, and 70-underscore thematic breaks.

- [x] **Step 3: Prove generated files were untouched**

```bash
git diff --quiet -- CHANGELOG.md && echo "CHANGELOG unchanged"
test -z "$(git diff --numstat -- CHANGELOG.md)" && echo "CHANGELOG absent from the diff"
```

Expected: both lines print, with no `FAIL`.

- [x] **Step 4: Commit the structural pass**

```bash
git add -u -- '*.md'
git add .mdformat.toml
git commit -m "style: normalize Markdown structure"
```

`git add -u` stages tracked modifications only, so the two untracked review
files stay out.

______________________________________________________________________

### Task 4: Reflow Markdown and add the Markdown check

**Files:**

- Modify: `Makefile` (add `md-format` and `md-check`)
- Modify: every tracked `*.md` except `CHANGELOG.md`

**Interfaces:**

- Consumes: `.mdformat.toml` and the structural pass from Task 3.

- Produces: `make md-format` and `make md-check`, plus a nested-config guard
  that both targets run.

- [x] **Step 1: Add the Markdown targets**

Add to the `Makefile`, after `check-spdx`:

```make
md-format: ## Format and reflow Markdown with mdformat
	@test -z "$$(git ls-files -co --exclude-standard -- '*/.mdformat.toml')" || { echo "nested .mdformat.toml is not allowed" >&2; exit 1; }
	git ls-files -z -- '*.md' ':!:CHANGELOG.md' | xargs -0 $(PYTHON) -m mdformat

md-check: ## Check Markdown formatting with mdformat
	@test -z "$$(git ls-files -co --exclude-standard -- '*/.mdformat.toml')" || { echo "nested .mdformat.toml is not allowed" >&2; exit 1; }
	git ls-files -z -- '*.md' ':!:CHANGELOG.md' | xargs -0 $(PYTHON) -m mdformat --check
```

Add `md-format md-check` to `.PHONY`.

- [x] **Step 2: Reflow the prose**

Run: `uv run --no-sync make md-format` Expected: the remaining Markdown changes
land, about 3,200 changed lines in total for the two commits.

- [x] **Step 3: Check the Markdown gate**

Run: `uv run --no-sync make md-check` Expected: exit 0.

- [x] **Step 4: Prove the generated file and the two exclusions hold**

```bash
git diff --quiet -- CHANGELOG.md && echo "CHANGELOG unchanged"
git status --short -- docs/REVIEW.md docs/ci-comparison.md
```

Expected: `CHANGELOG unchanged`, then exactly `?? docs/REVIEW.md` and
`?? docs/ci-comparison.md`.

- [x] **Step 5: Prove the front matter survives**

```bash
uv run --no-sync python -m mdformat --check .github/ISSUE_TEMPLATE/enhancement.md
head -1 .github/ISSUE_TEMPLATE/enhancement.md
```

Expected: exit 0 and `---`.

- [x] **Step 6: Prove a nested config is rejected**

```bash
printf 'wrap = 20\n' > docs/.mdformat.toml
uv run --no-sync make md-check; test $? -ne 0
rm docs/.mdformat.toml
```

Expected: the first command prints `nested .mdformat.toml is not allowed` and
fails; the `test` confirms the failure. The temporary file is removed.

- [x] **Step 7: Commit**

```bash
git add Makefile .mdformat.toml
git add -u -- '*.md'
git commit -m "docs: reflow Markdown prose at 80 columns"
```

______________________________________________________________________

### Task 5: Lint YAML

**Files:**

- Create: `.yamllint.yml`
- Modify: `.github/ISSUE_TEMPLATE/bug-report.yml` (two `description` values)
- Modify: `Makefile` (add `yaml-lint`)

**Interfaces:**

- Consumes: yamllint from Task 2.

- Produces: `make yaml-lint` and a YAML corpus with no findings.

- [x] **Step 1: Create `.yamllint.yml`**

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

- [x] **Step 2: Add the YAML target**

Add to the `Makefile`:

```make
yaml-lint: ## Lint YAML with yamllint
	git ls-files -z -- '*.yml' '*.yaml' | xargs -0 $(PYTHON) -m yamllint --strict -c .yamllint.yml
```

Add `yaml-lint` to `.PHONY`.

- [x] **Step 3: Run the linter to see the two expected findings**

Run: `uv run --no-sync make yaml-lint` Expected: exit 1 with two
`line too long (141 > 120)` and `(160 > 120)` findings at `bug-report.yml` lines
21 and 83.

- [x] **Step 4: Fold the two descriptions**

Replace line 21:

```yaml
          description: Start from a fresh shell, then list each step in order, including the layout of the directory the command ran against.
```

with:

```yaml
          description: >-
              Start from a fresh shell, then list each step in order, including
              the layout of the directory the command ran against.
```

Replace the second long description (currently near line 83) that begins
`Paste the full report`:

```yaml
          description: Paste the full report, warning, or traceback. Do not trim the header or the repository headings. If there was no report, paste the error.
```

with:

```yaml
          description: >-
              Paste the full report, warning, or traceback. Do not trim the
              header or the repository headings. If there was no report, paste
              the error.
```

- [x] **Step 5: Prove the form still parses and the gate passes**

```bash
uv run --no-sync make yaml-lint
uv run --no-sync python -c 'import yaml; data = yaml.safe_load(open(".github/ISSUE_TEMPLATE/bug-report.yml")); print([item["id"] for item in data["body"] if "id" in item])'
```

Expected: `yaml-lint` exits 0; the id list includes `steps` and `output`.

- [x] **Step 6: Commit**

```bash
git add .yamllint.yml .github/ISSUE_TEMPLATE/bug-report.yml Makefile
git commit -m "chore(quality): lint YAML with yamllint"
```

______________________________________________________________________

### Task 6: Format TOML

**Files:**

- Modify: `Makefile` (add `TAPLO` and the TOML targets)
- Modify: `pyproject.toml` (taplo's formatting pass)

**Interfaces:**

- Consumes: taplo from Task 2.

- Produces: `TAPLO ?= taplo`, `make toml-format`, and `make toml-check`.

- [x] **Step 1: Add the variable and targets**

Add next to the other external binaries:

```make
TAPLO ?= taplo
```

Add after `yaml-lint`:

```make
toml-format: ## Format TOML with taplo
	git ls-files -z -- '*.toml' | xargs -0 $(TAPLO) fmt --no-auto-config

toml-check: ## Check TOML formatting with taplo
	git ls-files -z -- '*.toml' | xargs -0 $(TAPLO) fmt --check --no-auto-config
```

Add `toml-format toml-check` to `.PHONY`.

- [x] **Step 2: Format the TOML files**

Run: `uv run --no-sync make toml-format` Expected: `pyproject.toml` is
reformatted; `.lychee.toml` and `.mdformat.toml` are unchanged.

- [x] **Step 3: Check the TOML gate**

Run: `uv run --no-sync make toml-check` Expected: exit 0.

- [x] **Step 4: Prove `uv.lock` was not selected**

```bash
git diff --quiet -- uv.lock && echo "uv.lock unchanged"
git ls-files -- '*.toml'
```

Expected: `uv.lock unchanged`; the file list is `.lychee.toml`,
`.mdformat.toml`, and `pyproject.toml`, with no `uv.lock`.

- [x] **Step 5: Prove taplo kept the section order**

```bash
diff <(git show HEAD:pyproject.toml | grep '^\[') <(grep '^\[' pyproject.toml)
```

Expected: no output. The only changes are indentation and array layout.

- [x] **Step 6: Commit**

```bash
git add Makefile pyproject.toml
git commit -m "chore(quality): format TOML with taplo"
```

______________________________________________________________________

### Task 7: Wire the aggregate into the gates

**Files:**

- Modify: `Makefile` (`docs-check`, `check`, `check-full`, `format`)
- Modify: `.github/workflows/ci.yml` (the `lint` job's make line)
- Modify: `.githooks/pre-push`

**Interfaces:**

- Consumes: `md-check`, `yaml-lint`, and `toml-check` from Tasks 4 to 6.

- Produces: `make docs-check`; `docs-check` in `check` and `check-full`;
  `format` as an aggregate; CI and pre-push wiring.

- [x] **Step 1: Add the aggregate and wire it in**

Add after `toml-check`:

```make
docs-check: md-check yaml-lint toml-check ## Check Markdown, YAML, and TOML
```

Change:

```make
check: format-check lint check-spdx typecheck test ## Run the fast local checks
check-full: format-check lint check-spdx check-repo typecheck coverage smoke audit ## Run the full local CI gate
```

to:

```make
check: format-check lint check-spdx docs-check typecheck test ## Run the fast local checks
check-full: format-check lint check-spdx docs-check check-repo typecheck coverage smoke audit ## Run the full local CI gate
```

- [x] **Step 2: Make `format` cover all three formats**

Replace the existing `format` recipe with:

```make
format: format-py md-format toml-format ## Format Python, Markdown, and TOML

format-py:
	$(PYTHON) -m ruff format $(SOURCES)
```

Add `format-py docs-check` to `.PHONY`; `format-py` has no `##` marker, so
`make help` keeps showing only `format`.

- [x] **Step 3: Extend the CI lint job**

In `.github/workflows/ci.yml`, change:

```yaml
            - run: make format-check lint check-spdx PYTHON=python
```

to:

```yaml
            - run: make format-check lint check-spdx docs-check PYTHON=python
```

`merge-gate.needs` does not change.

- [x] **Step 4: Extend the pre-push hook**

In `.githooks/pre-push`, change:

```bash
make typecheck test PYTHON="$python"
```

to:

```bash
python=$(python_bin)
venv_bin=$("$python" -c 'import pathlib, sys; print(pathlib.Path(sys.executable).parent)' | tr -d '\r')
if command -v cygpath >/dev/null 2>&1; then
    venv_bin=$(cygpath -u "$venv_bin")
fi
PATH="$venv_bin${PATH:+:$PATH}"
export PATH
make typecheck test docs-check PYTHON="$python"
```

Update the comment above it to say the hook runs the slower gates, including the
docs checks. The `tr -d '\r'` and `cygpath` steps make the venv directory usable
on Git Bash for Windows. On Linux arm64, install the pinned taplo binary on
`PATH`, or export `TAPLO` before pushing.

- [x] **Step 5: Run the aggregate and the fast gate**

```bash
uv run --no-sync make docs-check
uv run --no-sync make check
```

Expected: both exit 0.

- [x] **Step 6: Run the full gate if the external tools are present**

Run: `uv run --no-sync make check-full` Expected: exit 0 when actionlint,
zizmor, and lychee are on `PATH`; otherwise record the missing tool and continue
with `make check` as the local evidence.

- [x] **Step 7: Commit and verify the working tree**

```bash
git add Makefile .github/workflows/ci.yml .githooks/pre-push
git commit -m "chore(quality): wire the docs checks into the gate"
git status --short
```

Expected: only `?? docs/REVIEW.md` and `?? docs/ci-comparison.md`.

______________________________________________________________________

### Task 8: Remove the dead field

**Files:**

- Modify: `src/git_ferret/models.py` (`WorktreeInfo`)
- Modify: `src/git_ferret/analysis/local.py` (the `WorktreeInfo(...)` call)

**Interfaces:**

- Consumes: the existing `worktree_status(worktree: Path) -> tuple[bool, str]`,
  whose detail still feeds the `DIRTY` finding.

- Produces: `WorktreeInfo(path, branch, dirty)` with no `dirty_detail` field.

- [x] **Step 1: Remove the field**

Delete `dirty_detail: str = ""` from `WorktreeInfo` in
`src/git_ferret/models.py`.

- [x] **Step 2: Remove the constructor argument**

In `src/git_ferret/analysis/local.py`, change:

```python
WorktreeInfo(
    path=path, branch=branch_name, dirty=dirty, dirty_detail=detail
)
```

to:

```python
WorktreeInfo(path=path, branch=branch_name, dirty=dirty)
```

Keep the `detail` variable: it is still used by the `Finding` immediately below.

- [x] **Step 3: Prove the field is gone and the behavior is unchanged**

```bash
grep -rn 'dirty_detail' src || echo "field removed"
uv run --no-sync make typecheck test
```

Expected: `field removed`; type checking and the suite pass. The test named
`test_dirty_finding_counts_untracked_files` stays: it asserts the
`Finding.detail` text, not the removed field.

- [x] **Step 4: Commit**

```bash
git add src/git_ferret/models.py src/git_ferret/analysis/local.py
git commit -m "refactor(models): drop unused dirty_detail field"
```

______________________________________________________________________

### Task 9: Document the extended gate

**Files:**

- Modify: `AGENTS.md`
- Modify: `CONTRIBUTING.md`

**Interfaces:**

- Consumes: the final targets and the dead-code decision from Tasks 4 to 8.

- Produces: contributor documentation that matches the Makefile.

- [x] **Step 1: Update `AGENTS.md`**

In `## Commands`, after the workflow and link check entry, add:

```markdown
- Docs and config checks alone: `uv run --no-sync make docs-check`
```

In `### Interpreter and environment`, replace:

```markdown
The pre-push hook runs `make typecheck test`, and the pre-commit hook formats and lints
staged Python files.
```

with:

```markdown
The pre-push hook runs `make typecheck test docs-check`, and the pre-commit hook formats and lints
staged Python files.
```

In `## Conventions`, add:

```markdown
- Markdown is formatted by `mdformat` at 80 columns; YAML is linted by `yamllint` at 120 columns;
  TOML is formatted by `taplo`. `CHANGELOG.md` and `uv.lock` are generated and excluded.
- Dead code: there is no vulture pass. Ruff (`F401`, `F841`, `ARG`) and Pyright strict cover the
  mechanical cases; review covers unused dataclass fields and deliberate test seams.
```

- [x] **Step 2: Update `CONTRIBUTING.md`**

In `## Make targets`, after the paragraph that ends with the `check-full`
description, add:

```markdown
`make docs-check` runs the Markdown, YAML, and TOML checks alone. Markdown is reflowed at 80
columns, YAML is linted at 120, and TOML is formatted with taplo's defaults. `CHANGELOG.md` and
`uv.lock` are generated and excluded.
```

In `## Git hooks`, replace:

```markdown
- `pre-push` runs `make typecheck test`, so the two slower gates fail before CI sees them.
```

with:

```markdown
- `pre-push` runs `make typecheck test docs-check`, so the slower gates fail before CI sees them.
```

In `## CI`, insert this sentence before "Run the local equivalent":

```markdown
The lint job also runs the Markdown, YAML, and TOML checks.
```

- [x] **Step 3: Normalize the edited prose**

Run: `uv run --no-sync make md-format` Expected: the new prose is wrapped at 80
and any table or list spacing is normalized.

- [x] **Step 4: Run the full local gate**

```bash
uv run --no-sync make docs-check
uv run --no-sync make check
```

Expected: both exit 0. If the external tools are present, also run
`make check-full`.

- [x] **Step 5: Commit**

```bash
git add AGENTS.md CONTRIBUTING.md docs/superpowers/specs/2026-12-06-extended-quality-gate-design.md docs/superpowers/plans/2026-12-06-extended-quality-gate.md
git commit -m "docs: describe the extended quality gate"
```

Include the spec and plan only if `make md-format` rewrote them in this task;
they were already normalized in Task 4, so an empty diff is the expected case.
