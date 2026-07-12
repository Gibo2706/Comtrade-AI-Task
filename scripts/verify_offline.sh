#!/usr/bin/env bash
set -euo pipefail

PYTHON_BIN="${PYTHON_BIN:-.venv/bin/python}"
export API_DATABASE_PATH="${API_DATABASE_PATH:-/tmp/comtrade-offline-verify.sqlite}"
export QUERY_EMBEDDING_CACHE_PATH="${QUERY_EMBEDDING_CACHE_PATH:-/tmp/comtrade-query-cache.jsonl}"
export PYTHONPYCACHEPREFIX="${PYTHONPYCACHEPREFIX:-/tmp/comtrade-pycache}"
export DEEPEVAL_DISABLE_DOTENV="${DEEPEVAL_DISABLE_DOTENV:-1}"
export DEEPEVAL_TELEMETRY_OPT_OUT="${DEEPEVAL_TELEMETRY_OPT_OUT:-YES}"
export CONFIDENT_TRACING_ENABLED="${CONFIDENT_TRACING_ENABLED:-NO}"
export CONFIDENT_OPEN_BROWSER="${CONFIDENT_OPEN_BROWSER:-NO}"

"$PYTHON_BIN" -m compileall -q src app tests
"$PYTHON_BIN" -m pytest -q
"$PYTHON_BIN" -m src.evaluation.run_eval \
  --mode retrieval \
  --split development \
  --retrieval-mode lexical \
  --output-base /tmp/retrieval-eval-development-lexical \
  --strict
git diff --check
