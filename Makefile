.PHONY: setup test smoke full verify report clean

PY := .venv/bin/python
export MPLBACKEND := Agg

setup:
	uv venv --python 3.12 --clear .venv
	uv pip install --python $(PY) -e ".[dev]"

test:
	$(PY) -m pytest -q -m "not slow"

smoke:
	$(PY) scripts/run_campaign.py --smoke --workers 1 --out artifacts/smoke

full:
	$(PY) scripts/run_campaign.py --full --out artifacts

verify:
	$(PY) -m pokervoi.verify --auto

report:
	$(PY) -m pokervoi.report --auto

clean:
	rm -rf artifacts/smoke artifacts/ci
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
	rm -rf .pytest_cache
