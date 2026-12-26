PYTHON ?= .venv/bin/python
PYTEST ?= .venv/bin/pytest

.PHONY: setup lock setup-live test demo-offline serve-live up down stats inputs

setup:
	python3 -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install --require-hashes -r requirements.lock
	.venv/bin/pip install --no-deps -e .

# Refresh requirements.lock after changing dependencies in pyproject.toml (needs uv)
lock:
	uv pip compile pyproject.toml --extra dev --universal --python-version 3.11 --generate-hashes --upgrade -o requirements.lock

setup-live:
	.venv/bin/pip install -e ".[live]"

test:
	$(PYTEST) -v

demo-offline:
	$(PYTHON) -m pathway_rag demo-offline

serve-live:
	$(PYTHON) -m pathway_rag.pathway_server

up:
	mkdir -p Cache
	docker compose up -d --build

down:
	docker compose down

stats:
	$(PYTHON) -m pathway_rag stats

inputs:
	$(PYTHON) -m pathway_rag inputs
