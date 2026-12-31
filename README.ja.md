<p align="center">
  <a href="./README.md">English</a> |
  <a href="./README.ko.md">한국어</a> |
  <strong>日本語</strong> |
  <a href="./README.zh-CN.md">简体中文</a> |
  <a href="./README.es.md">Español</a> |
  <a href="./README.de.md">Deutsch</a> |
  <a href="./README.fr.md">Français</a>
</p>

# PerfCulprit

[設定（韓国語）](docs/configuration.md) · [設計（韓国語）](docs/design.md) · [評価（韓国語）](docs/evaluation.md) · [レポート例](docs/example-report.html)

変更の前後でコードを測定し、性能回帰を見つけ、**その変更を戻して再度測定することで、どの変更が原因かを証明します**。機能テストをすべて通過した変更でも遅くなることがあり、AI でコードを速く変えるほど、それを目で見つけるのは難しくなります。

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

これは下のデモ用リポジトリの出力を短縮したものです。

## できること

| | |
|---|---|
| 前後比較 | 2 つのコミット、ブランチ、または未コミットの変更を一時スナップショットで測定します。作業ツリーには触れません。 |
| 時間とメモリ | 呼び出しあたりの時間、ピーク割り当て、呼び出し後に残るメモリ、RSS。Python 関数と任意のコマンド。 |
| 原因 | 変更を関数単位に分け、1 つずつ戻して再度測定します。コミットと各行の実行回数を示します。 |
| GitHub Actions | ジョブ要約、更新され続けるプルリクエストコメント 1 件、回帰時のジョブ失敗。 |
| レポート | Markdown、JSON、HTML。韓国語と英語 |

数値がはっきりしないときは、合格ではなく **inconclusive**（判定保留）とします。

## インストール

Linux、Python 3.11 以降、Git が必要です。ほかの依存関係はありません。まだ PyPI にはないので、リポジトリからインストールします。

```bash
git clone https://github.com/homesweetlove/PerfCulprit
pip install ./PerfCulprit
```

## 試す

回帰を 1 つ仕込んだ小さなリポジトリを作り、測定します。約 30 秒かかります。

```bash
PerfCulprit/examples/make_demo.sh demo
cd demo
perfculprit compare --lang en --html report.html
```

## 自分のプロジェクトで使う

1. ベンチマークを書きます。`bench_*.py` ファイル内のすべての `bench_*` 関数が自動で見つかります。`perfculprit init` が例を作成します。

   ```python
   # benchmarks/bench_search.py
   from mypackage.search import search

   ITEMS = [f"item-{i}" for i in range(20_000)]  # as large as in production


   def bench_search():
       return search(ITEMS, "item-19999")
   ```

2. コミットして比較します。

   ```bash
   perfculprit compare                 # against the previous commit, or against HEAD if tracked files have changes
   perfculprit compare --base main     # everything since the branch left main
   ```

終了コード: 0 回帰なし、1 回帰、2 使い方の誤り、3 測定失敗。コマンド、しきい値、制限時間は [設定リファレンス](docs/configuration.md) にあります。`perfculprit.toml` で `lang = "en"` を設定するか `--lang en` を渡さない限り、レポートは韓国語です。

## GitHub Actions

[examples/perfculprit-workflow.yml](examples/perfculprit-workflow.yml) を `.github/workflows/performance.yml` にコピーします。重要な部分:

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

フォークからのプルリクエストには書き込み権限がないため、ジョブ要約は出ますがコメントは付きません。**測定はプルリクエストのコードを実行します。** 先に [SECURITY.md](SECURITY.md)（韓国語）を読んでください。

## 精度

答えが分かっている合成ケースと、コード変更のないコミットで評価しました。方法と生データは [評価](docs/evaluation.md) を参照してください。

| | 結果 |
|---|---:|
| ツールを一度も見ていない別エージェントが書いた 24 ケース: 回帰を検出 | 16 / 16 |
| 同じケース: 主な原因を正しく特定 | 16 / 16 |
| 同じケース: 無害な変更を回帰として報告 | 0 / 8 |
| 変更のないコミットを回帰として報告 | 0 / 50 |

ケースは小さなリポジトリで、時間の回帰はすべて少なくとも 1.4x です。大きなプルリクエストでも同じ結果になることは示していません。安定した計算のみの関数では、15、20、30 % の遅延をそれぞれ 10 回中 10 回検出しました。

## 制限

- どのベンチマークも実行しないコードの回帰は見つけられません。
- Linux でのみ試験しており、macOS や Windows では試験していません。
- 共有 CI ランナーはノイズが大きいです。約 10 % の変化は判定保留や誤判定になることがあるので、重要な判断には専用マシンを使ってください。
- 関数単位で分割するのは Python の変更だけです。ほかの言語では、変更された行の各ブロックを個別に戻します。
- 観測した呼び出し回数より大きいキャッシュは、メモリリークのように見えることがあります。
- スナップショットにはサブモジュールの内容は含まれません。
- AI ツールの申告がないコミットは未申告として報告します。ツールは推測しません。

## 開発

```bash
pip install -e '.[dev]'
pytest -m "not slow"     # seconds
pytest                   # with real measurements, about five minutes
```

[設計文書](docs/design.md) は、RamFlow、TorchClinic、Test Failure Triage Agent から取り入れた手法を記載しています。ライセンスは [MIT](LICENSE) です。
