#!/usr/bin/env bash
# Turns the recorded result into the job result. Anything but a complete report fails the job,
# whatever fail-on says: a broken measurement must not look like a pass.
set -euo pipefail

if [[ "$HAS_REPORT" == true && "$EXIT_CODE" == 0 ]]; then
  if [[ "$VERDICT" == regression ]]; then
    echo "::warning::Performance regression found. See the job summary."
  fi
elif [[ "$HAS_REPORT" == true && "$EXIT_CODE" == 1 ]]; then
  echo "::error::Performance regression found. See the job summary."
  exit 1
else
  echo "::error::Performance could not be measured (exit code $EXIT_CODE)."
  exit 1
fi
