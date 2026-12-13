# Docstring Coverage and Formatting Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a 100 percent public-surface docstring coverage gate and a
`docformatter` reflow to the local and CI quality gates, without documenting
private helpers.

**Architecture:** `interrogate` measures the same public surface Ruff `D`
already requires, using flags that drop private, semiprivate, and nested
definitions. `docformatter` reflows docstrings before `ruff format` runs. The
coverage check joins `make check`, `make check-full`, the CI lint job, and the
pre-push hook; the formatter joins `make format`, `make format-check`, and the
pre-commit hook.

**Tech Stack:** Python 3.14, uv, GNU make, `docformatter` 1.7.8, `interrogate`
1.7.0, Ruff, pre-commit.

**Spec:**
[`docs/superpowers/specs/2026-12-13-docstring-gate-design.md`](../specs/2026-12-13-docstring-gate-design.md)

## Global Constraints

- Work on branch `chore/docstring-gate`, based on `origin/main`, in an isolated
  worktree.
- Python stays at 88 columns. Docstring summaries use 88, descriptions 80.
- The measured set is `src/git_ferret/`; tests, private helpers, and nested
  functions stay out.
- The docstring summary is one sentence.
- Checks are read-only. Only `make format` writes files.
- Prose is ASCII and avoids em-dashes.
- Commits use Conventional Commits, lowercase imperative descriptions, no
  trailing period.
- Run targets through uv: `uv run --no-sync make <target>`.
- Tick each step in this plan when it completes and include the updated plan in
  that task's commit. Do not batch the ticks at the end.

## Review Focus

1. A public function loses its docstring, or `# noqa: D` hides it:
   `make docstring-check` fails. Pinned by Task 4.
2. A summary gains a second sentence before a description: `docformatter`
   corrupts the body and `--check` accepts it. Task 3 keeps every summary one
   sentence and scans for the trigger.
3. An inline literal lands at the wrap edge: `docformatter` splits it. Task 3
   scans for split literals and records the limitation.
4. A prepared environment lacks the new tools: both are in the `lint` extra.
   Task 2 proves they resolve through `$(PYTHON)`.
5. `docformatter --in-place` exits 3 after fixing a file: `make format` must not
   fail. Task 3 exercises the recipe.

______________________________________________________________________

### Task 1: Isolated workspace and record the design

**Files:**

- Create: branch `chore/docstring-gate` in an isolated worktree
- Commit: `docs/superpowers/specs/2026-12-13-docstring-gate-design.md`
- Commit: `docs/superpowers/plans/2026-12-13-docstring-gate.md`

**Interfaces:**

- Consumes: the approved design.

- Produces: the branch and the two documents every later task assumes.

- [x] **Step 1: Create the worktree**

Use the native worktree tool (`worktree_create` with name `docstring-gate`). In
the returned directory, base the feature branch on the remote main:

```bash
git fetch origin
git switch -c chore/docstring-gate origin/main
```

If no native worktree tool is available, run this from the original checkout
instead:

```bash
git fetch origin
git worktree add ../git-ferret-docstring-gate -b chore/docstring-gate origin/main
```

- [x] **Step 2: Move the design and plan into the worktree**

Move the two untracked files from the original checkout. Do not copy the
untracked review files (`docs/REVIEW.md`, `docs/ci-comparison.md`).

```bash
mv /home/fran/Projects/git-ferret/docs/superpowers/specs/2026-12-13-docstring-gate-design.md \
  docs/superpowers/specs/
mv /home/fran/Projects/git-ferret/docs/superpowers/plans/2026-12-13-docstring-gate.md \
  docs/superpowers/plans/
```

Move the session to the worktree with `session_move`.

- [x] **Step 3: Install and verify the baseline**

```bash
uv sync --all-extras --locked
uv run --no-sync make check
```

Expected: the sync succeeds and `make check` passes on the unchanged tree.

- [x] **Step 4: Commit the design and plan**

Tick Task 1's steps in the plan first.

```bash
git add docs/superpowers/specs/2026-12-13-docstring-gate-design.md \
  docs/superpowers/plans/2026-12-13-docstring-gate.md
git commit -m "docs: record the docstring gate design and plan"
```

- [x] **Step 5: Verify the workspace**

Run: `git status --short && git branch --show-current`

Expected: no output from `git status --short`, and the branch name is
`chore/docstring-gate`.

