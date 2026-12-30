# JSON 보고서

`perfculprit compare --json report.json`의 형식입니다. `schema`는 `1`이며, 기존 필드의 뜻이 바뀌면 올립니다. 필드는 추가될 수 있습니다. 계산할 수 없는 값은 `null`입니다. 시간 단위는 나노초, 메모리 단위는 바이트입니다.

## 최상위

| 필드 | 내용 |
|---|---|
| `schema`, `tool` | 형식 버전, 도구 이름과 버전 |
| `base`, `head` | 비교한 커밋의 전체 해시. 커밋하지 않은 변경은 `WORKTREE` |
| `verdict` | `regression`, `error`, `inconclusive`, `improvement`, `not_comparable`, `no_change` 중 가장 앞의 것 |
| `environment` | CPU, 코어 수, 운영체제, Python 버전, 실행 대기 측정 가능 여부 |
| `settings`, `config_source` | 실제로 적용한 설정과 출처 |
| `commits[]` | `sha`, `author`, `subject`, `ai_tool`(커밋에 AI 사용 표시가 없으면 `null`) |
| `workloads[]` | 아래 참조 |

## `workloads[]`

| 필드 | 내용 |
|---|---|
| `name`, `kind` | 이름, `python` 또는 `command` |
| `verdict` | 이 워크로드의 판정 |
| `error`, `failed_side` | 실행하지 못했을 때만 있음. `failed_side`는 `base`, `head`, `both`, `unstable`. 변경 전 코드에서만 실행되지 않으면(`base`) 판정은 `error`가 아니라 `not_comparable` |
| `memory_error` | 메모리 측정만 실패했을 때의 이유. 회귀가 없으면 판정은 `inconclusive` |
| `time` | 실행시간 비교 |
| `memory` | `tracemalloc` 비교. 명령이면 `null` |
| `rss` | 상주 메모리 비교. 잴 수 없으면 `null` |
| `regressed[]` | 회귀한 지표. `time`, `memory`, `rss`, `leak` |
| `causes` | 지표 이름별 원인 추적 결과 |

### `time`

| 필드 | 내용 |
|---|---|
| `ratio`, `ci`, `confidence_level` | 변경 후 ÷ 변경 전, 신뢰구간, 신뢰수준 |
| `threshold` | 실제로 적용한 기준. A/A 편차가 크면 설정값보다 높음 |
| `null_ratio` | 같은 코드끼리 비교한 비율. 1에 가까워야 정상 |
| `cpu_ratio` | CPU 시간 비율 |
| `kind` | 늘어난 시간의 성격. `compute`, `blocking`, `mixed`, `contention`, `none` |
| `evidence` | 근거 수준. `strong`, `moderate`, `weak`, `insufficient` |
| `rounds`, `rejected_rounds`, `noisy` | 라운드 수, CPU 경합으로 버린 수, 경합이 계속됐는지 여부 |
| `base_ns`, `head_ns`, `loops` | 호출당 시간의 중앙값, 측정 한 번의 반복 횟수 |
| `points[]`, `null_points[]` | 라운드별 비율 |

### `memory`

`base_bytes`와 `head_bytes`는 호출 하나의 최대 할당량, `base_leak_per_call`과 `head_leak_per_call`은 호출당 남는 양입니다. `leak_calls`는 남는 양을 관찰한 호출 횟수입니다. 판정은 각각 `verdict`와 `leak_verdict`에 있습니다. 호출 하나가 너무 느려 남는 양을 재지 않았으면 `leak_verdict`가 `not_measured`입니다.

### `causes.<지표>`

| 필드 | 내용 |
|---|---|
| `status` | `confirmed`(증가분의 절반 이상을 설명), `partial`, `unexplained` |
| `explained` | 확인된 변경이 설명하는 비율의 합. 서로 겹치는 변경이면 1을 넘을 수 있음 |
| `changes[]` | 확인된 변경. `status`, `recovery`(되돌렸을 때 사라진 비율), `units[]` |
| `tested[]` | 되돌려 본 모든 변경과 결과. `confirmed`, `partial`, `rejected`, `broken` |
| `inseparable[]` | 단독으로 되돌리면 실행되지 않는 변경 |
| `untested[]` | 되돌려 보지 않은 변경 |
| `hotspots[]` | 늘어난 비용이 실제로 쓰인 함수. 원인과 다를 수 있음 |
| `notes[]` | `no_code_change`, `profile_failed` |

`units[]`에는 `path`, `functions`, `commits`, `hints`(정적 분석에 따른 추정), `diff`(줄별 실행 횟수 포함)가 있습니다.
