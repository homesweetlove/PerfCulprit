#!/usr/bin/env bash
# Measures and writes reports. Never fails the step: the comment has to be posted first, and
# action_finish.sh turns the recorded exit code into the job result.
set -uo pipefail

report_dir="$(mktemp -d "${RUNNER_TEMP:-/tmp}/perfculprit-report-XXXXXX")"
python="${INPUT_PYTHON:-python3}"

finish() { # exit code, verdict, has-report
  {
    echo "exit-code=$1"
    echo "verdict=$2"
    echo "has-report=$3"
    echo "report-dir=$report_dir"
  } >>"$GITHUB_OUTPUT"
  exit 0
}

if ! "$python" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
  echo "::error::'$python' is missing or older than Python 3.11. Set the 'python' input."
  finish 2 error false
fi

args=(compare --head HEAD
  --json "$report_dir/report.json" --markdown "$report_dir/report.md" --html "$report_dir/report.html")
if [[ -n "${INPUT_BASE:-}" ]]; then
  args+=(--base "$INPUT_BASE")
elif [[ -n "${PR_BASE_SHA:-}" ]] &&
  { [[ "$(git rev-parse HEAD)" == "${PR_HEAD_SHA:-}" ]] || ! git rev-parse --quiet --verify 'HEAD^2' >/dev/null; }; then
  # The workflow checked out the PR branch itself instead of GitHub's merge commit. The branch may
  # end in a merge of its own, so two parents alone prove nothing.
  args+=(--base "$PR_BASE_SHA")
fi
# Otherwise the default applies: the first parent. For GitHub's merge commit that is the tip of the
# base branch, so the comparison contains exactly what the pull request changes.
[[ -n "${INPUT_CONFIG:-}" ]] && args+=(--config "$INPUT_CONFIG")
[[ -n "${INPUT_LANG:-}" ]] && args+=(--lang "$INPUT_LANG")
[[ -n "${INPUT_FAIL_ON:-}" ]] && args+=(--fail-on "$INPUT_FAIL_ON")

# -P keeps the checked-out repository off the tool's own import path.
PYTHONPATH="$GITHUB_ACTION_PATH/src" "$python" -P -m perfculprit "${args[@]}" >/dev/null
code=$?
if [[ -s "$report_dir/report.json" ]]; then
  # GitHub drops a job summary above 1 MiB
  head -c 1000000 "$report_dir/report.md" >>"$GITHUB_STEP_SUMMARY"
  verdict="$("$python" -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["verdict"])' "$report_dir/report.json")"
  finish "$code" "$verdict" true
fi
echo "::error::No report was produced. If a revision is unknown, check out with 'fetch-depth: 0'."
finish "$code" error false