______________________________________________________________________

### Task 2: Add the tools and their configuration

**Files:**

- Modify: `pyproject.toml` (`[project.optional-dependencies]`, `[tool.*]`)
- Modify: `uv.lock`

**Interfaces:**

- Consumes: the baseline from Task 1.

- Produces: `docformatter` and `interrogate` importable through `$(PYTHON)`,
  with both tool sections in `pyproject.toml`.

- [x] **Step 1: Add the lint dependencies**

In the `lint` extra, add these two lines before `mdformat~=1.0`:

```toml
  "docformatter~=1.7.8",
  "interrogate~=1.7.0",
```

- [x] **Step 2: Add the tool configuration**

Insert after `[tool.ruff.lint.per-file-ignores]` and before `[tool.pyright]`:

```toml
[tool.docformatter]
non-cap = ["git"]
recursive = true
wrap-descriptions = 80
wrap-summaries = 88

[tool.interrogate]
fail-under = 100
ignore-nested-functions = true
ignore-private = true
ignore-semiprivate = true
```

`wrap-descriptions = 80` is deliberate: 88 splits the two inline literals in the
current tree. `non-cap = ["git"]` keeps the command name lowercase.

- [x] **Step 3: Refresh the lockfile and install**

```bash
uv lock
uv sync --all-extras --locked
```

- [x] **Step 4: Verify the tools and the current measurements**

```bash
uv run --no-sync python -m docformatter --version
uv run --no-sync python -m interrogate --version
uv run --no-sync python -m interrogate src/git_ferret
uv run --no-sync python -m docformatter --check src/git_ferret
```

Expected: `docformatter 1.7.8`; `interrogate, version 1.7.0`; the coverage run
prints `PASSED (minimum: 100.0%, actual: 100.0%)`; the formatter check exits 3
and lists the files that still need reflow.

- [x] **Step 5: Commit**

Tick Task 2's steps in the plan first.

```bash
git add pyproject.toml uv.lock \
  docs/superpowers/plans/2026-12-13-docstring-gate.md
git commit -m "build(deps): add the docstring tools and config"
```

______________________________________________________________________

### Task 3: Reword the summaries and reflow the docstrings

**Files:**

- Modify: `Makefile`
- Modify: `src/git_ferret/cli.py:101`
- Modify: `src/git_ferret/analysis/remote.py:138`
- Modify: `src/git_ferret/config.py:106`
- Modify: `src/git_ferret/analysis/merged.py`
- Modify: `src/git_ferret/gitcmd.py`
- Modify: `src/git_ferret/gitops.py`
- Modify: `src/git_ferret/report.py`

**Interfaces:**

- Consumes: `docformatter` and its config from Task 2.

- Produces: `make format-py` rewrites docstrings, and `make format-py-check` is
  green on the reflowed tree. Later tasks rely on that check being part of
  `format-check`.

- [x] **Step 1: Reword the three two-sentence summaries**

Apply these exact replacements:

```text
cli.py:101
  """Audit many local git repositories at once. Reports only."""
  -> """Audit many local git repositories at once, reporting only."""

analysis/remote.py:138
  """List remote branches matching the filters. No deletion verdict here."""
  -> """List remote branches matching the filters, without a deletion verdict."""

config.py:106
  """Read the TOML config. A missing file is not an error.
  -> """Read the TOML config; a missing file is not an error.
```

The first two become one sentence instead of being expanded by the formatter.
The third stays a one-sentence summary with its existing description; that is
what avoids the `docformatter` body corruption.

- [x] **Step 2: Wire the formatter into `format-py`**

Add `DOCSTRING_SOURCES := src/git_ferret` after the `SOURCES` line. Replace the
two targets:

```make
format-py: ## Format Python docstrings and code
	$(PYTHON) -m docformatter --in-place $(DOCSTRING_SOURCES) || test $$? -eq 3
	$(PYTHON) -m ruff format $(SOURCES)

format-py-check: ## Check Python docstring and code formatting
	$(PYTHON) -m docformatter --check $(DOCSTRING_SOURCES)
	$(PYTHON) -m ruff format --check $(SOURCES)
```

The `|| test $$? -eq 3` accepts `docformatter`'s "files changed" exit code and
still fails on 1 or 2.

- [x] **Step 3: Run the formatter**

```bash
uv run --no-sync make format-py
```

