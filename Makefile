.DEFAULT_GOAL := help
PYTHON ?= python3
# uv resolves a bare --python name itself and may pick its own managed Python,
# so resolve the path and keep the smoke on the build interpreter.
PYTHON_EXE = $(shell $(PYTHON) -c 'import sys; print(sys.executable)')
ACTIONLINT ?= actionlint
LYCHEE ?= lychee
ZIZMOR ?= zizmor
TAPLO ?= taplo
SOURCES := src/git_ferret tests scripts

.PHONY: help install sync hooks format format-py format-check lint lint-fix check-spdx md-format md-check yaml-lint toml-format toml-check docs-check typecheck test coverage build audit workflow-lint workflow-security doc-links check-repo smoke clean check check-full

help: ## Show this help
	@echo "Usage: make <target>"
	@echo
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-18s %s\n", $$1, $$2}'

install: sync ## Install the package and dev tools with uv (alias for sync)

sync: ## Install everything from uv.lock, failing if the lockfile is stale
	uv sync --all-extras --locked

hooks: ## Use the checked-in git hooks for this repository only
	git config --local core.hooksPath .githooks

format: format-py md-format toml-format ## Format Python, Markdown, and TOML

format-py:
	$(PYTHON) -m ruff format $(SOURCES)

format-check: ## Check formatting
	$(PYTHON) -m ruff format --check $(SOURCES)

lint: ## Lint with ruff
	$(PYTHON) -m ruff check $(SOURCES)

lint-fix: ## Lint and apply safe fixes
	$(PYTHON) -m ruff check --fix $(SOURCES)

check-spdx: ## Check that every Python source file names its licence
	$(PYTHON) scripts/check_spdx.py $(SOURCES)

md-format: ## Format and reflow Markdown with mdformat
	@test -z "$$(git ls-files -co --exclude-standard -- '*/.mdformat.toml')" || { echo "nested .mdformat.toml is not allowed" >&2; exit 1; }
	git ls-files -z -- '*.md' ':!:CHANGELOG.md' | xargs -0 $(PYTHON) -m mdformat

md-check: ## Check Markdown formatting with mdformat
	@test -z "$$(git ls-files -co --exclude-standard -- '*/.mdformat.toml')" || { echo "nested .mdformat.toml is not allowed" >&2; exit 1; }
	git ls-files -z -- '*.md' ':!:CHANGELOG.md' | xargs -0 $(PYTHON) -m mdformat --check

yaml-lint: ## Lint YAML with yamllint
	git ls-files -z -- '*.yml' '*.yaml' | xargs -0 $(PYTHON) -m yamllint --strict -c .yamllint.yml

toml-format: ## Format TOML with taplo
	git ls-files -z -- '*.toml' | xargs -0 $(TAPLO) fmt --no-auto-config

toml-check: ## Check TOML formatting with taplo
	git ls-files -z -- '*.toml' | xargs -0 $(TAPLO) fmt --check --no-auto-config

docs-check: md-check yaml-lint toml-check ## Check Markdown, YAML, and TOML

typecheck: ## Type check with pyright (strict)
	$(PYTHON) -m pyright --pythonpath "$(PYTHON_EXE)"

test: ## Run the test suite
	$(PYTHON) -m pytest

coverage: ## Run tests with a coverage report
	$(PYTHON) -m pytest --cov --cov-report=term-missing --cov-report=xml --cov-report=html

build: ## Build the sdist and wheel
	rm -rf build dist
	$(PYTHON) -m build
	$(PYTHON) -m twine check dist/*

# Two passes, because neither alone is enough. Given a project path, pip-audit
# resolves `[project.dependencies]` only, so every tool installed from the extras
# is invisible to it. `--local` audits what is actually installed, which in CI
# is this job's own `.[audit]` extra. `--strict` is on the project pass alone: a
# dependency that will not resolve there means the project metadata is broken and
# that should fail, while `--local` legitimately skips anything already installed
# from elsewhere.
audit: ## Audit dependencies for known vulnerabilities
	$(PYTHON) -m pip_audit . --skip-editable --strict --progress-spinner off
	$(PYTHON) -m pip_audit --local --skip-editable --progress-spinner off

# Install shellcheck to match CI's actionlint pass.
workflow-lint: ## Lint the workflow files with actionlint (shellcheck when installed)
	$(ACTIONLINT)

# CI always runs online; pass a token to match it.
workflow-security: ## Audit the workflows with zizmor (online when a token is set)
	$(ZIZMOR) .

doc-links: ## Check documentation links with lychee
	$(LYCHEE) --config .lychee.toml '*.md' docs .github

check-repo: workflow-lint workflow-security doc-links ## Run the workflow and link checks

# --no-project stops uv from syncing this checkout, so the smoke installs and
# runs only the built wheel and its declared dependencies.
smoke: build ## Run the built wheel's console script in a fresh environment
	uv run --no-project --python "$(PYTHON_EXE)" --with dist/*.whl git-ferret --version
	uv run --no-project --python "$(PYTHON_EXE)" --with dist/*.whl git-ferret --help

clean: ## Remove build artifacts and caches
	rm -rf build dist .pytest_cache .ruff_cache htmlcov .coverage coverage.xml

check: format-check lint check-spdx docs-check typecheck test ## Run the fast local checks

check-full: format-check lint check-spdx docs-check check-repo typecheck coverage smoke audit ## Run the full local CI gate
