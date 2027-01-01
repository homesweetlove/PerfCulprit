<p align="center">
  <a href="./README.md">English</a> |
  <a href="./README.ko.md">한국어</a> |
  <a href="./README.ja.md">日本語</a> |
  <a href="./README.zh-CN.md">简体中文</a> |
  <a href="./README.es.md">Español</a> |
  <a href="./README.de.md">Deutsch</a> |
  <strong>Français</strong>
</p>

# PerfCulprit

[Configuration (coréen)](docs/configuration.md) · [Conception (coréen)](docs/design.md) · [Évaluation (coréen)](docs/evaluation.md) · [Rapport d'exemple](docs/example-report.html)

Mesure votre code avant et après un changement, trouve les régressions de performance, et **prouve quel changement les a causées en l'annulant et en mesurant à nouveau**. Un changement peut réussir tous les tests fonctionnels et rester plus lent, et plus vous modifiez le code rapidement avec l'IA, plus cela est difficile à repérer à l'œil.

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

Ceci est la sortie du dépôt de démonstration ci-dessous, raccourcie.

## Ce qu'il fait

| | |
|---|---|
| Avant/après | Mesure deux commits, une branche ou des changements non commités dans des instantanés temporaires. Votre arbre de travail n'est pas modifié. |
| Temps et mémoire | Temps par appel, allocation maximale, mémoire conservée après les appels, RSS. Fonctions Python et n'importe quelle commande. |
| Cause | Découpe le changement en fonctions, les annule une par une et mesure à nouveau. Affiche le commit et le nombre d'exécutions de chaque ligne. |
| GitHub Actions | Résumé du job, un commentaire de pull request tenu à jour, et un job en échec en cas de régression. |
| Rapports | Markdown, JSON et HTML, en coréen et en anglais |

Lorsque les chiffres ne tranchent pas, le verdict est **inconclusive**, et non une réussite.

## Installation

Nécessite Linux, Python 3.11 ou plus récent et Git. Il n'y a pas d'autres dépendances. Il n'est pas encore sur PyPI, donc installez-le depuis le dépôt.

```bash
git clone https://github.com/homesweetlove/PerfCulprit
pip install ./PerfCulprit
```

## Essayez-le

Crée un petit dépôt avec une régression plantée et le mesure. Prend environ 30 secondes.

```bash
PerfCulprit/examples/make_demo.sh demo
cd demo
perfculprit compare --lang en --html report.html
```

## Utilisez-le sur votre projet

1. Écrivez un benchmark. Chaque fonction `bench_*` dans un fichier `bench_*.py` est trouvée automatiquement. `perfculprit init` crée un exemple.

   ```python
   # benchmarks/bench_search.py
   from mypackage.search import search

   ITEMS = [f"item-{i}" for i in range(20_000)]  # as large as in production


   def bench_search():
       return search(ITEMS, "item-19999")
   ```

2. Committez-le et comparez.

   ```bash
   perfculprit compare                 # against the previous commit, or against HEAD if tracked files have changes
   perfculprit compare --base main     # everything since the branch left main
   ```

Codes de sortie : 0 pas de régression, 1 régression, 2 erreur d'utilisation, 3 échec de la mesure. Les commandes, seuils et limites de temps sont décrits dans la [référence de configuration](docs/configuration.md). Les rapports sont en coréen sauf si vous définissez `lang = "en"` dans `perfculprit.toml` ou passez `--lang en`.

## GitHub Actions

Copiez [examples/perfculprit-workflow.yml](examples/perfculprit-workflow.yml) vers `.github/workflows/performance.yml`. La partie importante :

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

Les pull requests provenant de forks n'ont pas d'accès en écriture, elles reçoivent donc le résumé du job mais aucun commentaire. **La mesure exécute le code de la pull request.** Lisez d'abord [SECURITY.md](SECURITY.md) (coréen).

## Précision

Évalué sur des cas synthétiques aux réponses connues et sur des commits sans changement de code. Voir l'[évaluation](docs/evaluation.md) pour la méthode et les données brutes.

| | Résultat |
|---|---:|
| 24 cas écrits par un agent distinct qui n'a jamais vu l'outil : régressions trouvées | 16 / 16 |
| Mêmes cas : cause principale correctement nommée | 16 / 16 |
| Mêmes cas : changements inoffensifs signalés comme régressions | 0 / 8 |
| Commits sans changement signalés comme régressions | 0 / 50 |

Les cas sont de petits dépôts, et chaque régression de temps est d'au moins 1.4x. Cela ne montre pas les mêmes résultats pour de grandes pull requests. Sur une fonction stable qui ne fait que du calcul, des ralentissements de 15, 20 et 30 % ont été trouvés dans 10 exécutions sur 10 chacun.

## Limites

- Il ne peut pas trouver de régressions dans du code qu'aucun benchmark n'exécute.
- Testé uniquement sous Linux, pas sous macOS ni Windows.
- Les runners CI partagés sont bruités. Des changements d'environ 10 % peuvent y sortir inconclusive ou incorrects ; utilisez une machine dédiée pour les décisions qui comptent.
- Seuls les changements Python sont découpés par fonction. Pour les autres langages, chaque bloc de lignes modifiées est annulé séparément.
- Un cache plus grand que le nombre d'appels observés peut ressembler à une fuite mémoire.
- Les instantanés n'incluent pas le contenu des sous-modules.
- Un commit sans outil d'IA déclaré est signalé comme non déclaré. L'outil ne devine pas.

## Développement

```bash
pip install -e '.[dev]'
pytest -m "not slow"     # seconds
pytest                   # with real measurements, about five minutes
```

Le [document de conception](docs/design.md) crédite les méthodes reprises de RamFlow, TorchClinic et Test Failure Triage Agent. Sous licence [MIT](LICENSE).