Expected: `docformatter` rewrites seven files, the recipe succeeds despite exit
3, and `ruff format` leaves the result unchanged. `git diff --stat` shows the
seven source files plus the `Makefile`.

- [x] **Step 4: Verify idempotence and the two formatter limits**

```bash
git diff > /tmp/docstring-gate-before.diff
uv run --no-sync make format-py
git diff > /tmp/docstring-gate-after.diff
cmp /tmp/docstring-gate-before.diff /tmp/docstring-gate-after.diff
uv run --no-sync make format-py-check
```

Expected: `cmp` exits 0, and the check prints no findings.

Run this one-off scan. Expected: no output.

```bash
uv run --no-sync python - <<'PY'
import ast
import pathlib
import re

root = pathlib.Path("src/git_ferret")
for path in sorted(root.rglob("*.py")):
    for node in ast.walk(ast.parse(path.read_text())):
        if not isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            continue
        doc = ast.get_docstring(node, clean=False)
        if not doc:
            continue
        first = doc.strip().splitlines()[0]
        if re.search(r"[.!?]\s+\S", first):
            print(f"{path}:{getattr(node, 'lineno', 1)} two-sentence summary")
        for line_number, line in enumerate(doc.splitlines(), 1):
            if line.count("``") % 2:
                print(f"{path}:{line_number} split inline literal")
PY
```

- [x] **Step 5: Commit**

```bash
git add Makefile src/git_ferret
git add docs/superpowers/plans/2026-12-13-docstring-gate.md
git commit -m "style: reflow docstrings with docformatter"
```

Tick Task 3's steps in the plan before the commit.

______________________________________________________________________

### Task 4: Add the coverage gate and its wiring

**Files:**

- Modify: `Makefile`
- Modify: `.github/workflows/ci.yml:41`
- Modify: `.pre-commit-config.yaml`

**Interfaces:**

- Consumes: the `interrogate` config from Task 2 and the formatter target from
  Task 3.

- Produces: `make docstring-check` over `src/git_ferret/`, included in `check`,
  `check-full`, the CI lint job, and the pre-push hook. The pre-commit hook
  formats docstrings.

- [x] **Step 1: Add the Makefile target**

Add `docstring-check` to the `.PHONY` list. Add this target after `lint-yaml`:

```make
docstring-check: ## Check docstring coverage on the public surface
	$(PYTHON) -m interrogate --fail-under 100 $(DOCSTRING_SOURCES)
```

The flag pins the floor in the recipe. A config that is not discovered then
fails at 88.9 percent instead of passing at interrogate's 80 percent default.

Add `docstring-check` to both aggregate targets:

```make
check: format-check lint lint-yaml docstring-check type-check test ## Run the fast local checks

check-full: format-check lint lint-yaml docstring-check type-check check-repo audit smoke test-coverage ## Run the full local CI gate
```

- [x] **Step 2: Wire the CI lint job**

Change the lint job's run line to:

```yaml
            - run: make format-check lint check-docs docstring-check PYTHON=python TAPLO=taplo
```

- [x] **Step 3: Wire the hooks**

Add this hook to `.pre-commit-config.yaml` between `ruff-check` and
`ruff-format`:

```yaml
          - id: docformatter
            name: docformatter
            entry: uv run --no-sync python -m docformatter --in-place
            language: unsupported
            types: [python]
            files: ^src/git_ferret/
            stages: [pre-commit]
```

Add `docstring-check` to the pre-push entry:

```yaml
            entry: make type-check test check-docs docstring-check
```

Like the existing `ruff-format` hook, a first run that rewrites a file aborts
the commit. Re-stage the file and commit again.

- [x] **Step 4: Verify the gate passes and fails for the right reason**

```bash
uv run --no-sync make docstring-check
```

Expected: `PASSED (minimum: 100.0%, actual: 100.0%)`.

Run the negative case against a temporary copy. `interrogate` reads the
`pyproject.toml` beside the target, not the caller's directory, so copy it in
and run from there:

