PYTHON ?= $(shell command -v python3.13 || command -v python3.12 || command -v python3.11 || command -v python3)
VENV := .venv

.PHONY: install test check demo

install:
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install -e . -r requirements-dev.txt

test:
	$(VENV)/bin/pytest -q

check:
	bash scripts/check_all.sh

demo:
	@bash scripts/demo.sh
