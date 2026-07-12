#!/usr/bin/env bash
set -euo pipefail

PYTHON_BIN="${PYTHON_BIN:-.venv/bin/python}"
export API_DATABASE_PATH="${API_DATABASE_PATH:-/tmp/comtrade-offline-verify.sqlite}"
export QUERY_EMBEDDING_CACHE_PATH="${QUERY_EMBEDDING_CACHE_PATH:-/tmp/comtrade-query-cache.jsonl}"
export PYTHONPYCACHEPREFIX="${PYTHONPYCACHEPREFIX:-/tmp/comtrade-pycache}"

"$PYTHON_BIN" -m compileall -q src app tests
"$PYTHON_BIN" -m pytest -q
"$PYTHON_BIN" -m src.evaluation.run_eval \
  --mode retrieval \
  --split development \
  --retrieval-mode lexical \
  --output-base /tmp/retrieval-eval-development-lexical \
  --strict
git diff --check
