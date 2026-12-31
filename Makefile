.DEFAULT_GOAL := help
# Run every Python-backed target in the checkout's uv environment, so plain
# `make` needs no activation. A prepared environment can pass `PYTHON=python`.
UV_RUN ?= uv run --no-sync
PYTHON ?= $(UV_RUN) python
# uv resolves a bare --python name itself and may pick its own managed Python,
# so resolve the path and keep the smoke on the build interpreter.
PYTHON_EXE = $(shell $(PYTHON) -c 'import sys; print(sys.executable)')
# Run the suite with xdist by default so local and CI share scheduling, and a
# parallelism-only failure shows up before the push. Override with
# `make test PYTEST_ARGS=` for a serial run.
PYTEST_ARGS ?= -n auto
ACTIONLINT ?= actionlint
LYCHEE ?= lychee
ZIZMOR ?= zizmor
TAPLO ?= $(UV_RUN) taplo
SOURCES := src/git_ferret tests
DOCSTRING_SOURCES := src/git_ferret

.PHONY: help install hooks format format-check lint lint-fix type-check check-repo audit audit-fix clean build smoke test test-coverage check check-full format-py format-py-check format-md format-md-check format-toml format-toml-check format-json format-json-check lint-py lint-yaml docstring-check

help: ## Show this help
	@echo "Usage: make <target>"
	@echo
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-18s %s\n", $$1, $$2}'

install: ## Install the package and dev tools with uv
	uv sync --all-extras --locked

hooks: ## Install the git hooks for this repository
	$(PYTHON) -m pre_commit install

format: format-py format-md format-toml format-json ## Format Python, Markdown, TOML, and JSON

format-check: format-py-check format-md-check format-toml-check format-json-check ## Check Python, Markdown, TOML, and JSON formatting

lint: lint-py lint-yaml docstring-check ## Lint Python, YAML, and docstrings

lint-fix: ## Lint Python and apply safe fixes
	$(PYTHON) -m ruff check --fix $(SOURCES)

type-check: ## Type check with pyright (strict)
	$(PYTHON) -m pyright --pythonpath "$(PYTHON_EXE)"

# Install shellcheck to match CI's actionlint pass. CI always runs zizmor
# online; pass a token to match it.
check-repo: ## Run the workflow and link checks
	$(ACTIONLINT)
	$(ZIZMOR) .
	$(LYCHEE) --config .lychee.toml '*.md' docs .github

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

# pip-audit --fix rewrites pyproject.toml with exact pins and can discard its
# comments, so upgrade through uv, resync, and audit the environment instead.
audit-fix: ## Upgrade locked dependencies, resync, and re-audit
	uv lock --upgrade
	uv sync --all-extras --locked
	$(MAKE) audit

clean: ## Remove build artifacts and caches
	rm -rf build dist .pytest_cache .ruff_cache htmlcov .coverage .coverage.* coverage.xml src/*.egg-info
	find $(SOURCES) -name __pycache__ -type d -prune -exec rm -rf {} +

build: clean ## Build the sdist and wheel
	$(PYTHON) -m build
	$(PYTHON) -m twine check dist/*

# --no-project stops uv from syncing this checkout, so the smoke installs and
# runs only the built wheel and its declared dependencies.
smoke: build ## Run the built wheel's console script in a fresh environment
	uv run --no-project --python "$(PYTHON_EXE)" --with dist/*.whl git-ferret --version
	uv run --no-project --python "$(PYTHON_EXE)" --with dist/*.whl git-ferret --help

test: ## Run the test suite
	$(PYTHON) -m pytest $(PYTEST_ARGS)

test-coverage: ## Run tests with a coverage report
	$(PYTHON) -m pytest $(PYTEST_ARGS) --cov --cov-report=term-missing --cov-report=xml --cov-report=html

check: format-check lint type-check test ## Run the fast local checks

check-full: format-check lint type-check check-repo audit build smoke test-coverage ## Run the full local CI gate

# docformatter exits 3 after rewriting a file; 1 and 2 are real failures.
format-py: ## Format Python docstrings and code
	$(PYTHON) -m docformatter --in-place $(DOCSTRING_SOURCES) || test $$? -eq 3
	$(PYTHON) -m ruff format $(SOURCES)

format-py-check: ## Check Python docstring and code formatting
	$(PYTHON) -m docformatter --check $(DOCSTRING_SOURCES)
	$(PYTHON) -m ruff format --check $(SOURCES)

format-md: ## Format and reflow Markdown with mdformat
	@test -z "$$(git ls-files -co --exclude-standard -- '*/.mdformat.toml')" || { echo "nested .mdformat.toml is not allowed" >&2; exit 1; }
	git ls-files -z -- '*.md' ':!:CHANGELOG.md' ':!:docs/reviews/**' ':!:tests/fixtures/**' | xargs -0 $(PYTHON) -m mdformat

format-md-check: ## Check Markdown formatting with mdformat
	@test -z "$$(git ls-files -co --exclude-standard -- '*/.mdformat.toml')" || { echo "nested .mdformat.toml is not allowed" >&2; exit 1; }
	git ls-files -z -- '*.md' ':!:CHANGELOG.md' ':!:docs/reviews/**' ':!:tests/fixtures/**' | xargs -0 $(PYTHON) -m mdformat --check

format-toml: ## Format TOML with taplo
	git ls-files -z -- '*.toml' | xargs -0 $(TAPLO) fmt --no-auto-config

format-toml-check: ## Check TOML formatting with taplo
	git ls-files -z -- '*.toml' | xargs -0 $(TAPLO) fmt --check --no-auto-config

format-json: ## Format JSON with Python's json.tool
	@for file in $$(git ls-files -- '*.json'); do \
		tmp=$$(mktemp) || exit 1; \
		if $(PYTHON) -m json.tool --indent 4 --no-ensure-ascii "$$file" > "$$tmp"; then \
			cat "$$tmp" > "$$file"; \
		fi; \
		rm -f "$$tmp"; \
	done

format-json-check: ## Check JSON formatting with Python's json.tool
	@for file in $$(git ls-files -- '*.json'); do \
		tmp=$$(mktemp) || exit 1; \
		if ! $(PYTHON) -m json.tool --indent 4 --no-ensure-ascii "$$file" > "$$tmp"; then \
			rm -f "$$tmp"; \
			exit 1; \
		fi; \
		if ! cmp -s "$$tmp" "$$file"; then \
			rm -f "$$tmp"; \
			echo "$$file is not formatted; run 'make format-json'" >&2; \
			exit 1; \
		fi; \
		rm -f "$$tmp"; \
	done

lint-py: ## Lint Python with ruff
	$(PYTHON) -m ruff check $(SOURCES)

lint-yaml: ## Lint YAML with yamllint
	git ls-files -z -- '*.yml' '*.yaml' | xargs -0 $(PYTHON) -m yamllint --strict -c .yamllint.yml

# Repeat the floor so a config that is not discovered cannot fall back to
# interrogate's 80 percent default.
docstring-check: ## Check docstring coverage on the public surface
	$(PYTHON) -m interrogate --fail-under 100 $(DOCSTRING_SOURCES)
