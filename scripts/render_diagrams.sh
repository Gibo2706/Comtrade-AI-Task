#!/usr/bin/env bash
set -euo pipefail

MERMAID_CLI_VERSION="${MERMAID_CLI_VERSION:-11.15.0}"
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SOURCE_DIR="$PROJECT_ROOT/docs/diagrams"
OUTPUT_DIR="$PROJECT_ROOT/docs/assets"
CONFIG_PATH="$SOURCE_DIR/mermaid-config.json"

node_major="$(node --version | sed -E 's/^v([0-9]+).*/\1/')"
if (( node_major < 18 )); then
  echo "Mermaid CLI requires Node.js 18 or newer; found $(node --version)." >&2
  echo "Select a current Node.js runtime, for example: nvm use 20" >&2
  exit 2
fi

mkdir -p "$OUTPUT_DIR"
export npm_config_cache="${npm_config_cache:-/tmp/comtrade-mermaid-npm-cache}"
export PUPPETEER_SKIP_DOWNLOAD="${PUPPETEER_SKIP_DOWNLOAD:-true}"
if [[ -z "${PUPPETEER_EXECUTABLE_PATH:-}" ]]; then
  if command -v google-chrome >/dev/null 2>&1; then
    export PUPPETEER_EXECUTABLE_PATH="$(command -v google-chrome)"
  elif command -v chromium >/dev/null 2>&1; then
    export PUPPETEER_EXECUTABLE_PATH="$(command -v chromium)"
  fi
fi
if [[ -z "${PUPPETEER_EXECUTABLE_PATH:-}" ]]; then
  echo "Set PUPPETEER_EXECUTABLE_PATH to a Chrome or Chromium executable." >&2
  exit 2
fi

rendered=0
if [[ -n "${MMDC_BIN:-}" ]]; then
  if [[ ! -x "$MMDC_BIN" ]]; then
    echo "MMDC_BIN is not executable: $MMDC_BIN" >&2
    exit 2
  fi
  mermaid_command=("$MMDC_BIN")
else
  mermaid_command=(npx --yes "@mermaid-js/mermaid-cli@$MERMAID_CLI_VERSION")
fi

while IFS= read -r -d '' source_path; do
  filename="$(basename "$source_path" .mmd)"
  output_path="$OUTPUT_DIR/$filename.svg"
  "${mermaid_command[@]}" \
    --input "$source_path" \
    --output "$output_path" \
    --configFile "$CONFIG_PATH" \
    --backgroundColor "#f8fafc" \
    --width 2200 \
    --scale 1.25 \
    --quiet
  rendered=$((rendered + 1))
  echo "Rendered ${output_path#$PROJECT_ROOT/}"
done < <(find "$SOURCE_DIR" -maxdepth 1 -type f -name '*.mmd' -print0 | sort -z)

echo "Rendered $rendered Mermaid diagrams with mermaid-cli $MERMAID_CLI_VERSION."
