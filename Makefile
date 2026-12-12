PYTHON ?= $(shell command -v python3.13 || command -v python3.12 || command -v python3.11 || command -v python3)
VENV := .venv

.PHONY: install test check demo demo-video

install:
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install -e . -r requirements-dev.txt

test:
	$(VENV)/bin/pytest -q

check:
	bash scripts/check_all.sh

demo:
	@bash scripts/demo.sh

# Demo para el video: historial sembrado y data/demo_drop/2026-11.csv listo para soltar en la bandeja.
demo-video:
	BOND_DEMO=1 $(VENV)/bin/python scripts/seed_demo.py
	BOND_DEMO=1 bash scripts/demo.sh
