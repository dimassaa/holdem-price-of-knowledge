.PHONY: setup test smoke full verify report clean

PY := .venv/bin/python
export MPLBACKEND := Agg
# The campaign is CPU-bound and block-independent; the driver's default is one
# worker for reproducibility of ad-hoc runs, so the full target must opt in to
# every core. This single flag was the cause of the aborted 2,700-block run.
FULL_WORKERS ?= $(shell nproc)

setup:
	uv venv --python 3.12 --clear .venv
	uv pip install --python $(PY) -e ".[dev]"

test:
	$(PY) -m pytest -q -m "not slow"

smoke:
	$(PY) scripts/run_campaign.py --smoke --workers 1 --out artifacts/smoke

full:
	$(PY) scripts/run_campaign.py --full --workers $(FULL_WORKERS) --out artifacts

verify:
	$(PY) -m pokervoi.verify --auto

report:
	$(PY) -m pokervoi.report --auto

clean:
	rm -rf artifacts/smoke artifacts/ci
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
	rm -rf .pytest_cache