```bash
repo=$PWD
tmp=$(mktemp -d /tmp/opencode/docstring-gate.XXXXXX)
cp -r src/git_ferret "$tmp/"
cp pyproject.toml "$tmp/"
PKG="$tmp/git_ferret" "$repo/.venv/bin/python" - <<'PY'
import ast
import os
import pathlib

path = pathlib.Path(os.environ["PKG"]) / "discovery.py"
lines = path.read_text().splitlines(keepends=True)
for node in ast.parse("".join(lines)).body:
    if isinstance(node, ast.FunctionDef) and node.name == "discover_repos":
        del lines[node.body[0].lineno - 1 : node.body[0].end_lineno]
        break
path.write_text("".join(lines))
PY
(cd "$tmp" && "$repo/.venv/bin/python" -m interrogate git_ferret)
status=$?
rm -rf "$tmp"
test "$status" -eq 1
```

Expected: the run prints `FAILED` with 98.7 percent, exits 1, and the final
`test` succeeds.

- [x] **Step 5: Commit**

```bash
git add Makefile .github/workflows/ci.yml .pre-commit-config.yaml \
  docs/superpowers/plans/2026-12-13-docstring-gate.md
git commit -m "ci: gate docstring coverage"
```

Tick Task 4's steps in the plan before the commit.

______________________________________________________________________

### Task 5: Document the gate

**Files:**

- Modify: `AGENTS.md` (Engineering conventions)
- Modify: `CONTRIBUTING.md` (Code conventions)

**Interfaces:**

- Consumes: the gate and its values from Tasks 2 to 4.

- Produces: the documented contract `AGENTS.md` and `CONTRIBUTING.md` already
  point at.

- [x] **Step 1: Add the agent guidance**

Add a `### Docstrings` section after `### Code ordering` and before
`## Testing`:

```markdown
### Docstrings

- Every public module, class, function, and method has a docstring. Ruff's `D`
  rules and `make docstring-check` (interrogate at 100 percent over
  `src/git_ferret/`) enforce it. Private helpers, nested functions, and tests
  are out of scope.
- The summary is one sentence. `make format` reflows docstrings with
  docformatter: summaries at 88 columns, descriptions at 80.
- docformatter 1.7.8 can split a Sphinx inline literal or corrupt a two-sentence
  summary followed by a description, and it accepts the result. Review the diff
  and reword; do not lower the gate.
```

- [x] **Step 2: Add the contributor guidance**

Add this bullet to the "Code conventions" list in `CONTRIBUTING.md`, after the
public-API bullet:

```markdown
- Docstrings: `make docstring-check` measures coverage over the public surface
  of `src/git_ferret/` and fails below 100 percent. Private helpers, nested
  functions, and tests are out of scope. `make format` reflows docstrings with
  docformatter at 88 columns for the summary and 80 for the description. The
  summary is one sentence. docformatter 1.7.8 can split an inline literal or
  corrupt a two-sentence summary followed by a description, and it accepts the
  corrupted result; read the diff and reword rather than lowering the gate.
```

- [x] **Step 3: Format and check the docs**

```bash
uv run --no-sync python -m mdformat AGENTS.md CONTRIBUTING.md
uv run --no-sync make format-md-check
```

Expected: both commands exit 0, and only the two edited files change.

- [x] **Step 4: Commit**

```bash
git add AGENTS.md CONTRIBUTING.md \
  docs/superpowers/plans/2026-12-13-docstring-gate.md
git commit -m "docs: document the docstring gate"
```

Tick Task 5's steps in the plan before the commit.

______________________________________________________________________

### Task 6: Run the completion gate

**Files:**

- No source changes expected.

**Interfaces:**

- Consumes: every task above.

- Produces: evidence that the branch is ready.

- [x] **Step 1: Run the fast gate**

```bash
uv run --no-sync make check
```

Expected: PASS, including `docstring-check`.

- [x] **Step 2: Run the full gate**

```bash
uv run --no-sync make check-full
```

Expected: PASS. If `check-repo`, `audit`, or `smoke` cannot run because tooling
or network is unavailable, record the exact target and failure; do not claim the
full gate passed.

- [x] **Step 3: Verify the final tree**

```bash
git status --short
git log --oneline origin/main..HEAD
```

Expected: no output from `git status --short`, and only the five planned commits
(design and plan, dependencies, reflow, gate, docs).

- [x] **Step 4: Tick the remaining plan boxes**

Tick Task 6's steps and commit the plan if it is not already clean:

```bash
git add docs/superpowers/plans/2026-12-13-docstring-gate.md
git commit -m "docs: mark the docstring gate plan complete"
```

Only create this commit if the plan file still has unchecked steps; otherwise
leave the tree clean.
