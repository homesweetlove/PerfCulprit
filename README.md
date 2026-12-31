<p align="center">
  <strong>English</strong> |
  <a href="./README.ko.md">한국어</a> |
  <a href="./README.ja.md">日本語</a> |
  <a href="./README.zh-CN.md">简体中文</a> |
  <a href="./README.es.md">Español</a> |
  <a href="./README.de.md">Deutsch</a> |
  <a href="./README.fr.md">Français</a>
</p>

# PerfCulprit

[Configuration (Korean)](docs/configuration.md) · [Design (Korean)](docs/design.md) · [Evaluation (Korean)](docs/evaluation.md) · [Example report](docs/example-report.html)

Measures your code before and after a change, finds performance regressions, and **proves which change caused them by reverting it and measuring again**. A change can pass every functional test and still be slower, and the faster you change code with AI, the harder that is to spot by eye.

```text
$ perfculprit compare --lang en

## 1 performance regression(s)

| Workload | Verdict | Time | Peak memory | Kept per call |
|---|---|---:|---:|---:|
| benchmarks/bench_orders.py::bench_unique | regression | 159 µs → 11.8 ms (74x) | 170 KiB → 12.5 KiB (93% less) | – |
| benchmarks/bench_orders.py::bench_total | no regression | 62.5 µs → 62.5 µs (same) | 464 B → 464 B (same) | – |

Cause: shop/orders.py::unique_customers. Reverting only this change and measuring again removed 100% of the added cost.

- Written in: 3a1a6026ee Simplify order helpers (declares AI use: Claude)
- line 8: Scans a list inside a loop. (…)

-        if order["customer"] not in seen:        # ran 3,000x
+        if order["customer"] not in result:      # ran 3,000x
```

This is the output for the demo repository below, shortened.

## What it does

| | |
|---|---|
| Before/after | Measures two commits, a branch or uncommitted changes in temporary snapshots. Your working tree is not touched. |
| Time and memory | Time per call, peak allocation, memory kept after calls, RSS. Python functions and any command. |
| Cause | Splits the change into functions, reverts them one at a time and measures again. Shows the commit and how often each line ran. |
| GitHub Actions | Job summary, one pull request comment that is kept up to date, and a failed job on a regression. |
| Reports | Markdown, JSON and HTML, in Korean and English |

When the numbers do not settle it, the verdict is **inconclusive**, not a pass.

## Install

Needs Linux, Python 3.11 or newer and Git. There are no other dependencies. It is not on PyPI yet, so install it from the repository.

```bash
git clone https://github.com/homesweetlove/PerfCulprit
pip install ./PerfCulprit
```

## Try it

Creates a small repository with one planted regression and measures it. Takes about 30 seconds.

```bash
PerfCulprit/examples/make_demo.sh demo
cd demo
perfculprit compare --lang en --html report.html
```

## Use it on your project

1. Write a benchmark. Every `bench_*` function in a `bench_*.py` file is found automatically. `perfculprit init` creates an example.

   ```python
   # benchmarks/bench_search.py
   from mypackage.search import search

   ITEMS = [f"item-{i}" for i in range(20_000)]  # as large as in production


   def bench_search():
       return search(ITEMS, "item-19999")
   ```

2. Commit it and compare.

   ```bash
   perfculprit compare                 # against the previous commit, or against HEAD if tracked files have changes
   perfculprit compare --base main     # everything since the branch left main
   ```

Exit codes: 0 no regression, 1 regression, 2 usage error, 3 measurement failed. Commands, thresholds and time limits are described in the [configuration reference](docs/configuration.md). Reports are in Korean unless you set `lang = "en"` in `perfculprit.toml` or pass `--lang en`.

## GitHub Actions

Copy [examples/perfculprit-workflow.yml](examples/perfculprit-workflow.yml) to `.github/workflows/performance.yml`. The important part:

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1
  with:
    fetch-depth: 0              # the earlier commit is needed
    persist-credentials: false
- uses: homesweetlove/PerfCulprit@main  # pin a commit hash in real use
  with:
    pr-comment: "true"
    lang: en
```

Pull requests from forks have no write access, so they get the job summary but no comment. **Measuring runs the code of the pull request.** Read [SECURITY.md](SECURITY.md) (Korean) first.

## Accuracy

Evaluated on synthetic cases with known answers and on commits without a code change. See the [evaluation](docs/evaluation.md) for the method and raw data.

| | Result |
|---|---:|
| 24 cases written by a separate agent that never saw the tool: regressions found | 16 / 16 |
| Same cases: main cause named correctly | 16 / 16 |
| Same cases: harmless changes reported as regressions | 0 / 8 |
| Commits without a change reported as regressions | 0 / 50 |

The cases are small repositories, and every time regression is at least 1.4x. This does not show the same results for large pull requests. On a stable, compute-only function, slowdowns of 15, 20 and 30 % were found in 10 of 10 runs each.

## Limits

- It cannot find regressions in code that no benchmark runs.
- Tested on Linux only, not on macOS or Windows.
- Shared CI runners are noisy. Changes of around 10 % can come out inconclusive or wrong there; use a dedicated machine for decisions that matter.
- Only Python changes are split by function. For other languages, each block of changed lines is reverted on its own.
- A cache larger than the number of observed calls can look like a memory leak.
- Snapshots do not include the contents of submodules.
- A commit without a declared AI tool is reported as undeclared. The tool does not guess.

## Development

```bash
pip install -e '.[dev]'
pytest -m "not slow"     # seconds
pytest                   # with real measurements, about five minutes
```

The [design document](docs/design.md) credits the methods taken from RamFlow, TorchClinic and Test Failure Triage Agent. Licensed under [MIT](LICENSE).
