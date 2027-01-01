<p align="center">
  <a href="./README.md">English</a> |
  <a href="./README.ko.md">한국어</a> |
  <a href="./README.ja.md">日本語</a> |
  <a href="./README.zh-CN.md">简体中文</a> |
  <a href="./README.es.md">Español</a> |
  <strong>Deutsch</strong> |
  <a href="./README.fr.md">Français</a>
</p>

# PerfCulprit

[Konfiguration (Koreanisch)](docs/configuration.md) · [Design (Koreanisch)](docs/design.md) · [Evaluation (Koreanisch)](docs/evaluation.md) · [Beispielbericht](docs/example-report.html)

Misst deinen Code vor und nach einer Änderung, findet Leistungsregressionen und **weist nach, welche Änderung sie verursacht hat, indem sie zurückgenommen und erneut gemessen wird**. Eine Änderung kann jeden funktionalen Test bestehen und trotzdem langsamer sein, und je schneller du Code mit KI änderst, desto schwerer ist das mit bloßem Auge zu erkennen.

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

Das ist die Ausgabe für das Demo-Repository unten, gekürzt.

## Was es tut

| | |
|---|---|
| Vorher/nachher | Misst zwei Commits, einen Branch oder nicht committete Änderungen in temporären Snapshots. Dein Arbeitsbaum wird nicht angefasst. |
| Zeit und Speicher | Zeit pro Aufruf, Spitzenallokation, nach Aufrufen behaltener Speicher, RSS. Python-Funktionen und beliebige Befehle. |
| Ursache | Teilt die Änderung in Funktionen auf, nimmt sie einzeln zurück und misst erneut. Zeigt den Commit und wie oft jede Zeile lief. |
| GitHub Actions | Job-Zusammenfassung, ein Pull-Request-Kommentar, der aktuell gehalten wird, und ein fehlgeschlagener Job bei einer Regression. |
| Berichte | Markdown, JSON und HTML, auf Koreanisch und Englisch |

Wenn die Zahlen es nicht klären, lautet das Urteil **inconclusive**, nicht ein Bestehen.

## Installation

Benötigt Linux, Python 3.11 oder neuer und Git. Es gibt keine weiteren Abhängigkeiten. Es ist noch nicht auf PyPI, daher installierst du es aus dem Repository.

```bash
git clone https://github.com/homesweetlove/PerfCulprit
pip install ./PerfCulprit
```

## Ausprobieren

Erstellt ein kleines Repository mit einer eingepflanzten Regression und misst es. Dauert etwa 30 Sekunden.

```bash
PerfCulprit/examples/make_demo.sh demo
cd demo
perfculprit compare --lang en --html report.html
```

## In deinem Projekt verwenden

1. Schreibe einen Benchmark. Jede `bench_*`-Funktion in einer `bench_*.py`-Datei wird automatisch gefunden. `perfculprit init` erstellt ein Beispiel.

   ```python
   # benchmarks/bench_search.py
   from mypackage.search import search

   ITEMS = [f"item-{i}" for i in range(20_000)]  # as large as in production


   def bench_search():
       return search(ITEMS, "item-19999")
   ```

2. Committe ihn und vergleiche.

   ```bash
   perfculprit compare                 # against the previous commit, or against HEAD if tracked files have changes
   perfculprit compare --base main     # everything since the branch left main
   ```

Exit-Codes: 0 keine Regression, 1 Regression, 2 Bedienfehler, 3 Messung fehlgeschlagen. Befehle, Schwellenwerte und Zeitlimits sind in der [Konfigurationsreferenz](docs/configuration.md) beschrieben. Berichte sind auf Koreanisch, außer du setzt `lang = "en"` in `perfculprit.toml` oder übergibst `--lang en`.

## GitHub Actions

Kopiere [examples/perfculprit-workflow.yml](examples/perfculprit-workflow.yml) nach `.github/workflows/performance.yml`. Der wichtige Teil:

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

Pull Requests aus Forks haben keinen Schreibzugriff, daher erhalten sie die Job-Zusammenfassung, aber keinen Kommentar. **Die Messung führt den Code des Pull Requests aus.** Lies zuerst [SECURITY.md](SECURITY.md) (Koreanisch).

## Genauigkeit

Bewertet an synthetischen Fällen mit bekannten Antworten und an Commits ohne Codeänderung. Methode und Rohdaten stehen in der [Evaluation](docs/evaluation.md).

| | Ergebnis |
|---|---:|
| 24 Fälle, geschrieben von einem separaten Agenten, der das Werkzeug nie gesehen hat: gefundene Regressionen | 16 / 16 |
| Dieselben Fälle: Hauptursache korrekt benannt | 16 / 16 |
| Dieselben Fälle: harmlose Änderungen als Regressionen gemeldet | 0 / 8 |
| Commits ohne Änderung als Regressionen gemeldet | 0 / 50 |

Die Fälle sind kleine Repositories, und jede Zeitregression beträgt mindestens 1.4x. Das zeigt nicht dieselben Ergebnisse für große Pull Requests. Bei einer stabilen, reinen Rechenfunktion wurden Verlangsamungen von 15, 20 und 30 % jeweils in 10 von 10 Läufen gefunden.

## Grenzen

- Es kann keine Regressionen in Code finden, den kein Benchmark ausführt.
- Nur unter Linux getestet, nicht unter macOS oder Windows.
- Gemeinsam genutzte CI-Runner sind verrauscht. Änderungen um etwa 10 % können dort inconclusive oder falsch ausfallen; nutze für wichtige Entscheidungen eine dedizierte Maschine.
- Nur Python-Änderungen werden nach Funktion aufgeteilt. Bei anderen Sprachen wird jeder Block geänderter Zeilen einzeln zurückgenommen.
- Ein Cache, der größer ist als die Zahl der beobachteten Aufrufe, kann wie ein Speicherleck aussehen.
- Snapshots enthalten nicht den Inhalt von Submodulen.
- Ein Commit ohne deklariertes KI-Werkzeug wird als nicht deklariert gemeldet. Das Werkzeug rät nicht.

## Entwicklung

```bash
pip install -e '.[dev]'
pytest -m "not slow"     # seconds
pytest                   # with real measurements, about five minutes
```

Das [Designdokument](docs/design.md) nennt die Methoden, die von RamFlow, TorchClinic und Test Failure Triage Agent übernommen wurden. Lizenziert unter [MIT](LICENSE).
