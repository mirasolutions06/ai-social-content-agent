PYTHON ?= python3
PIP ?= $(PYTHON) -m pip

export PYTHONPATH := scripts:$(PYTHONPATH)
export AGENT_DATA_DIR ?= $(CURDIR)/.agent-data

.PHONY: install lint test check smoke db-init mcp clean

install:
	$(PIP) install -r requirements.txt

lint:
	$(PYTHON) -m ruff check scripts

test:
	$(PYTHON) -m pytest -q scripts/tests

check: lint test

smoke:
	$(PYTHON) scripts/smoke.py

db-init:
	$(PYTHON) scripts/agent_db.py init

mcp:
	$(PYTHON) scripts/agent_mcp.py

clean:
	rm -rf .pytest_cache .agent-data
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
