#!/usr/bin/env bash
# A failed comment is a warning: the measurement result matters more than its delivery.
set -uo pipefail

args=(comment "$REPORT_DIR/report.json")
[[ -n "${INPUT_LANG:-}" ]] && args+=(--lang "$INPUT_LANG")
if ! PYTHONPATH="$GITHUB_ACTION_PATH/src" "${INPUT_PYTHON:-python3}" -P -m perfculprit "${args[@]}"; then
  echo "::warning::The pull request comment could not be written. The job summary has the report."
fi
