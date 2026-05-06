.PHONY: test benchmark run-api state-audit clean-pycache

test:
	pytest

benchmark:
	python -m app.benchmark.runBenchmark --help

run-api:
	uvicorn app.main:app --reload

state-audit:
	./scripts/stateAudit.sh

clean-pycache:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete