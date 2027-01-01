<p align="center">
  <a href="./README.md">English</a> |
  <a href="./README.ko.md">한국어</a> |
  <a href="./README.ja.md">日本語</a> |
  <strong>简体中文</strong> |
  <a href="./README.es.md">Español</a> |
  <a href="./README.de.md">Deutsch</a> |
  <a href="./README.fr.md">Français</a>
</p>

# PerfCulprit

[配置（韩语）](docs/configuration.md) · [设计（韩语）](docs/design.md) · [评估（韩语）](docs/evaluation.md) · [示例报告](docs/example-report.html)

在变更前后测量你的代码，找出性能回归，并**通过回退该变更并再次测量，证明是哪一处变更导致了回归**。一处变更可以通过全部功能测试，却仍然变慢；用 AI 改代码越快，就越难靠肉眼发现这一点。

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

这是下方演示仓库的输出，已做缩短。

## 功能

| | |
|---|---|
| 前后对比 | 在临时快照中测量两个提交、一个分支或未提交的变更。不会改动你的工作树。 |
| 时间与内存 | 每次调用的时间、峰值分配、调用后仍保留的内存、RSS。支持 Python 函数和任意命令。 |
| 原因 | 将变更拆成函数，逐个回退并再次测量。显示提交以及每一行的执行次数。 |
| GitHub Actions | 作业摘要、一条会持续更新的拉取请求评论，以及在出现回归时让作业失败。 |
| 报告 | Markdown、JSON 和 HTML，支持韩语和英语 |

当数字无法给出明确结论时，判定为 **inconclusive**（无法判定），而不是通过。

## 安装

需要 Linux、Python 3.11 或更新版本以及 Git。没有其他依赖。尚未发布到 PyPI，因此请从本仓库安装。

```bash
git clone https://github.com/homesweetlove/PerfCulprit
pip install ./PerfCulprit
```

## 试用

创建一个植入了一处回归的小型仓库并测量它。大约需要 30 秒。

```bash
PerfCulprit/examples/make_demo.sh demo
cd demo
perfculprit compare --lang en --html report.html
```

## 在你的项目中使用

1. 编写基准测试。`bench_*.py` 文件中的每个 `bench_*` 函数都会被自动发现。`perfculprit init` 会创建一个示例。

   ```python
   # benchmarks/bench_search.py
   from mypackage.search import search

   ITEMS = [f"item-{i}" for i in range(20_000)]  # as large as in production


   def bench_search():
       return search(ITEMS, "item-19999")
   ```

2. 提交并比较。

   ```bash
   perfculprit compare                 # against the previous commit, or against HEAD if tracked files have changes
   perfculprit compare --base main     # everything since the branch left main
   ```

退出码：0 无回归，1 有回归，2 用法错误，3 测量失败。命令、阈值和时间限制见 [配置参考](docs/configuration.md)。除非你在 `perfculprit.toml` 中设置 `lang = "en"` 或传入 `--lang en`，否则报告为韩语。

## GitHub Actions

将 [examples/perfculprit-workflow.yml](examples/perfculprit-workflow.yml) 复制为 `.github/workflows/performance.yml`。关键部分：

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

来自 fork 的拉取请求没有写权限，因此只会得到作业摘要，不会有评论。**测量会运行拉取请求中的代码。** 请先阅读 [SECURITY.md](SECURITY.md)（韩语）。

## 准确度

在已知答案的合成用例以及没有代码变更的提交上进行了评估。方法和原始数据见 [评估](docs/evaluation.md)。

| | 结果 |
|---|---:|
| 由从未见过该工具的独立智能体编写的 24 个用例：发现的回归 | 16 / 16 |
| 相同用例：正确指出主要原因 | 16 / 16 |
| 相同用例：将无害变更报告为回归 | 0 / 8 |
| 将没有变更的提交报告为回归 | 0 / 50 |

这些用例是小型仓库，每一次时间回归都至少为 1.4x。这并不表明大型拉取请求也会得到相同结果。在一个稳定、仅做计算的函数上，15、20 和 30 % 的变慢各自在 10 次运行中被发现了 10 次。

## 限制

- 无法发现任何基准测试都未运行到的代码中的回归。
- 仅在 Linux 上测试过，未在 macOS 或 Windows 上测试。
- 共享 CI 运行器噪声较大。约 10 % 的变化在那里可能得出无法判定或错误的结果；重要决策请使用专用机器。
- 只有 Python 变更会按函数拆分。对于其他语言，每一块变更的行会单独回退。
- 大于已观察调用次数的缓存可能看起来像内存泄漏。
- 快照不包含子模块的内容。
- 未声明 AI 工具的提交会被报告为未声明。该工具不会猜测。

## 开发

```bash
pip install -e '.[dev]'
pytest -m "not slow"     # seconds
pytest                   # with real measurements, about five minutes
```

[设计文档](docs/design.md) 注明了取自 RamFlow、TorchClinic 和 Test Failure Triage Agent 的方法。许可证为 [MIT](LICENSE)。
