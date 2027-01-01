<p align="center">
  <a href="./README.md">English</a> |
  <a href="./README.ko.md">한국어</a> |
  <a href="./README.ja.md">日本語</a> |
  <a href="./README.zh-CN.md">简体中文</a> |
  <strong>Español</strong> |
  <a href="./README.de.md">Deutsch</a> |
  <a href="./README.fr.md">Français</a>
</p>

# PerfCulprit

[Configuración (coreano)](docs/configuration.md) · [Diseño (coreano)](docs/design.md) · [Evaluación (coreano)](docs/evaluation.md) · [Informe de ejemplo](docs/example-report.html)

Mide tu código antes y después de un cambio, encuentra regresiones de rendimiento y **demuestra qué cambio las causó revirtiéndolo y midiendo de nuevo**. Un cambio puede pasar todas las pruebas funcionales y aun así ser más lento, y cuanto más rápido cambias el código con IA, más difícil es detectarlo a simple vista.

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

Esta es la salida del repositorio de demostración de más abajo, acortada.

## Qué hace

| | |
|---|---|
| Antes/después | Mide dos commits, una rama o cambios sin confirmar en instantáneas temporales. No toca tu árbol de trabajo. |
| Tiempo y memoria | Tiempo por llamada, asignación máxima, memoria retenida después de las llamadas, RSS. Funciones de Python y cualquier comando. |
| Causa | Divide el cambio en funciones, las revierte una a una y mide de nuevo. Muestra el commit y cuántas veces se ejecutó cada línea. |
| GitHub Actions | Resumen del trabajo, un comentario de pull request que se mantiene actualizado y un trabajo fallido si hay una regresión. |
| Informes | Markdown, JSON y HTML, en coreano e inglés |

Cuando los números no lo resuelven, el veredicto es **inconclusive**, no un aprobado.

## Instalación

Necesita Linux, Python 3.11 o posterior y Git. No hay otras dependencias. Aún no está en PyPI, así que instálalo desde el repositorio.

```bash
git clone https://github.com/homesweetlove/PerfCulprit
pip install ./PerfCulprit
```

## Pruébalo

Crea un repositorio pequeño con una regresión plantada y lo mide. Tarda unos 30 segundos.

```bash
PerfCulprit/examples/make_demo.sh demo
cd demo
perfculprit compare --lang en --html report.html
```

## Úsalo en tu proyecto

1. Escribe un benchmark. Cada función `bench_*` en un archivo `bench_*.py` se encuentra automáticamente. `perfculprit init` crea un ejemplo.

   ```python
   # benchmarks/bench_search.py
   from mypackage.search import search

   ITEMS = [f"item-{i}" for i in range(20_000)]  # as large as in production


   def bench_search():
       return search(ITEMS, "item-19999")
   ```

2. Haz commit y compara.

   ```bash
   perfculprit compare                 # against the previous commit, or against HEAD if tracked files have changes
   perfculprit compare --base main     # everything since the branch left main
   ```

Códigos de salida: 0 sin regresión, 1 regresión, 2 error de uso, 3 la medición falló. Los comandos, umbrales y límites de tiempo se describen en la [referencia de configuración](docs/configuration.md). Los informes están en coreano a menos que configures `lang = "en"` en `perfculprit.toml` o pases `--lang en`.

## GitHub Actions

Copia [examples/perfculprit-workflow.yml](examples/perfculprit-workflow.yml) a `.github/workflows/performance.yml`. La parte importante:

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

Los pull requests desde forks no tienen acceso de escritura, así que reciben el resumen del trabajo pero ningún comentario. **La medición ejecuta el código del pull request.** Lee primero [SECURITY.md](SECURITY.md) (coreano).

## Precisión

Evaluado en casos sintéticos con respuestas conocidas y en commits sin un cambio de código. Consulta la [evaluación](docs/evaluation.md) para el método y los datos en bruto.

| | Resultado |
|---|---:|
| 24 casos escritos por un agente independiente que nunca vio la herramienta: regresiones encontradas | 16 / 16 |
| Mismos casos: causa principal nombrada correctamente | 16 / 16 |
| Mismos casos: cambios inocuos reportados como regresiones | 0 / 8 |
| Commits sin un cambio reportados como regresiones | 0 / 50 |

Los casos son repositorios pequeños, y cada regresión de tiempo es de al menos 1.4x. Esto no muestra los mismos resultados para pull requests grandes. En una función estable que solo hace cómputo, las ralentizaciones del 15, 20 y 30 % se encontraron en 10 de 10 ejecuciones cada una.

## Límites

- No puede encontrar regresiones en código que ningún benchmark ejecuta.
- Probado solo en Linux, no en macOS ni Windows.
- Los runners de CI compartidos son ruidosos. Cambios de alrededor del 10 % pueden salir como inconclusos o incorrectos allí; usa una máquina dedicada para las decisiones que importan.
- Solo los cambios de Python se dividen por función. En otros lenguajes, cada bloque de líneas cambiadas se revierte por separado.
- Una caché mayor que el número de llamadas observadas puede parecer una fuga de memoria.
- Las instantáneas no incluyen el contenido de los submódulos.
- Un commit sin una herramienta de IA declarada se reporta como no declarado. La herramienta no adivina.

## Desarrollo

```bash
pip install -e '.[dev]'
pytest -m "not slow"     # seconds
pytest                   # with real measurements, about five minutes
```

El [documento de diseño](docs/design.md) acredita los métodos tomados de RamFlow, TorchClinic y Test Failure Triage Agent. Licenciado bajo [MIT](LICENSE).
