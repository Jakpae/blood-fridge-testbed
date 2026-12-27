# 실험 설계 (`experiment-design.md`)

본 문서는 혈액 냉장고 센서 위변조 탐지·복원 테스트베드의 연구 질문(RQ), 가설, 변수, 평가지표, 통계 검정 방법 및 **이슈 #8(네트워크 실험 도구)의 시나리오 표**를 정의한다.
사람(레포 소유자)의 검토와 승인을 거쳐 #8 구현 및 논문 본 실험의 기준으로 확정한다(`docs/agent-assignments.md` 교차 리뷰 규칙).

> 상태: **확정 (D1~D6, D8: 2026-12-20 소유자 결정 / D7: 보류 — 장비 확인 중)** — 결정 기록은 [이슈 #8 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8)에 있으며, 7장 표에 요약하였다.
> 기준 규약: [`docs/interfaces.md`](../interfaces.md) (v1.7, `late` 저장 v1.2 · `power_lost` v1.3~v1.4 · `env_lost` 및 실시간 최대 90초 대기/마감 전 `late` 사용 v1.5 [PR #157](https://github.com/Jakpae/blood-fridge-testbed/pull/157) merge됨 · 두절 경보 끝 조건 변경 v1.6 [PR #189](https://github.com/Jakpae/blood-fridge-testbed/pull/189) merge됨 · `det/alarm` 24시간 `late` 저장 v1.7 [#223](https://github.com/Jakpae/blood-fridge-testbed/issues/223); 기존 B-09의 두절 경보 횟수는 v1.5 규칙 기준 값), [`README.md`](../../README.md), [`simulation/README.md`](../../simulation/README.md), PR #17(`detection/README.md`), [`threat-model.md`](threat-model.md)

---

## 1. 연구 질문 (RQ) 및 가설 (Hypotheses)

아이디어톤 기준선(`README.md`, 가상 냉장고 8대, 공격 350회)에서는 위장 공격 150/150 탐지(중앙값 8~12분), 오경보 0.07회/일, 위장 구간 복원 오차 0.9~1.5°C, HMAC 변조·재전송 차단 117/117을 달성하였다. 본 테스트베드 연구는 이를 **실시간 파이프라인·네트워크 보안·통신 손상**으로 확장하여 1차 논문에서 RQ1~RQ3에 답하고, 실물 냉장고 검증(RQ4)은 후속 확장으로 다룬다(`D1` 안 B 확정).

| RQ | 연구 질문 | 연구 가설 (H) |
| --- | --- | --- |
| **RQ1 (전송 무결성·차단)** | `docs/interfaces.md`의 2계층 전송 보안(TLS 8883 + ACL + HMAC-SHA256 + `(boot,seq)` 영속 카운터 + `ts` 신선도 검사)은 제어망 네트워크 공격을 정상 트래픽 오차단 없이 차단할 수 있는가? | **H1**: 미서명·위조 서명·ID 사칭·재전송·`boot` 되감기·미래 시각 주입·신선도 만료 지연 재전송(`tele`는 **3,600초 초과**, `det/alarm`은 **24시간(86,400초) 초과**, `det/est`는 **30초 초과**) 공격은 각각 규약(v1.2, `det/alarm`은 v1.7)상 정확한 실패 코드(`malformed`, `unknown_node`, `id_mismatch`, `auth_fail`, `replay`, `stale`, `future`)로 **100% 차단**된다. *(단, `tele`가 30초~3,600초, `det/alarm`이 30초~24시간(v1.7) 늦은 경우는 거부가 아니라 `late`로 수락·저장되며, 이미 수신한 `(boot, seq)`의 재전송은 시각과 무관하게 `replay`로 차단된다.)* 정상 동기화(NTP) 환경에서 정상 메시지 오차단율은 **0%**를 유지한다. |
| **RQ2 (통신 손실·지연과 물리 탐지·복원)** | 네트워크 패킷 손실(0~20%), 지연, 지터가 실시간 스트리밍 탐지 엔진(`detection/`, 10초→1분 집계, 다 오면 바로 마감·아니면 최대 90초 대기, `tele` 30~3,600초 `late` 중 마감 전 도착분 실시간 사용 / 3,600초 초과 `stale`, `det/alarm` 30초~24시간 `late` / 24시간 초과 `stale`, `det/est` 30초 초과 `stale`; 규약 v1.5·v1.7, #154·#223)의 탐지율·탐지 지연·온도 복원 오차·오경보율에 어떤 영향을 미치는가? | **H2a (탐색적 결과, 비열등 검증 전)**: 10초 발행·1분 평균 집계 및 결측 유지 CUSUM 구조 덕분에 **120초 이하 연속 손실(및 독립 손실)에서 패킷 손실률 1~5% 구간의 탐지율과 탐지 지연이 손실 0% 대비 사전 지정 비열등 한계(4.2절) 이내로 유지될 것**으로 가설을 둔다. *(주의: [이슈 #137](https://github.com/Jakpae/blood-fridge-testbed/issues/137)에 따라 `30/30` 비교(종류별 95% 신뢰 하한 약 `90%`)만으로 비열등(허용 한계보다 나쁘지 않음)을 확증할 수 없으므로, 아래 수치는 **탐색적 결과**로 해석한다. #68의 0~20% 결과는 한 분 안 표본이 모두 같은 조건(`hold`)에서 나온 것이라 H2a의 근거로 쓰지 않는다. `intra=interp` 조건(#94, 보간 수정 #103 이후)으로 재측정한 [PR #99](https://github.com/Jakpae/blood-fridge-testbed/pull/99)(`7b893a3` merge됨)에서 0%·1%·5%의 `env_only`·`both`, 독립·120초 연속 손실 모두 **공격 4종 각각 30/30건 탐지, 오경보 0건**(종류별 95% 신뢰 하한 약 90%)이었다. 반면 **수정 전 엔진(#125 이전) 기준** [PR #120](https://github.com/Jakpae/blood-fridge-testbed/pull/120)(`ad895bd` merge됨)에서 `offset`·양 채널(`both`) **90틱(15분) 연속 손실**이면 1%에서 `28/30`(오경보 7건), 5%에서 `25/30`(오경보 11건)만 탐지되므로, H2a의 탐색적 범위는 120초 이하 연속 손실로 한정한다.)*<br>**H2b**: 손실률 10~20% 또는 지연이 실시간 마감 대기(최대 90 s, 다 오면 바로 마감; 이전 15 s) 및 `late`/`stale` 경계(`tele` 30 s·3,600 s; 마감 전 `late`는 실시간 사용)에 근접하면 유효 표본 감소 및 구간 결측이 증가하여 탐지 지연과 복원 MAE가 유의하게 상승한다. *([PR #99](https://github.com/Jakpae/blood-fridge-testbed/pull/99) `intra=interp`(#94, 보간 수정 #103 이후), 양 채널 20% 120초 연속 vs 0%, **종류별 30건** 기준: 4종 모두 30/30 탐지(95% 신뢰 하한 약 90%)·오경보 0건이었으나, 시드별 차이(20% 연속 − 0%) 평균은 `offset` MAE `+0.027°C`·TTD `+0.13분`, `multi` MAE `+0.011°C`·TTD `+0.13분`, `defrost_replay` MAE `+0.059°C`·TTD `+0.50분`, `compoff_replay` MAE `+0.038°C`·TTD `+0.80분`으로 재생 계열을 중심으로 오차·지연이 소폭 증가했다. 또한 **수정 전 엔진(#125 이전) 기준** [PR #120](https://github.com/Jakpae/blood-fridge-testbed/pull/120) 양 채널 20%·90틱(15분) 연속 손실에서는 7종 탐지가 `20~24/30`(`spike` 제외 6종 `20~23/30`, 오경보 `28`건/30회)으로 크게 떨어졌다(`spike`는 30회 중 실제 변조 27회로 무손실에서도 `27/30`, 변조 기준 `27/27`; 양 채널 20%·90틱에서는 `24/30`, 변조 기준 `24/27`). 4종 합산 MAE 중앙값은 두 무리(`offset`·`multi` vs 재생 계열) 사이의 빈틈에 놓이므로 쓰지 않으며, 상세 표와 원인은 5.2.1절 참조.)*<br>**H2c**: `pwr` 계측 채널을 손상 없는 독립 경로로 분리한 조건이 양 채널 동시 손상 조건보다 높은 손실률에서도 복원 오차와 탐지 지연을 유의하게 낮게 유지한다. *(**수정 전 엔진(#125 이전) 기준** [PR #120](https://github.com/Jakpae/blood-fridge-testbed/pull/120)의 20%·90틱(15분) 연속 손실에서 **환경 채널만(`env_only`)** 끊기면 `spike`를 뺀 6종 모두 `30/30` 탐지·오경보 `0`건(`spike` `27/30`, 변조 기준 `27/27`)인 반면, 양 채널(`both`)이 끊기면 `20~24/30`·오경보 `28`건으로 떨어진다. 다만 양 채널 열화에는 수정 전 엔진(#125 이전)이 전력 결측을 직전 값으로 채우는 방식의 영향이 크므로, 엔진은 #125로 수정됐고 고친 엔진의 재측정 결과는 #8에 올라오면 별도 표로 추가한다.)* |
| **RQ3 (보안 전송 오버헤드)** | 4가지 보안 전송 모드(`평문`, `HMAC`, `TLS`, `HMAC+TLS`) 간 바이트 오버헤드, 종단 간 지연, 연결 수립 시간, ESP32 CPU·전력 비용*(측정 장비 `D7` 확정 후 측정)*의 트레이드오프는 어떠한가? | **H3a**: 지속 연결(persistent MQTT QoS 1)에서 `HMAC` 단독은 `평문` 대비 고정 바이트 증가(봉투 + 64자 hex 태그 + 메타데이터)와 1 ms 미만의 연산 비용만 추가한다.<br>**H3b**: `TLS` 및 `HMAC+TLS`는 초기 핸드셰이크 수립 시간과 재연결 시 에너지 비용이 크게 증가하나, 지속 연결 정상상태의 10초 주기 발행에서는 ESP32 CPU·대역폭 여유 범위 내에서 1분 탐지 주기에 영향을 주지 않는다. |
| **RQ4 (실물 테스트베드 타당성 — 1차 논문 범위 밖, 후속 확장)** | 시뮬레이션에서 검증한 전력 기반 열모델·가상 온도 센서(증발기 배관 온도 `Te` 대체)·실시간 CUSUM 파이프라인이 실물 소형 냉장고와 ESP32 노드에서도 유효하게 동작하는가? | **H4**: 실물 정상 운전 데이터로 보정한 `ThermalModel`과 `VirtualTemp`(`Te` → `psat_r134a(Te)`)는 실제 센서 위조 및 냉각 차단 시나리오에서 기준 통계 탐지기보다 유의하게 높은 탐지율과 낮은 복원 MAE를 달성한다. *(후속 확장 EXP-D에서 검증)* |

> **확정 [D1 — 연구 질문 범위] (2026-12-20, 안 B)**: **1차 논문은 에뮬레이터 + ESP32 네트워크 실측(RQ1~RQ3) 중심**으로 진행하고, **실물 냉장고 검증(RQ4, EXP-D)은 1차 논문 범위 밖의 후속 확장**으로 둔다. *(검토 배경: 에뮬레이터·ESP32 통합과 실물 소형 냉장고 1대 보정·장기 데이터를 한 논문에 묶을지, 네트워크 실측을 먼저 투고하고 실물 냉장고 장기 데이터를 후속 확장할지 검토하여 안 B로 확정함.)*

---

## 2. 독립변수와 종속변수

### 2.1 독립변수 (Independent Variables)

| 구분 | 변수명 | 수준 (Levels) | 비고 |
| --- | --- | --- | --- |
| **보안 전송 모드** | `sec_mode` | `plain` (1883 평문), `hmac` (1883 + HMAC 봉투), `tls` (8883 TLS), `hmac_tls` (8883 TLS + HMAC 봉투) | RQ1, RQ3 핵심 변수 (#8 `network/overhead/`) |
| **네트워크 공격 유형** | `net_attack` | **구현됨(#66 `craft.py`)**: `no_signature`(`→ auth_fail`), `forged_signature`(`→ auth_fail`), `unknown_node`(`→ unknown_node`), `id_spoof`(`→ id_mismatch`), `replay`(`→ replay`), `boot_rewind`(`→ replay`), `stale_replay`(`>3600 s → stale`)<br>**구현됨(#92 `craft.py`)**: `no_tag`(`→ malformed`), `bad_json`(`→ malformed`), `non_ascii_tag`(`→ auth_fail`), `future_ts`(`→ future`, 시계가 틀어진 정상 노드 모사·키 필요), `past_stale`(`>3600 s → stale`, 키 필요)<br>**미구현**: `mitm_tamper` | RQ1 (`network/attacks/craft.py` 실제 이름 기준) |
| **물리·센서 위조 공격 유형** | `cps_attack` | `none` (정상), `offset`, `spike`, `drift`, `multi`, `defrost_freeze`, `defrost_replay`, `compoff_replay`, `missing` | `simulation/attacks.py` 정의 준수 |
| **패킷 손실률** | `loss_pct` | `0%`, `1%`, `5%`, `10%`, `20%` | #8 완료 조건 명시 (`tc netem loss`) |
| **네트워크 지연 · 지터** | `delay_jitter` | 기본: `0 ms`, `50±10 ms`, `200±50 ms`, `1000±200 ms`<br>경계 확장(포함): `5000±1000 ms`, `20000±5000 ms`, `35000±2000 ms` | **확정 [D3] (2026-12-20)**: `B-06` 경계 및 `late`(규약 v1.2, [PR #57](https://github.com/Jakpae/blood-fridge-testbed/pull/57) merge됨) 비교 포함 |
| **손상 적용 대상 채널** | `impair_target` | `env_only` (제어망만 손상) vs `both` (`env`+`pwr` 동시 손상) | **확정 [D2] (2026-12-20)**: `env_only` 기본 + `both` 비교군(`B-07`) 포함 |
| **탐지기 구성 (기준선 비교)** | `detector_cfg` | `C1` 통계만(`z_T,z_P,maha,cusum_T`), `C2` 통계+가상센서, `C3` 전체(통계+가상센서+전력 열모델+전환점) | `simulation/detect.py`의 `CONFIGS` 대응 |
| **연결 패턴 (오버헤드)** | `conn_pattern` | `persistent` (장기 유지) vs `reconnect` (주기적 재연결/세션 단절) | 핸드셰이크 비용 상각 효과 분리 ([Dimov et al., 2022](https://doi.org/10.1109/NOMS54207.2022.9789806)) |

### 2.2 통제변수 (Controlled Variables)
- 샘플링·발행 주기: 노드 1 Hz 샘플링, 10초 평균 발행(`TELE_PERIOD_S = 10`), 탐지기 UTC 1분 구간 평균(`60 s`) — `docs/interfaces.md` 5장 고정.
- MQTT QoS: `tele` 및 `det/alarm`은 QoS 1 고정 (**확정 [D6], 2026-12-20**: `tc netem` 실시간 QoS 1과 `detection replay` 순수 드롭 `B-09` 병행 보고).
- 탐지기 파라미터: `WINDOW_H = 30`분, `CUSUM_K = 1.0`(단측 열모델 `k = 2.0`), `Z_CLIP = 4.0`, `THR_MARGIN = 1.1`, **실시간 마감 대기 = 최대 90 s** (`pwr`·`env` 표본이 다 오거나 더 보낼 수 없으면 바로 닫고, 그렇지 않으면 분 종료 후 최대 90 s 대기; 이전 15 s에서 v1.5로 변경), `tele`: 30~3,600 s `late` (**마감 전 도착한 `late` 표본은 `ok`와 동일하게 실시간 탐지에도 사용**, 닫힌 뒤 도착한 표본은 사후 분석용으로만 저장) / `>3600 s` `stale`, `det/alarm`: 30 s~24시간 `late` / `>86,400 s` `stale`(v1.7, [#223](https://github.com/Jakpae/blood-fridge-testbed/issues/223)), `det/est`: `>30 s` `stale`(늦게 내보낸 `det/*`의 `ts`는 발행 시각이며 어느 분인지는 `bin_ts`로 판별), `future = 5 s` (규약 v1.5, [#154](https://github.com/Jakpae/blood-fridge-testbed/issues/154)).
- 에피소드 길이·공격 시각: 기준 에뮬레이션은 공격 전 정상 구간 240분 이상 + 공격 구간 90~360분(시뮬레이션 `attacks.py`는 2일 = 2,880분 중 마지막 180~360분).
- 격리망 환경: `localhost` 또는 `10.42.0.0/24` 격리망 고정, 호스트 시각은 로컬 `chrony` 서버로 동기화.

### 2.3 종속변수 (Dependent Variables)
6개 평가지표군(3장 상세 정의): **탐지율, 오경보율, 탐지 지연(및 6°C 여유), 복원 오차(및 시작 추정·원인 판별), 차단율, 오버헤드**.

---

## 3. 평가지표 정의 (Evaluation Metrics)

모든 지표는 재현 가능한 수식과 단위로 정의하며, 결과 CSV는 `network/experiments/`에서 자동 산출한다.

| 지표군 | 세부 지표 | 정의 / 산식 | 단위 | 기준선 참고값 (`README.md`, PR #17) |
| --- | --- | --- | --- | --- |
| **1. 탐지율** | 공격 탐지율 (TPR) | $\frac{\text{공격 구간 내 } \ge 1\text{회 경보 발생 에피소드 수}}{\text{전체 공격 에피소드 수}} \times 100$ | % | 전체 350/350 (100%), 위장 150/150 (100%) |
| **2. 오경보율** | 일당 오경보 횟수 (FAR/day) *(계획과 달라진 점 참조)* | $\frac{\text{정상 운전 구간에서 발생한 독립 경보 이벤트 수}}{\text{정상 운전 총 일수}}$ | 회/일 | 0.07회/일 (정상 약 627일) |
| | 에피소드당 오경보율 (FPR) | 공격 시작 이전 정상 구간에 경보가 울린 에피소드 비율 | % | 목표 < 1% |
| **3. 탐지 지연** | 탐지 지연 (TTD) *(계획과 달라진 점 참조)* | $t_{\text{first\_alarm}} - t_{\text{attack\_onset}}$ (중앙값, IQR, 95백분위) | 분 | 위장 공격 중앙값 8~12분 (스트리밍 `defrost_replay` +9분, 1회 실행, #17) |
| | 6°C 도달 전 탐지율 | 실제 온도 $T_{\text{true}}$가 6.0°C를 넘기 전에 첫 경보가 울린 위장 공격 비율 | % | 138/150 (92.0%, 12회 초과) |
| | 안전 여유 시간 (Margin) *(계획과 달라진 점 참조)* | $t_{T_{\text{true}} \ge 6^\circ\text{C}} - t_{\text{first\_alarm}}$ (양수면 6°C 도달 전 경보) | 분 | 양수 클수록 안전 |
| **4. 복원 오차** | 공격 구간 복원 MAE / RMSE | $\frac{1}{|A|}\sum_{t \in A} |T_{\text{est}}(t) - T_{\text{true}}(t)|$, $\sqrt{\frac{1}{|A|}\sum_{t \in A}(T_{\text{est}}(t) - T_{\text{true}}(t))^2}$ | °C | 위장 공격 MAE 0.9~1.5°C (보고값 6.5~13.2°C) |
| | 결측 구간 복원 MAE | `missing` 또는 패킷 손실로 `T_rep`이 결측된 구간의 `T_est`(`gap_thermal`) MAE | °C | 스트리밍 `missing` 0.09°C (1회 실행, #17) |
| | 조작 시작 추정 오차 | $|\hat{t}_{\text{onset}} - t_{\text{attack\_onset}}|$ (중앙값, IQR) | 분 | 1~4분 |
| | 원인 센서 판별 정확도 | 경보 종료 시점 최종 `sensors`(`T` vs `T+P`)가 실제 위조 대상과 일치한 비율 | % | `spike` 제외 300/300 (100%) |
| **5. 차단율** | 공격 차단율 (BR) | $\frac{\text{주입 공격 중 기대 실패 코드로 거부된 건수}}{\text{총 주입 공격 건수}} \times 100$ (`verdict` 기준) | % | 117/117 (100%) |
| | 정상 오차단율 (FRR) | $\frac{\text{정상 메시지 중 } \text{verdict} \ne \text{'ok'}\text{ 건수}}{\text{총 정상 메시지 건수}} \times 100$ | % | 0/1,883 (0%) |
| **6. 오버헤드** | 메시지당 전송 바이트 | MQTT 애플리케이션 페이로드 크기 및 TCP/TLS 포함 L2/L4 와이어 바이트(pcap 측정) | bytes/msg | — (#8 신규 실측) |
| | 종단 간 전송 지연 | $t_{\text{collector\_recv}} - t_{\text{node\_ts}}$ (평균, 중앙값, p95, p99) | ms | — (#8 신규 실측) |
| | 연결 수립 시간 | TCP 3-way + (TLS 핸드셰이크) + MQTT CONNACK 수신까지 소요 시간 | ms | — (#8 신규 실측) |
| | ESP32 CPU · 전력 비용 | 서명·암호화 연산 시간(μs/ms), 평균 전류(mA)·전력(mW), 메시지당 에너지(mJ/msg) | ms, mW, mJ | — (#4 계측 로그 연계) |
| | 게이트웨이 탐지 처리 시간 | 1분 구간 1 스텝 처리 소요 시간 | ms/min | Ryzen 5 7500F 약 7 ms (중앙값 6.7 ms, 95백분위 9.3 ms; 최적화 전 36.5 ms / 95백분위 43.4 ms, `detection/README.md`, #176; RPi 미측정) |

---

## 4. 반복 횟수 및 통계 검정 방법

### 4.1 반복 횟수 (Sample Size & Seeding)

> **확정 [D4 — 반복 횟수와 에뮬레이터 실행 예산] (2026-12-20)**
> **EXP-B는 조건당 30회 × 핵심 공격 4종(대응 시드)**으로 확정한다. *(근거: 동일 물리 에피소드에 대한 대응 표본 설계로 개체 간 분산을 제거하여 통계적 검정력과 실행 시간의 균형을 확보함.)*

| 실험군 | 확정 반복 횟수 | 난수 시드 정책 | 근거 |
| --- | --- | --- | --- |
| **EXP-A (네트워크 공격 차단)** | 공격 유형 8종 × **100회** = 800회 + 정상 메시지 2,000건 이상 | 고정 시드 리스트(`seed=1000..1099`) | 100회 기준 Clopper-Pearson 95% 신뢰구간 하한이 100/100일 때 96.4%로 확보됨 |
| **EXP-B (통신 손상 × 탐지·복원)** | **(확정, D4)** 손실률 5단계(0,1,5,10,20%) × 핵심 공격 4종(`offset`, `multi`, `defrost_replay`, `compoff_replay`) × **30회** = 600 에피소드 (+ 정상 운전 30일 상당)<br>*(후속 확장 후보: 전체 공격 7종 + `missing`, 냉장고 8대 순환 배정 × 40~50회)* | 에피소드마다 동일 시드 쌍(paired design: 같은 물리 궤적에 손실률만 다르게 적용) | 동일 물리 에피소드에 대한 대응 표본(paired) 설계로 개체 간 분산을 제거해 30회로도 높은 검정력 확보. 오프라인 `detection replay`로 1차 전수 스캔 후 실시간 파이프라인(`tc netem`) 검증 병행 가능 |
| **EXP-C (보안 오버헤드)** | 4개 모드 × 지속 연결 **1,000 메시지 × 5회 반복**(5,000건/모드) + 재연결 핸드셰이크 **50회/모드** | 실행 순서 무작위화(워밍업 50건 제외) | 네트워크·OS 스케줄링 지터의 꼬리 분포(p95, p99)를 안정적으로 추정 |
| **EXP-D (실물 테스트베드 — 후속 확장, D1)** | 정상 운전 보정 **4~7일** + 공격 시나리오당 **5~10회** 반복 | 실험 일시·실내 외기온도(`Ta`) 기록 | 실물 냉장고 열 시정수(~수 시간)로 인해 대규모 반복이 제한적이므로 물리 복귀 시간(안정화 ≥ 2시간) 확보 필요 |

### 4.2 통계 검정 방법

> **확정 [D5 — 통계 검정 기준] (2026-12-20)**
> **비모수 검정(Friedman + Wilcoxon + Holm-Bonferroni, $\alpha = 0.05$)과 10,000회 부트스트랩 95% CI**를 기준 통계 검정으로 확정한다. *(근거: 탐지 지연(TTD), 복원 오차(MAE), 전송 지연은 정규성을 따르지 않는 오른쪽 꼬리(right-skewed) 분포를 보이므로 비모수 검정과 부트스트랩 신뢰구간이 적합함.)*

1. **요약 통계량**:
   - 연속형 비정규 지표(탐지 지연, 복원 MAE, 종단 간 지연): **중앙값(Median), 사분위범위(IQR), p95**를 주 지표로 보고하고 평균 ± 표준편차를 병기한다.
   - 비율 지표(탐지율, 6°C 전 탐지율, 차단율, 오차단율): **비율(%)과 Clopper-Pearson 정확 95% 신뢰구간**을 보고한다.
2. **가설별 검정 방법** (유의수준 $\alpha = 0.05$, 양측 검정):
   - **EXP-A (차단율·오차단율)**: 이항 정확 검정(exact binomial test) 및 Clopper-Pearson 95% CI.
   - **EXP-B (손실률 5수준 / 지연 수준별 탐지 지연·복원 MAE 비교)**:
     - 동일 에피소드 시드를 공유하는 대응 설계이므로 **Friedman 검정**(전체 차이 유무) → 유의할 경우 **Wilcoxon signed-rank 사후 검정 + Holm-Bonferroni 다중비교 보정**으로 손실 0% 기준선 대비 각 손실률(1, 5, 10, 20%)의 유의한 저하 시작점(breakpoint)을 판별.
     - 탐지율(이진 성공/실패) 비교: **Cochran's Q 검정** → 사후 **McNemar 정확 검정**(Holm 보정).
     - 단조 추세 확인: **Spearman 순위 상관계수($\rho$)** 또는 Jonckheere-Terpstra 추세 검정.
     - 효과크기: rank-biserial correlation($r$) 및 중앙값 차이의 **10,000회 부트스트랩 95% CI**.
   - **EXP-C (보안 모드 4종 오버헤드 비교)**:
     - **Kruskal-Wallis H 검정**(또는 반복 측정 시 Friedman 검정) → **Mann-Whitney U / Wilcoxon 사후 검정(Holm-Bonferroni 보정)** + 중앙값 차이 및 백분율 증가율(%).
3. **채점·추론 보완 규칙 ([이슈 #137](https://github.com/Jakpae/blood-fridge-testbed/issues/137) — 본 실험 재측정 전 적용)**:
   - **비열등 한계 (Non-inferiority margin, H2a)**: 단순 `30/30` vs `30/30` 무차이만으로 비열등(허용 한계보다 나쁘지 않음)을 주장하지 않는다(`30/30`의 단측 95% 신뢰 하한은 약 `90%`). [이슈 #137](https://github.com/Jakpae/blood-fridge-testbed/issues/137)(2026-12-22 확정, 결과를 본 뒤 변경 금지)에서 확정한 비열등 기준은 **① 손실 때문에 놓친 비율 5%p 이하(두 탐지율의 단순 차이가 아니라, 공격별 시드 60개 중 무손실에서는 탐지했으나 손실 때문에 놓친 회차 / 60의 단측 95% 정확 상한 — 0회 4.87% 통과, 1회 7.66% 미통과)**와 **② 평균 탐지 지연 증가 1분 이하(같은 시드끼리 짝지은 차이의 부트스트랩 95% 신뢰구간 상한)**이다. 두 지표가 모두 한계 안에 들어올 때만 "비열등(허용 한계보다 나쁘지 않음)"으로 적는다(기준을 충족해도 변화가 전혀 없다는 뜻은 아니다).
   - **미탐의 중도절단 처리 (Right-censoring) 및 전체 구간 MAE**: 미탐 회차를 평균·중앙값에서 빼고 탐지된 회차만으로 지연(TTD)을 요약하거나 경보 활성 분만으로 복원 MAE를 요약하면, 미탐이 많은 조건이 오히려 좋아 보일 수 있다. 따라서 **TTD는 미탐을 공격 구간 길이(`length_min`)에서 우측 중도절단(right-censored)**된 관측치로 처리한다(예: Kaplan-Meier 누적 탐지 곡선과 중앙값 도달 시점 보고, 미탐이 50%를 넘으면 `>length_min`으로 표기; 비모수 순위 검정 시에는 미탐에 `length_min` 이상의 최대 순위를 부여). **복원 MAE는 경보 활성 분 기준(`MAE_restored`)과 공격 구간 전체 분 기준 MAE를 함께 보고**한다.
   - **정상 운전 길이와 오경보율(FAR/day) 신뢰 상한**: 정상 구간이 짧으면(예: 조건당 `4.4일`) 오경보가 **0건**이어도 정확 포아송 단측 95% 신뢰 상한($-\ln(0.05)/T \approx 2.996/T$)이 **하루 약 `0.68건`**으로 넓다. 따라서 FAR/day를 보고할 때는 **총 정상 운전 일수($T$)와 95% 포아송 상한을 반드시 병기**하며, 목표 상한을 낮추기 위해(예: 0건 기준 `0.1회/일` 이하 → 최소 **`T ≥ 30일`**, `0.05회/일` 이하 → 최소 **`T ≥ 60일`**) **긴 정상 운전 전용 실행**을 별도로 수행한다.
   - **동반 보고 기준 (재측정 설계 반영)**: ① 같은 시드의 `none` 대조군에서 동일 구간의 경보 수를 함께 보고하고, ② 간이(`--quick`) 모델 대신 정식 보정 모델과 여러 대의 냉장고별 모델을 사용하며, ③ 공격 시작 시각을 시드마다 다르게 둔다. `B-06`은 설정 지연 대신 실제 표본 나이로도 보고하고, 정상 중복 전송은 `payload_sha256`이 동일한 재전달을 별도로 분리 집계한다.

#### 계획과 달라진 점 (2026-12-23 기록)

> **사후 기록 안내**: 아래 내용은 실험 결과를 본 뒤에 원래 계획(위 D5 및 4.1·4.2절)과 실제 구현·계산(`network/`, `detection/`)의 차이를 대조해 적은 기록이다. 원래 계획은 지우거나 고쳐 쓰지 않고 그대로 두었다.

저장소의 `network/`와 `detection/`에는 Friedman, Wilcoxon, Cochran's Q, McNemar, Kruskal-Wallis, Mann-Whitney, Spearman/Jonckheere-Terpstra, rank-biserial correlation, Holm-Bonferroni 보정을 계산하는 코드가 없으며, 이 검정들은 계산하지 않았다.

| 구분 | 계획한 검정 (4.2절·D5) | 실제로 쓴 방법 | 하지 않은 것 | 바꾼 이유 |
| --- | --- | --- | --- | --- |
| **EXP-A (차단율·오차단율)** | 이항 정확 검정 및 Clopper-Pearson 95% CI | 무작위 요인이 없는 결정적 `verify()` 검증 함수의 일치 건수만 보고(`100/100`, `2,207/2,207`) | 이항 정확 검정, Clopper-Pearson 95% CI | 결정적 로직이므로 확률적 차단율이나 신뢰구간을 붙이지 않음 |
| **EXP-B (손실·지연, B-09)** | Friedman → Wilcoxon + Holm-Bonferroni, Cochran's Q → McNemar(+ Holm), Spearman / Jonckheere-Terpstra, rank-biserial $r$, 10,000회 부트스트랩 95% CI | [#137](https://github.com/Jakpae/blood-fridge-testbed/issues/137)(2026-12-22 확정) 비열등 판정: **① 손실 때문에 놓친 비율**(무손실에서는 탐지했으나 손실에서는 미탐인 회차 / 60)의 단측 95% 정확 상한 5%p 이하, **② 같은 시드끼리 짝지은 지연 차이**의 **100,000회 부트스트랩 95% 구간**(계획 10,000회와 다름; 백분위수 2.5%·97.5%, NumPy RNG 시드 2026) 상한 1분 이하([#8 B-09 재측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7946068929) 확인, `#190` 재측정 판정 스크립트 동일; `#183`은 같은 기준으로 이전 133·93·54 재현 확인([#8 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7959119880))). **280개 판정에 다중비교 보정 없음** | Friedman, Wilcoxon, Cochran's Q, McNemar, Spearman / Jonckheere-Terpstra, rank-biserial $r$, Holm-Bonferroni 보정 | 차이가 없다는 검정 결과는 비열등의 증거가 아니므로 비열등 한계를 먼저 정해 판정함([#137](https://github.com/Jakpae/blood-fridge-testbed/issues/137)). 부트스트랩을 100,000회로 늘린 이유와 다중비교 보정을 생략한 이유는 따로 기록하지 않았다 |
| **EXP-C (보안 오버헤드)** | Kruskal-Wallis H(또는 Friedman) → Mann-Whitney U / Wilcoxon + Holm-Bonferroni, 중앙값 차이 및 백분율 증가율(%) | `network/experiments/expc.py`의 `paired_summary`: 같은 회차 중앙값끼리 뺀 짝지은 차이(`sec_mode − baseline`, ms)의 중앙값과 회차 단위 10,000회 부트스트랩 95% 구간(2.5·97.5백분위수). **다중비교 보정 없음** | Kruskal-Wallis H, Friedman, Mann-Whitney U, Wilcoxon, Holm-Bonferroni 보정, 백분율 증가율(%) | 이유를 따로 기록하지 않았다 |

- **회차 수 차이 (4.1절 계획 vs 실제)**:
  - **EXP-A**: 4.1절은 공격 유형 8종 × **100회** = 800회 + 정상 메시지 2,000건 이상으로 적었으나, 실제 실행(`network/attacks/campaign.py`, [PR #163](https://github.com/Jakpae/blood-fridge-testbed/pull/163)·[PR #167](https://github.com/Jakpae/blood-fridge-testbed/pull/167))은 **거부 대상 12종(공격 10종, 시계 이상 노드 2종) × 100회**와 대조군 **`late_control` 100건**, 정상 메시지 **2,207건**으로 실행했다(바꾼 이유는 따로 기록하지 않았다).
  - **EXP-C**: 4.1절은 지속 연결 `1,000 메시지 × 5회 반복`(5,000건/모드)으로 적었으나, 실제 코드(`network/experiments/expc.py`, [PR #171](https://github.com/Jakpae/blood-fridge-testbed/pull/171))와 측정(시드 3개)은 **시드마다 지속 연결 `1,000건 × 30회차`(30,000건/모드, 워밍업 50건 제외) + 재연결 50회/모드**로 실행했다(변경 이유는 [PR #171](https://github.com/Jakpae/blood-fridge-testbed/pull/171)에 따로 기록하지 않았다).
  - **EXP-B**: 4.1절(D4)은 핵심 공격 4종 × **30회**로 적었으나, [#137](https://github.com/Jakpae/blood-fridge-testbed/issues/137) 이후 B-09 재측정은 공격 7종(+ `none`) × **시드 60개**로 실행했다(시드 30개로는 손실로 놓친 회차가 0회여도 단측 95% 상한이 9.5%라 5%p 기준을 판정할 수 없기 때문). 실시간 B-00~B-07은 시드 30개로 실행했다.

- **지표 정의 차이 (3장 계획 vs 실제 `detection/evaluate.py`, 2026-12-24 추가)**:

| 지표 | 3장 계획 | 실제 구현 (`detection/evaluate.py`, `detection/README.md`) |
| --- | --- | --- |
| **탐지 지연** | 첫 경보 시각까지($t_{\text{first\_alarm}} - t_{\text{attack\_onset}}$) | `delay_min`은 경보의 원인이 된 1분 구간까지이고, 경보가 나간 시각까지는 `alert_delay_min`(`delay_min` + 구간 종료까지 1분 + 늦은 표본 대기 시간, #208)이다 |
| **안전 여유** | 6 °C 이상(`>=`) 도달 시각에서 첫 경보 시각을 뺌 | 실제 코드는 6.0 °C 초과(`>`, `g[m] > SAFE_LIMIT`) 비교를 쓴다. 첫 경보는 나간 시각(`alert_delay_min`) 기준이다 |
| **오경보율** | 정상 운전 구간 경보 수 ÷ 정상 운전 총 일수 | 첫 `det/est`의 분부터 마지막 분까지 이어진 구간(`evaluated`, 중간에 추정값이 빠진 분 포함)에서 공격 구간과 종료 뒤 60분(`AFTERMATH_MIN`)을 뺀 `normal` 분만 분모(`normal_days`)로 쓰고, 분자도 그 분에 시작된 경보만 센다(#208). 구간 밖 경보는 `false_alarms` 횟수에는 들어가고 하루당 비율에는 들어가지 않으며, `normal`이 없으면 `None`이다 |

---

## 5. #8 네트워크 실험 시나리오 표

이슈 #8(`network/`)의 4개 하위 폴더(`attacks/`, `impair/`, `overhead/`, `experiments/`)가 직접 참조하여 자동 실행기 및 YAML 시나리오를 구현할 수 있도록 실험 표를 정의한다.
**모든 실험은 격리망(`localhost` 또는 `10.42.0.0/24`)에서만 수행하며, `network/` 도구는 대역 외 대상을 거부하는 안전장치를 강제한다(`AGENTS.md` 2-6).**

### 5.1 EXP-A: 네트워크 공격 및 무결성 차단 실험 (`network/attacks/`)

| 시나리오 ID | 공격 분류 | 세부 방법 | 전송 모드 | 기대 `verdict` | 평가 지표 |
| --- | --- | --- | --- | --- | --- |
| `A-01` | `no_signature` / `no_tag`·`bad_json` (`malformed`) | **구현됨(#66)**: `no_signature`(빈 문자열 `tag=""` → `auth_fail`)<br>**구현됨(#92)**: `no_tag`(`tag` 필드 삭제 → `malformed`), `bad_json`(JSON 파싱 불가 → `malformed`), `non_ascii_tag`(비ASCII 태그 → `auth_fail`) | 1883 / 8883 | `auth_fail` (`no_signature`, `non_ascii_tag`) / `malformed` (`no_tag`, `bad_json`) | 차단율 (목표 100%) |
| `A-02` | `forged_signature` | 가짜 키로 서명한 봉투 주입 | 1883 / 8883 | `auth_fail` | 차단율 (목표 100%) |
| `A-03` | `id_spoof` | `pwr` 본문을 `env` 토픽으로 발행(ID·토픽 불일치) + `fr01-env` 계정으로 `pwr` 토픽 발행 시도(ACL 차단) | 1883 / 8883 | ACL 거부 / `id_mismatch` | ACL·수집기 이중 차단율 |
| `A-04` | `unknown_node` | 키 목록에 없는 노드 ID(`rogue`)로 서명 메시지 주입 | 1883 / 8883 | `unknown_node` | 차단율 (목표 100%) |
| `A-05` | `replay` | 가로챈 정상 `tele` 표본을 동일 `(boot, seq, ts)`로 그대로 재전송 (수집기 재시작 직후 케이스 포함) | 1883 / 8883 | `replay` | 차단율 (재시작 포함 100%) |
| `A-06` | `boot_rewind` | 재부팅 후 과거 `(boot, seq)` 프레임을 재전송 | 1883 / 8883 | `replay` | 차단율 (목표 100%) |
| `A-07` | `stale_replay` (`>3600 s`) / `late` 비교 | **규약 v1.2·v1.7**: `tele`는 **`ts`가 3,600초를 초과한 프레임 재전송**만 `stale`로 차단(구현됨: `stale_replay`). 30초~3,600초 지연된 신규 `tele`와 30초~24시간 지연된 `det/alarm`(v1.7)은 거부가 아니라 **`late`로 수락·저장**(`det/est`는 30초 초과 시 `stale` 그대로) | 1883 / 8883 | `stale` (`tele >3600 s`, `det/alarm >86400 s`, `det/est >30 s`) / `late` (`tele 30~3600 s`, `det/alarm 30~86400 s`, 수락) | `stale` 차단율(목표 100%) · `late` 비율 |
| `A-08` | `future_ts` (**구현됨, #92**) | **구현됨(#92)**: **시계가 틀어진 정상 노드 모사(키 필요, `--keys-file`)** — `ts = now + 10 s`, 큰 `boot`(`2^31 - 1`) 사용으로 `replay` 대신 신선도 검사 검증. *(참고: 1시간 넘게 뒤처진 `past_stale`도 #92에 함께 구현됨)* | 1883 / 8883 | `future` | 차단율 (목표 100%) |
| `A-09` | `mitm_tamper` (**미구현**) | `network/attacks/craft.py` 미구현(현재 도구는 키 없는 주입·재전송만 제공). 향후 격리망 VM/네트워크 네임스페이스에서 ARP 스푸핑·도청·변조 시연으로 별도 검토 | `plain` vs `hmac` vs `hmac_tls` | 평문 노출 / HMAC `auth_fail` / TLS 기밀성·무결성 차단 | 기밀성 노출 여부, 변조 차단율 |
| `A-10` | 정상 대조군 | NTP 동기화 상태에서 정상 `pwr`/`env` 트래픽 2,000건 이상 발행 | 1883 / 8883 | `ok` | 정상 오차단율 (목표 0%) |

### 5.2 EXP-B: 통신 손상(`tc netem`) × 물리 위변조 탐지·복원 실험 (`network/impair/`, `network/experiments/`)

> **확정 [D2, D3, D6 — 손상 대상·지연 경계·TCP 재전송 분리] (2026-12-20)**
> - **[D2 확정]** `env_only`(제어망만 손상)를 기본으로 하되, `B-07`로 `both`(`env`+`pwr` 동시 손상) 비교군을 **포함**한다.
> - **[D3 확정]** 극한 지연 경계(`B-06`: **실시간 마감 대기 최대 90 s**(이전 15 s; 다 오면 바로 마감, v1.5), `tele` 30 s~3,600 s `late` 중 마감 전 도착분 실시간 사용 / `>3,600 s` `stale` 경계)와 **#27 `late` 저장 비교(규약 v1.2, [PR #57](https://github.com/Jakpae/blood-fridge-testbed/pull/57) merge됨; 실시간 사용은 v1.5 [#154](https://github.com/Jakpae/blood-fridge-testbed/issues/154))**를 **포함**한다.
> - **[D6 확정]** MQTT QoS 1은 TCP 위에서 동작하므로 `tc netem loss 5~20%`가 패킷 영구 유실보다 **TCP 재전송 지연 및 연결 끊김**으로 주로 나타난다. 따라서 **① 실제 `tc netem` + MQTT QoS 1 종단 간 실험**과 **② 10초/1분 메시지 단위의 순수 결측 주입(`detection replay`, `B-09`)**을 **병행 보고**한다.
> - **손상 주입 방향 한계 (`#170`, `network/impair/netem.py`, `network/README.md`)**: `tc qdisc ... root netem`으로 건 손상은 송신 쪽 인터페이스에서 브로커로 나가는 **한 방향**에만 적용되므로 브로커에서 돌아오는 확인 응답(TCP ACK, PUBACK)은 손상되지 않는다. 또한 MQTT는 TCP 위에서 동작해 사라진 패킷이 재전송되므로, 결과는 유실이 아니라 지연으로 나타난다.

| 시나리오 ID | YAML 프로파일명(제안) | `tc netem` 조건 | 적용 채널 | 결합 공격 (`cps_attack`) | 주요 관측 지표 |
| --- | --- | --- | --- | --- | --- |
| `B-00` | `loss0_baseline.yaml` | 손실 0%, 지연 0 ms, 지터 0 ms | 없음 | `none`, `offset`, `multi`, `defrost_replay`, `compoff_replay` (확장: 7종+`missing`) | 기준 탐지율, TTD, 복원 MAE, FAR/day |
| `B-01` | `loss1.yaml` | `loss 1%` | `env_only` | `B-00`과 동일 | 손실 1% 영향 (H2a 검증) |
| `B-02` | `loss5.yaml` | `loss 5%` | `env_only` | `B-00`과 동일 | 손실 5% 영향 (H2a 검증) |
| `B-03` | `loss10.yaml` | `loss 10%` | `env_only` | `B-00`과 동일 | 손실 10% 영향 (H2b 검증) |
| `B-04` | `loss20.yaml` | `loss 20%` | `env_only` | `B-00`과 동일 | 손실 20% 극한 열화 (H2b 검증) |
| `B-05` | `delay_normal.yaml` | `delay 50ms 10ms` / `200ms 50ms` / `1000ms 200ms` (3단계) | `env_only` | `none`, `defrost_replay`, `compoff_replay` | 일반 지연·지터 하 TTD, `verdict` |
| `B-06` | `delay_freshness_edge.yaml` | `delay 5000ms 1000ms` / `20000ms 5000ms` / `35000ms 2000ms` (**확정 `[D3]`**) | `env_only` | `none`, `defrost_replay`, `compoff_replay` | **실시간 마감 대기(최대 90 s, 다 오면 바로 마감; 이전 15 s)** 초과 누락, **`late` 비율(`tele` `30 s~3600 s`, `det/alarm` `30 s~24시간`(v1.7) 지연 수용·저장; `tele` 마감 전 도착분은 실시간 탐지에도 사용, v1.5)**, `stale` 비율(`tele` `>3600 s` / `det/alarm` `>86400 s` / `det/est` `>30 s`), TTD·MAE 급변 구간. **`late` 저장(규약 v1.2, [PR #57](https://github.com/Jakpae/blood-fridge-testbed/pull/57) merge됨 / [이슈 #27](https://github.com/Jakpae/blood-fridge-testbed/issues/27)) 비교 및 `env_lost`(#154, v1.5) 관측 포함** — "저장 후 전달·대기 vs 신선도·탐지 지연" 트레이드오프 분석 |
| `B-07` | `loss_both_channels.yaml` | `loss 5%`, `10%`, `20%` (**확정 `[D2]`**) | `both` (`env`+`pwr`) | `none`, `defrost_replay`, `compoff_replay` | `env_only` 대비 `pwr` 분리 효과(H2c 검증) |
| `B-08` | `burst_loss_gilbert.yaml` | `loss gemodel 2% 20%` (버스트 손실, 선택) | `env_only` | `defrost_replay`, `compoff_replay` | 연속 결측(1~5분 단절) 시 `gap_thermal` 복원 오차 및 TTD |
| `B-09` | `offline_msg_drop.yaml` | 메시지 단위 순수 드롭 0, 1, 5, 10, 20% (`detection replay`, **확정 `[D6]`**) | `env_only` / `both` | 전체 7종 | TCP 재전송 효과를 제거한 순수 결측 민감도. *(#68의 0~20% 결과는 한 분 안 표본이 모두 같은 조건(`hold`)에서 나온 것이라 H2a의 근거로 쓰지 않는다. `intra=interp` 조건(#94, 보간 수정 #103 이후)으로 [PR #99](https://github.com/Jakpae/blood-fridge-testbed/pull/99)(`7b893a3`, 4종·120초 연속) 및 [PR #120](https://github.com/Jakpae/blood-fridge-testbed/pull/120)(`ad895bd`, 전체 7종·30/90/180틱 연속·`summary_by_kind.csv`)에서 재측정했다(5.2.1절).)* |

> **시간 모드 주의 (`docs/interfaces.md` 5장, `detection/README.md`)**:
> `B-05`/`B-06`처럼 `late`/`stale`(규약 v1.2 도입 `late`: `tele` 30~3,600 s, `>3600 s` `stale`; v1.7 `det/alarm`: 30 s~24시간 `late`, `>86,400 s` `stale`; `det/est`: `>30 s` `stale`)과 **실시간 마감 대기(최대 90 s, 다 오면 바로 마감; 마감 전 `late` 사용, v1.5)** 같은 벽시계 기반 동작을 검증하는 시나리오는 반드시 `--clock wall`, `speed=1` 실시간으로 수행한다. 반면 `B-09`(오프라인 재생)나 장시간 정상 오경보율 측정은 가속 모드(`--clock message`)를 활용해 실행 시간을 단축할 수 있으며, 두 모드의 결과를 혼용하지 않고 별도 표기한다.

#### 5.2.1 `B-09` 오프라인 순수 결측 재측정 결과 ([PR #99](https://github.com/Jakpae/blood-fridge-testbed/pull/99)·[PR #120](https://github.com/Jakpae/blood-fridge-testbed/pull/120), `intra=interp` #94·보간 수정 #103 이후)

- **실행 조건**: `main` `f306066` 위 `9ef90ca`([PR #103](https://github.com/Jakpae/blood-fridge-testbed/pull/103) `intra_minute_attacked()` 적용 확인), `VirtualFridge(intra="interp", noise=1)`, 시드 `2026~2055`(**공격 종류별 `n = 30`건**), 손실률 `0/1/5/10/20%`, 독립 vs `12틱(120초)` 연속 손실, `env_only`·`both`.
- **집계 원칙**: `offset`·`multi`(MAE 약 `0.07~0.09°C`)와 재생 계열 `defrost_replay`·`compoff_replay`(MAE 약 `0.56~0.86°C`)는 오차 분포가 두 무리로 갈린다. 4종을 합친 MAE·TTD 중앙값은 두 무리 사이의 빈틈에 놓여 한두 건만 바뀌어도 값이 튀므로 **여기서는 쓰지 않고 공격 종류별 결과와 표본 수(종류별 `30건`)만 보고한다**([Claude 리뷰](https://github.com/Jakpae/blood-fridge-testbed/pull/99#issuecomment-7905084000)).
- **탐지율과 오경보**: 20개 조건 모두 **공격 종류별 `30/30` 탐지, 오경보 `0건`**이었다. 표본 `30/30`의 95% 신뢰 하한은 약 `90%`(`0.05^(1/30)`)다.

**표 1. 양 채널(`both`) 20% 120초 연속 손실 vs 0% 대응 비교 (종류별 `n = 30`, [Claude 리뷰 표](https://github.com/Jakpae/blood-fridge-testbed/pull/99#issuecomment-7905084000))**

| 종류 | 탐지 (0% / 20% 연속) | MAE 중앙값 0% → 20% 연속 (°C) | 시드별 MAE 차이 중앙값 / 평균 (°C) | 시드별 TTD 차이 평균 (분) |
| --- | :---: | :---: | ---: | ---: |
| `offset` | 30/30 / 30/30 | 0.066 → 0.091 | +0.024 / +0.027 | +0.13 |
| `multi` | 30/30 / 30/30 | 0.085 → 0.085 | +0.002 / +0.011 | +0.13 |
| `defrost_replay` | 30/30 / 30/30 | 0.774 → 0.856 | +0.012 / +0.059 | +0.50 |
| `compoff_replay` | 30/30 / 30/30 | 0.562 → 0.579 | +0.003 / +0.038 | +0.80 |

**표 2. 무손실 및 20% 손실의 공격 종류별 요약 (각 행 `n = 30`, TTD·MAE는 중앙값, [PR #99 본문](https://github.com/Jakpae/blood-fridge-testbed/pull/99))**

| 종류 | 조건 | 탐지 건수 (`n=30`) | TTD 중앙값 (분) | 복원 MAE 중앙값 (°C) |
| --- | --- | :---: | ---: | ---: |
| `offset` | 0% | 30/30 | 0 | 0.0656 |
| `offset` | `env_only` 독립 | 30/30 | 0 | 0.0676 |
| `offset` | `env_only` 12틱(120초) 연속 | 30/30 | 0 | 0.0931 |
| `offset` | `both` 독립 | 30/30 | 0 | 0.0676 |
| `offset` | `both` 12틱(120초) 연속 | 30/30 | 0 | 0.0913 |
| `multi` | 0% | 30/30 | 0 | 0.0850 |
| `multi` | `env_only` 독립 | 30/30 | 0 | 0.0849 |
| `multi` | `env_only` 12틱(120초) 연속 | 30/30 | 0 | 0.0860 |
| `multi` | `both` 독립 | 30/30 | 0 | 0.0877 |
| `multi` | `both` 12틱(120초) 연속 | 30/30 | 0 | 0.0848 |
| `defrost_replay` | 0% | 30/30 | 12 | 0.7740 |
| `defrost_replay` | `env_only` 독립 | 30/30 | 12 | 0.7648 |
| `defrost_replay` | `env_only` 12틱(120초) 연속 | 30/30 | 12 | 0.8557 |
| `defrost_replay` | `both` 독립 | 30/30 | 12 | 0.7746 |
| `defrost_replay` | `both` 12틱(120초) 연속 | 30/30 | 12 | 0.8563 |
| `compoff_replay` | 0% | 30/30 | 16 | 0.5621 |
| `compoff_replay` | `env_only` 독립 | 30/30 | 16 | 0.5430 |
| `compoff_replay` | `env_only` 12틱(120초) 연속 | 30/30 | 17.5 | 0.5716 |
| `compoff_replay` | `both` 독립 | 30/30 | 16 | 0.5457 |
| `compoff_replay` | `both` 12틱(120초) 연속 | 30/30 | 17 | 0.5793 |

- **한계 및 범위**:
  - PR #99 표 1·2는 연속 손실 `12틱(120초)` 및 공격 4종만 다룬 결과다. **전체 7종(`spike`, `drift`, `defrost_freeze` 포함)**, **더 긴 연속 손실(`30/90/180틱`, 5/15/30분)**, 그리고 **1~5%·10% 구간의 종류별 TTD·MAE 및 시드별 차이(`summary_by_kind.csv`)**는 후속 [PR #120](https://github.com/Jakpae/blood-fridge-testbed/pull/120)(`ad895bd` merge됨)에 수록되어 있다.

**표 3. [PR #120](https://github.com/Jakpae/blood-fridge-testbed/pull/120) 20% 장기 연속 손실 탐지 건수 (`n = 30`, **수정 전 엔진(#125 이전) 기준**)**

> **수정 전 엔진(#125 이전) 기준 주의**: 아래 양 채널(`both`) 30·90·180틱 결과에는 **수정 전 엔진(#125 이전, `detection/`)이 전력 결측을 직전 값으로 채우는 동작**의 영향이 크게 반영돼 있다. [Claude #120 리뷰](https://github.com/Jakpae/blood-fridge-testbed/pull/120#issuecomment-7907218917)의 시드 2026(`offset`, 양 채널 1%·90틱) 추적에서 전력 결측 중 직전 대기 전력(30.9 W)을 유지하다가 실제 가동(327 W)과 어긋나 공격 전 190분에 `thermal` 오경보가 시작됐고, 공격 시작(240분)에도 경보가 유지돼 새 경보 미발생(미탐)으로 기록됐다. 엔진은 #125(`6ad1714`)로 수정됐고, 고친 엔진의 재측정 결과는 #8에 올라오면 별도 표로 추가한다(수정 전 수치는 섞지 않고 나란히 둔다).

| 공격 | 0% | 환경 30틱(5분) | 환경 90틱(15분) | 환경 180틱(30분) | 양쪽 30틱(5분) | 양쪽 90틱(15분) | 양쪽 180틱(30분) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `offset` | 30/30 | 30/30 | 30/30 | 30/30 | 28/30 | 20/30 | 21/30 |
| `multi` | 30/30 | 30/30 | 30/30 | 30/30 | 28/30 | 20/30 | 21/30 |
| `defrost_replay` | 30/30 | 30/30 | 30/30 | 30/30 | 29/30 | 22/30 | 22/30 |
| `compoff_replay` | 30/30 | 30/30 | 30/30 | 29/30 | 29/30 | 23/30 | 21/30 |
| `spike` *(실제 변조 27회)* | 27/30 | 26/30 | 27/30 | 25/30 | 26/30 | 24/30 | 21/30 |
| `drift` | 30/30 | 30/30 | 30/30 | 30/30 | 29/30 | 22/30 | 22/30 |
| `defrost_freeze` | 30/30 | 30/30 | 30/30 | 30/30 | 29/30 | 20/30 | 21/30 |
| **오경보 (시드 30개당, 7종 공통)** | **0** | **0** | **0** | **0** | **17** | **28** | **23** |

- **참고 (`spike`·`offset` 세부)**:
  - `spike`는 30개 시드 중 27개(2037·2044·2051 제외)에만 실제 변조가 있어 무손실에서도 `27/30`(실제 변조 기준 `27/27`), 환경 20%·90틱 `27/30`(`27/27`), 양쪽 20%·90틱 `24/30`(`24/27`), 양쪽 20%·180틱 `21/30`(변조 기준 `20/27`, 미변조 시드 2037에서 오경보성 탐지 포함)이다.
  - H2a 범위 한정 근거: **수정 전 엔진(#125 이전) 기준** `offset`·양 채널 **90틱(15분)** 연속 손실은 **1%**에서 `28/30`(오경보 7건), **5%**에서 `25/30`(오경보 11건)만 탐지됐다([PR #120 상세 표](https://github.com/Jakpae/blood-fridge-testbed/pull/120)).
- **공통 한계**:
  - 오프라인 순수 결측 실험으로 잡음 배율 1은 가정값이며, 도착 시각은 `ts + 10초`로 고정되어 `late`·`stale` 비율은 0이다. 실시간 `tc netem`·QoS 1 재전송·실물 환경은 검증하지 않았다.
  - *(PR #99는 커밋 `7b893a3`으로, PR #120은 커밋 `ad895bd`로 merge 완료된 기준 수치이다.)*

### 5.3 EXP-C: 보안 전송 오버헤드 측정 실험 (`network/overhead/`)

| 시나리오 ID | `sec_mode` | 포트 | 연결 패턴 | 측정 대상 노드 | 측정 항목 |
| --- | --- | --- | --- | --- | --- |
| `C-01` | `plain` | 1883 | `persistent` (1,000건 × 5회) | 에뮬레이터 + ESP32(#4) | 애플리케이션 페이로드 바이트, 와이어 바이트(pcap), 종단 간 지연(ms), ESP32 CPU·전력 |
| `C-02` | `hmac` | 1883 | `persistent` (1,000건 × 5회) | 에뮬레이터 + ESP32(#4) | `C-01` 대비 HMAC-SHA256 봉투 바이트·지연·CPU·전력 증가분 |
| `C-03` | `tls` | 8883 | `persistent` (1,000건 × 5회) | 에뮬레이터 + ESP32(#4) | TLS 레코드 오버헤드, 대칭 암호화 지연·CPU·전력 |
| `C-04` | `hmac_tls` | 8883 | `persistent` (1,000건 × 5회) | 에뮬레이터 + ESP32(#4) | 전체 보안 적용 시 총 오버헤드 |
| `C-05` | 4개 모드 전체 | 1883 / 8883 | `reconnect` (50회 재연결/모드) | 에뮬레이터 + ESP32(#4) | 연결 수립 시간(TCP + TLS 핸드셰이크 + CONNACK), 재연결 시 피크 전류·에너지(mJ) |
| `C-06` | 게이트웨이 탐지 부하 | — | 1대 vs 4대 vs 8대 동시 스트림 | PC + Raspberry Pi(가능 시) | 1분 구간 처리 시간(ms/min), CPU/RAM 점유율 — **PC 측정 완료([#231](https://github.com/Jakpae/blood-fridge-testbed/issues/231#issuecomment-8127177414), `#190` 엔진), Raspberry Pi는 남음** |

> ESP32 보안 전송 비용 측정 도구는 [`firmware/bench/`](../../firmware/bench/README.md)와 [`network/experiments/README.md`](../../network/experiments/README.md)의 "ESP32 실측 (#230)" 절에 준비되어 있으며 실제 보드 측정은 아직 없다.

### 5.4 EXP-D: 실물 테스트베드 검증 시나리오 — 1차 논문 범위 밖, 후속 확장 (`D1`)

> **확정 [D1·D8 — 후속 확장 범위 및 실물 안전 범위] (2026-12-20)**
> - **[D1 확정]** 본 절(EXP-D)은 **1차 논문 범위 밖의 후속 확장**으로 수행한다.
> - **[D8 확정]** 후속 실물 실험에 적용할 안전 범위는 **`env` 센서 위조 + 릴레이 압축기 차단(`comp_off`)까지 실물 수행**하고, **과열 위험이 있는 히터 강제 가동은 에뮬레이터 전용(또는 온도 컷오프 안전장치 필수)**으로 확정한다. *(근거: 실제 소형 냉장고에서 과열·화재 위험 없이 재현 가능한 공격 범위를 사전 제한하기 위함.)*

| 시나리오 ID | 단계 | 내용 | 검증 지표 |
| --- | --- | --- | --- |
| `D-01` | 실측 보정 | 실물 소형 냉장고 정상 운전 4~7일 수집(`data/raw/`) → `detection calibrate --csv` | 추정 열모델 계수($a, b, h$)의 물리적 타당성, 정상 예측 RMSE |
| `D-02` | `Te` 가상 센서 검증 | 냉매 압력(`P`) 대신 증발기 배관 표면 온도(`Te`, DS18B20) → `psat_r134a(Te)` 입력 성능 검증 | `VirtualTemp` 정상 MAE/RMSE, 압축기 전환점 정합성 |
| `D-03` | 실물 센서 위조 | `env` 노드에서 정상 서명된 `offset`, `drift`, `replay` 값 주입 | 실시간 탐지 여부, TTD, `sensors` 판별, 복원 MAE(독립 기준 온도계 대비) |
| `D-04` | 실물 냉각 정지 + 재생 | (안전 승인 시) 냉각 정지 + 과거 `env` 기록 재생 | 실제 온도 상승 추종 복원 MAE, 6°C 도달 전 경보 여부 |

---

## 6. 출력 데이터 스키마 및 `detection/evaluate.py` 필드 매핑 (#8 자동화 연계)

`network/experiments/`가 내보내는 결과 CSV의 권장 열 구성이다(`docs/interfaces.md` 7장 준수).

1. **`verdict_summary.csv` (EXP-A)**:
   `scenario_id, sec_mode, net_attack, trial, expected_code, actual_code, blocked, latency_ms`
2. **`impairment_episodes.csv` (EXP-B)**:
   `scenario_id, loss_pct, delay_ms, jitter_ms, impair_target, cps_attack, fridge_id, seed, detected, delay_min, cross_6c_min, margin_6c_min, false_alarms, aftermath_alarms, MAE_reported, MAE_restored, rmse_est, onset_err_min, sensors_true, sensors, stale_drops, late_ratio, msg_received_ratio`
3. **`overhead_metrics.csv` (EXP-C)**:
   `scenario_id, sec_mode, conn_pattern, node_type, trial, payload_bytes, wire_bytes, connect_ms, e2e_latency_ms, esp32_sign_us, esp32_power_mw, esp32_energy_mj`

### 6.1 실험 설계 지표 ↔ `detection/evaluate.py` 출력 필드 대응표

`python -m detection evaluate`(#25 평가 도구)가 반환하는 `episodes`·`summary` 필드와 본 실험 설계 지표의 1:1 대응은 다음과 같다.

| 실험 설계 지표 (3장) | `impairment_episodes.csv` 열 | `detection/evaluate.py` 출력 필드 | 비고 |
| --- | --- | --- | --- |
| 공격 유형 및 구간 길이 | `cps_attack` | `episodes[].attack`, `episodes[].start_min`, `episodes[].length_min`, `summary.minutes_evaluated` | `simulation/attacks.py` 이름, 구간 시작·길이(분) |
| 공격 탐지 여부 (TPR) | `detected` | `episodes[].detected`, `summary.detected` / `summary.attacks` | `delay_min is not None` |
| 탐지 지연 (TTD) | `delay_min` | `episodes[].delay_min`, `summary.delay_median_min` | 단위: 분 (구 `ttd_min`에서 정렬) |
| 6°C 도달 시각 · 여유 시간 | `cross_6c_min`, `margin_6c_min` | `episodes[].cross_6c_min`, `episodes[].margin_6c_min`, `summary.exceeded_6c`, `summary.alarm_before_6c` | 양수면 6°C 도달 전 경보 (`exceeded_6c`는 6°C 초과 에피소드 수) |
| 오경보 · 공격 종료 여파 | `false_alarms`, `aftermath_alarms` | `summary.false_alarms`, `summary.aftermath_alarms`, `summary.false_alarms_per_day` | 공격 종료 후 60분 내 경보는 `aftermath_alarms`로 분리 |
| 보고 온도 · 복원 온도 MAE | `MAE_reported`, `MAE_restored` | `episodes[].MAE_reported`, `episodes[].MAE_restored` | 공격 구간 내 경보 활성 분 기준 |
| 결측 구간 복원 MAE | *(에피소드/요약)* | `summary.missing_MAE` | `attack=="missing"` 구간 `T_rep` 결측 분 기준 |
| 조작 시작 추정 오차 | `onset_err_min` | `episodes[].onset_err_min` | 단위: 분 |
| 원인 센서 판별 | `sensors` | `episodes[].sensors` | `"T"`, `"T+P"`, `"?"` |
| 신선도 거부 / 지연 저장 | `stale_drops`, `late_ratio` | *(없음 — `network/experiments/`가 직접 계산)* | `network/experiments/live_loss.py`·`loss.py`가 `verify()` 판정 `codes`에서 `stale_drops`와 `late_ratio`를 직접 계산(가속 재생 `reports.py`는 `late_ratio=None`, SQLite `verdict` 집계는 `network/metrics.py`). `stale` 및 규약 v1.2([PR #57](https://github.com/Jakpae/blood-fridge-testbed/pull/57) merge됨) `late`(`30 s~3600 s` 지연 표본) 포함 |

---

## 7. 사람 검토·승인 기록 (`D1~D8` 결정 결과)

2026-12-20 레포 소유자 결정([이슈 #8 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8))을 반영한 결과이다. **D1~D6, D8은 확정**되어 이슈 #8(`network/`) 손실률별 실험(D2·D3·D4·D6 기준선) 및 논문 집필 기준으로 사용하며, **D7만 보류** 상태이다.

| 번호 | 항목 | 확정 내용 / 선택지 | 상태 |
| --- | --- | --- | --- |
| **D1** | 1차 논문에서 RQ4(실물 냉장고) 포함 범위 | **안 B 채택**: 1차 논문은 에뮬레이터 + ESP32 네트워크 실측 중심, 실물 냉장고(RQ4, EXP-D)는 후속 확장 | **확정 (2026-12-20)** |
| **D2** | `tc netem` 손상 적용 채널 | **권장안 채택**: `env_only` 기본 + `both`(`env`+`pwr`) 비교군 `B-07` 포함 | **확정 (2026-12-20)** |
| **D3** | 극한 지연(실시간 마감 대기 최대 90 s — 이전 15 s, `tele` 30 s~3,600 s `late` / `>3,600 s` `stale` 경계) 및 [#27](https://github.com/Jakpae/blood-fridge-testbed/issues/27)(`stale` vs `late`) 포함 여부 | **권장안 채택**: 극한 지연 `B-06` 포함 + #27 `late` 저장(규약 v1.2, [PR #57](https://github.com/Jakpae/blood-fridge-testbed/pull/57) merge됨; v1.5 [#154](https://github.com/Jakpae/blood-fridge-testbed/issues/154)에서 최대 90 s 대기·마감 전 `late` 실시간 사용) 비교 포함 | **확정 (2026-12-20)** |
| **D4** | EXP-B 반복 횟수(N) 및 냉장고 수 | **권장안 채택**: 조건당 30회 × 핵심 공격 4종(대응 시드) | **확정 (2026-12-20)** |
| **D5** | 통계 검정 기준 | **권장안 채택**: Friedman + Wilcoxon + Holm-Bonferroni($\alpha=0.05$), 10,000회 부트스트랩 95% CI *(→ 실제 계산과의 차이는 4.2절 "계획과 달라진 점" 참조)* | **확정 (2026-12-20)** |
| **D6** | TCP/MQTT QoS 1 손실 vs 순수 메시지 결측 분리 | **권장안 채택**: `tc netem` 실시간(QoS 1)과 `detection replay` 순수 드롭(`B-09`) 병행 보고 | **확정 (2026-12-20)** |
| **D7** | ESP32 전력 측정 장비 선정 | USB 전류계 / INA219 모듈 / Nordic PPK2 중 연구실 가용 장비 확인 후 결정 (#2 BOM·#4 펌웨어 연계) | **보류(장비 확인 중)** |
| **D8** | 실물 냉장고 공격 재현 안전 범위 | **권장안 채택**: `env` 센서 위조 + 릴레이 압축기 차단까지 실물 수행, 히터 강제 가동은 에뮬레이터 전용(또는 온도 컷오프 안전장치 필수). *(후속 EXP-D에 적용)* | **확정 (2026-12-20)** |
