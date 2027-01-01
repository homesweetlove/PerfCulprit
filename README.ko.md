<p align="center">
  <a href="./README.md">English</a> |
  <strong>한국어</strong> |
  <a href="./README.ja.md">日本語</a> |
  <a href="./README.zh-CN.md">简体中文</a> |
  <a href="./README.es.md">Español</a> |
  <a href="./README.de.md">Deutsch</a> |
  <a href="./README.fr.md">Français</a>
</p>

# PerfCulprit

[설정](docs/configuration.md) · [설계](docs/design.md) · [평가 결과](docs/evaluation.md) · [예시 보고서](docs/example-report.html)

커밋 전후의 성능을 측정해 회귀를 찾고, **어느 변경 때문인지 되돌려 재 보고 확인**하는 도구입니다. 기능 테스트를 모두 통과한 변경도 느려질 수 있습니다. AI로 코드를 빠르게 바꿀수록 그런 변경을 눈으로 가려내기 어렵습니다.

```text
$ perfculprit compare

## 성능 회귀 1건

| 워크로드 | 판정 | 실행시간 | 최대 메모리 | 호출당 잔류 |
|---|---|---:|---:|---:|
| benchmarks/bench_orders.py::bench_unique | 회귀 | 159 µs → 11.8 ms (74배) | 170 KiB → 12.5 KiB (93% 감소) | – |
| benchmarks/bench_orders.py::bench_total | 회귀 없음 | 62.5 µs → 62.5 µs (차이 없음) | 464 B → 464 B (차이 없음) | – |

원인: shop/orders.py::unique_customers. 이 변경만 되돌려 다시 측정하니 늘어난 비용의 100%가 사라졌습니다.

- 작성 커밋: 3a1a6026ee Simplify order helpers (AI 사용 표시: Claude)
- 8행: 반복문 안에서 리스트를 처음부터 훑습니다. (…)

-        if order["customer"] not in seen:        # 실행 3,000회
+        if order["customer"] not in result:      # 실행 3,000회
```

아래 "직접 해 보기"로 만든 저장소의 실제 출력이며 일부를 줄였습니다.

## 기능

| | |
|---|---|
| 전후 비교 | 두 커밋, 브랜치 또는 커밋하지 않은 변경을 임시 스냅샷에서 측정합니다. 작업 트리는 건드리지 않습니다. |
| 실행시간과 메모리 | 호출 시간, 최대 할당량, 호출 후 남는 메모리, RSS. Python 함수와 임의의 명령을 지원합니다. |
| 원인 추적 | 변경을 함수 단위로 나눠 하나씩 되돌리고 다시 측정합니다. 작성 커밋과 줄별 실행 횟수를 함께 보여 줍니다. |
| GitHub Actions | 작업 요약과 PR 댓글(하나만 두고 갱신)을 남기고, 회귀가 있으면 작업을 실패시킵니다. |
| 보고서 | Markdown, JSON, HTML. 한국어와 영어 |

측정이 애매하면 통과로 처리하지 않고 **보류**라고 적습니다.

## 설치

Linux, Python 3.11 이상, Git이 필요합니다. 다른 의존성은 없습니다. 아직 PyPI에는 없으므로 저장소에서 설치합니다.

```bash
git clone https://github.com/homesweetlove/PerfCulprit
pip install ./PerfCulprit
```

## 직접 해 보기

회귀가 하나 섞인 작은 저장소를 만들어 측정합니다. 30초쯤 걸립니다.

```bash
PerfCulprit/examples/make_demo.sh demo
cd demo
perfculprit compare --html report.html
```

## 내 프로젝트에 쓰기

1. 벤치마크를 만듭니다. `bench_*.py` 파일의 `bench_*` 함수를 자동으로 찾습니다. `perfculprit init`이 예제를 만들어 줍니다.

   ```python
   # benchmarks/bench_search.py
   from mypackage.search import search

   ITEMS = [f"item-{i}" for i in range(20_000)]  # 실제 서비스와 비슷한 크기로


   def bench_search():
       return search(ITEMS, "item-19999")
   ```

2. 커밋하고 비교합니다.

   ```bash
   perfculprit compare                 # 직전 커밋과 비교. 수정 중인 파일이 있으면 HEAD와 비교
   perfculprit compare --base main     # main에서 갈라진 뒤의 변경 전체
   ```

종료 코드는 0(회귀 없음), 1(회귀), 2(사용법 오류), 3(측정 실패)입니다. 명령 측정, 기준값, 제한 시간은 [설정 문서](docs/configuration.md)에 있습니다.

## GitHub Actions

[examples/perfculprit-workflow.yml](examples/perfculprit-workflow.yml)을 `.github/workflows/performance.yml`로 복사하세요. 핵심은 다음과 같습니다.

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1
  with:
    fetch-depth: 0              # 변경 전 커밋이 필요합니다
    persist-credentials: false
- uses: homesweetlove/PerfCulprit@main  # 실제로는 커밋 해시로 고정하세요
  with:
    pr-comment: "true"
```

포크에서 온 PR에는 쓰기 권한이 없어 댓글 대신 작업 요약만 남깁니다. **측정은 PR의 코드를 실행합니다.** 적용 전에 [SECURITY.md](SECURITY.md)를 읽어 주세요.

## 정확도

정답을 아는 합성 사례와 변경이 없는 커밋으로 평가했습니다. 방법과 원자료는 [평가 결과](docs/evaluation.md)에 있습니다.

| | 결과 |
|---|---:|
| 도구를 보지 않은 별도 에이전트가 만든 사례 24건: 회귀를 찾음 | 16 / 16 |
| 같은 사례: 주된 원인을 정확히 지목 | 16 / 16 |
| 같은 사례: 무해한 변경을 회귀로 판정 | 0 / 8 |
| 변경이 없는 커밋을 회귀로 판정 | 0 / 50 |

사례는 작은 저장소이고 시간 회귀는 모두 1.4배 이상입니다. 큰 PR에서도 같은 결과가 나온다는 뜻은 아닙니다. 계산만 하는 안정적인 함수에서는 15, 20, 30 % 느려진 경우를 각각 10번 중 10번 찾았습니다.

## 한계

- 벤치마크가 실행하지 않는 코드의 회귀는 찾지 못합니다.
- Linux에서만 시험했습니다. macOS와 Windows에서는 확인하지 않았습니다.
- 공유 CI 러너에서는 측정이 흔들립니다. 10 % 안팎의 변화는 보류나 오판이 나올 수 있으니 중요한 판단은 전용 장비에서 하세요.
- 원인을 함수 단위로 나누는 기능은 Python에만 있습니다. 다른 언어는 변경 묶음 단위로 되돌립니다.
- 관찰한 호출 수보다 큰 캐시는 메모리 누수로 보일 수 있습니다.
- 서브모듈의 내용은 스냅샷에 들어가지 않습니다.
- 커밋에 AI 사용 표시가 없으면 AI 작성 여부를 알 수 없습니다. 추측하지 않습니다.

## 개발

```bash
pip install -e '.[dev]'
pytest -m "not slow"     # 몇 초
pytest                   # 실제 측정 포함, 5분 안팎
```

RamFlow, TorchClinic, Test Failure Triage Agent에서 가져온 방법은 [설계 문서](docs/design.md#이전-프로젝트에서-가져온-것)에 정리했습니다. 라이선스는 [MIT](LICENSE)입니다.
