#!/bin/bash

# Diagnostic script to audit project state
# Saves output to artifacts/stateAudit.txt

mkdir -p artifacts
exec > artifacts/stateAudit.txt 2>&1

echo "=== pwd and date ==="
pwd
date

echo "=== git status --short ==="
git status --short

echo "=== git branch ==="
git branch

echo "=== git log --oneline --decorate -n 20 ==="
git log --oneline --decorate -n 20

echo "=== git diff --stat ==="
git diff --stat

echo "=== git ls-files --others --exclude-standard ==="
git ls-files --others --exclude-standard

echo "=== full project file tree for app/, tests/, scripts/ excluding .git, .venv, __pycache__, artifacts, benchmarkResults, tmp, uploads ==="
find app/ tests/ scripts/ -type d \( -name .git -o -name .venv -o -name __pycache__ -o -name artifacts -o -name benchmarkResults -o -name tmp -o -name uploads \) -prune -o -print | sort

echo "=== all files under app/, tests/, scripts/ ==="
find app/ tests/ scripts/ -type f | sort

echo "=== grep search across app/tests/scripts for specific terms ==="
grep -r "FastAPI\|benchmark\|gemini\|ollama\|llm\|export\|workbook\|xlsx\|numbers\|invoice\|receipt\|candidateItems\|image-only\|text-only\|image+text\|usageMetadata\|openpyxl\|audit\|diff" app/ tests/ scripts/

echo "=== contents of pyproject.toml ==="
cat pyproject.toml

echo "=== contents of README.md ==="
cat README.md

echo "=== contents of app/main.py ==="
cat app/main.py

echo "=== contents of app/core/config.py ==="
cat app/core/config.py

echo "=== contents of app/api/routes/parseDocument.py ==="
cat app/api/routes/parseDocument.py

echo "=== contents of app/core/pipeline/documentPipeline.py ==="
cat app/core/pipeline/documentPipeline.py

echo "=== contents of app/benchmark/runBenchmark.py ==="
cat app/benchmark/runBenchmark.py

echo "=== contents of files matching *gemini*.py ==="
find . -name "*gemini*.py" -exec cat {} \;

echo "=== contents of files matching *export*.py ==="
find . -name "*export*.py" -exec cat {} \;

echo "=== contents of files matching *workbook*.py ==="
find . -name "*workbook*.py" -exec cat {} \;

echo "=== contents of files matching *audit*.py ==="
find . -name "*audit*.py" -exec cat {} \;

echo "=== pytest -q ==="
pytest -q

echo "=== python -m app.benchmark.runBenchmark --help ==="
python -m app.benchmark.runBenchmark --help

echo "=== list all benchmark JSON files sorted by time ==="
ls -lt benchmarkResults/*.json
