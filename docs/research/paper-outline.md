# 논문 목차 초안 (`paper-outline.md`)

본 문서는 혈액 냉장고 센서 위변조 탐지·복원 실물 테스트베드 및 네트워크 실험 연구의 투고 후보 학술지·학회 3곳과 장별 핵심 주장을 정리한 초안이다.

> 참고 문서: [`literature.md`](literature.md), [`threat-model.md`](threat-model.md), [`experiment-design.md`](experiment-design.md), [`docs/interfaces.md`](../interfaces.md)

---

## 1. 가제 (Working Title)

- **국문 가제**: 대역 외 전력 계측과 경량 인증 MQTT 기반 혈액 냉장고 센서 위변조 실시간 탐지·복원 테스트베드 설계 및 네트워크 성능 평가
- **영문 가제**: *Out-of-Band Power-Assisted Real-Time Detection and Temperature Reconstruction of Stealthy Sensor Tampering in Blood Cold-Chain Refrigerators: Testbed Design and Network Evaluation*

---

## 2. 투고 후보 학술지 및 학회 (3곳, 국내 2곳 + 국제 1곳)

> **주의**: 각 학술지의 최신 Impact Factor, 심사 기간, 정확한 쪽수 제한 및 게재료(APC)는 투고 시점에 변동되므로 본 문서에서는 추정치를 적지 않았으며 `(미확인)`으로 표기한다. 투고 직전 공식 홈페이지에서 직접 확인한다.

| 후보 | 구분 | 공식 URL | 적합성 및 선정 근거 | 투고 전략 / 비고 |
| --- | --- | --- | --- | --- |
| **1. 한국통신학회논문지 (J-KICS)** | 국내 학술지 (KCI 등재) | [https://journal.kics.or.kr/](https://journal.kics.or.kr/)<br>(학회: [https://www.kics.or.kr](https://www.kics.or.kr)) | 정보통신공학 전공 핵심 학술지. IoT/네트워크 보안, MQTT·TLS/HMAC 오버헤드 측정(EXP-C), 패킷 손실·지연과 실시간 탐지 결합(EXP-B)의 통신공학 기여를 정면으로 부각하기에 가장 적합. | 한국통신학회 종합학술발표회(하계·추계·동계)에서 단편 논문 선행 발표 후 실물 검증을 보강해 논문지 확장 투고 권장. 최신 투고 규정·심사 기간은 투고 시점 확인 필요`(미확인)`. |
| **2. 한국정보보호학회논문지 (JKIISC)** | 국내 학술지 (KCI 등재) | [https://kiisc.or.kr/](https://kiisc.or.kr/) | 국내 정보보호 대표 학술지. ICS/OT 보안, CPS 센서 거짓 데이터 주입(FDI)·스텔스 재생 공격 탐지, 위협 모델(계측 채널 분리), HMAC+ACL 이중 방어(EXP-A) 등 보안 기여를 강조하기에 적합. | 정보보호학회 하계/동계학술대회(CISC-S/W) 선행 발표 후 논문지 투고 가능. 최신 투고 규정·심사 기간은 투고 시점 확인 필요`(미확인)`. |
| **3. IEEE Internet of Things Journal (IEEE IoTJ)** | 국제 학술지 (SCIE) | [https://ieee-iotj.org/](https://ieee-iotj.org/) | IoT 테스트베드(에뮬레이터 + ESP32 네트워크 실측), 경량 보안 프로토콜(MQTT/HMAC/TLS), 물리 기반 실시간 이상 탐지, 네트워크 손상(netem) 종단 간 분석이 모두 어우러진 융합 논문의 최상위 목표지. | **D1 안 B 확정(2026-12-20)**에 따라 1차 논문은 에뮬레이터 + ESP32 네트워크 실측 중심으로 구성하고, 후속 확장(실물 냉장고 EXP-D)까지 확보한 **2차 논문 또는 확장판**으로 투고 권장. 신속 오픈액세스 대안으로 **IEEE Access**([https://ieeeaccess.ieee.org/](https://ieeeaccess.ieee.org/)) 검토 가능. 최신 IF·페이지 제한·APC는 투고 시점 확인 필요`(미확인)`. |

---

## 3. 논문 목차 초안 및 장별 핵심 주장

### 초록 (Abstract)
- **핵심 주장**: 기존 혈액 냉장고 모니터링은 온도 센서를 신뢰하므로 제어기와 센서가 동시에 장악되는 위장 공격(히터 강제 가동 + 전날 기록 재생 등)에 무력하다. 본 논문은 제어망과 분리된 대역 외 전력 계측 채널, 1차 열물리-ML 하이브리드 실시간 스트리밍 탐지기, 그리고 HMAC-SHA256·TLS 기반 경량 보안 MQTT 파이프라인을 통합한 테스트베드(1차 논문은 에뮬레이터 + ESP32 노드 중심, D1 안 B)를 구축하고, EXP-A 거부 대상 12종(공격 10종 + 시계가 틀어진 노드 2종) 차단율 및 수용 대조군(`late_control`, `normal`) 통과율, 패킷 손실·지연(0~20%) 및 `late` 저장·90초 마감 대기(규약 v1.5)에 따른 탐지·복원 강건성, 보안 모드별 오버헤드를 정량 평가한다.

### 1장. 서론 (Introduction)
- **핵심 주장**:
  1. 2026년 냉장설비 원격 제어기(`Danfoss AK-SC/AK-SM`, `Copeland xweb`, `Dixell xweb`) 대상 연쇄 침해에 대한 CERT-FR 공식 경보([CERTFR-2026-ALE-012](https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/), 2026-10-12~2026-12-01)와, 피해 기관 보도로 확인된 프랑스 슈퍼마켓 원격 제상 사건([BleepingComputer-1](https://www.bleepingcomputer.com/news/security/cyberattack-shuts-down-refrigerators-at-french-supermarkets/)) 및 프랑스 혈액원(EFS) 냉장설비 공급업체 침해 경유 사건([BleepingComputer-2](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/), 원격 관리 경로로 추정)은 콜드체인 OT 설비가 현실적 공격 표적임을 입증했다. EFS 보도 사례([BleepingComputer-2](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/))에서는 기존 온도 경보가 정상 작동해 혈액제제 피해를 막았으나, 센서 값 위장까지 결합되면 기존 감시 체계가 무력화된다.
  2. 적혈구 보관(1~6°C)은 히터 강제 가동 시 약 15분, 냉각 정지 시 약 35분 만에 상한을 초과하므로, 단순 사후 감사(블록체인 로그 등)가 아닌 **실시간 탐지 및 실제 온도 복원**이 필수적이다.
  3. 본 연구의 4대 기여(Contributions, 1차 논문 D1 안 B 기준): ① 이종 채널 분리 기반 2계층 방어 아키텍처 및 공개 인터페이스 규약(`v1.6`, [`docs/interfaces.md`](../interfaces.md)), ② 배치 모델의 실시간 1분 스트리밍 포팅과 결측·외삽 강건성 검증, ③ 4종 보안 모드(평문/HMAC/TLS/HMAC+TLS) 및 EXP-A 무결성 검증(거부해야 할 12종: 공격 10종 + 시계가 틀어진 노드 2종, 받아들여야 할 대조군: `late_control`·`normal`; `A-09` 미구현), ④ 패킷 손실·지연(`tc netem` + 순수 드롭 `B-09`)·`late` 저장 및 90초 구간 마감 정책이 실시간 물리 탐지 지연과 온도 복원 오차에 미치는 종단 간 정량 분석. *(실물 냉장고 보정·공격 검증은 후속 확장으로 분리.)*

### 2장. 관련 연구 (Related Work)
- **핵심 주장**: 기존 연구는 ① 물리 기반 ICS 이상 탐지([Cárdenas et al., 2011](https://doi.org/10.1145/1966913.1966959); [Urbina et al., 2016](https://doi.org/10.1145/2976749.2978388); [Giraldo et al., 2018](https://doi.org/10.1145/3203245); [Chen et al., 2025](https://doi.org/10.1016/j.energy.2025.135369)), ② 전력 사이드채널·NILM([Hart, 1992](https://doi.org/10.1109/5.192069); [Clark et al., 2013](https://www.usenix.org/conference/healthtech13/workshop-program/presentation/Clark); [Xiao et al., 2017](https://doi.org/10.1631/FITEE.1601540); [Li et al., 2024](https://doi.org/10.1109/TIFS.2024.3451362)), ③ 콜드체인 모니터링 보안([Kim et al., 2020](https://doi.org/10.3390/app10093330); [Singh et al., 2020](https://doi.org/10.3390/s20143951)), ④ IoT MQTT/CoAP 보안 오버헤드([Katsikeas et al., 2017](https://doi.org/10.1109/ISCC.2017.8024687); [Seoane et al., 2021](https://doi.org/10.1016/j.comnet.2021.108338); [Dimov et al., 2022](https://doi.org/10.1109/NOMS54207.2022.9789806)), ⑤ 통신 손실·지연 하 상태 추정([Sinopoli et al., 2004](https://doi.org/10.1109/TAC.2004.834121); [Sargolzaei et al., 2020](https://doi.org/10.1109/TII.2019.2952067))이 각각 분절되어 있다. 열모델 기반 HVAC 공격 탐지([Chen et al., 2025](https://doi.org/10.1016/j.energy.2025.135369))나 전력 사이드채널 기반 물리 궤적 복원([Li et al., 2024](https://doi.org/10.1109/TIFS.2024.3451362)) 각각은 이미 존재하지만, **독립 전력 채널 + 기준 궤적 없는 실제 온도 복원 + 재생 공격·통신 손실/지연 평가**를 조합해 통합 검증한 콜드체인 연구는 부족하다 *(1차 논문 평가는 가상 냉장고 에뮬레이터 기준, D1 안 B)*.
- **수록 표**: Table 1 — 선행연구 5개 분야 비교표(대역 외 채널, 물리량 복원, 경량 인증 실측, 통신 손상 분석, 실물 테스트베드 유무).

### 3장. 시스템 아키텍처 및 위협 모델 (System Architecture & Threat Model)
- **핵심 주장**: 암호학적 인증(제1 방어선)은 전송 변조·재전송만 막고 센서 단 거짓 서명을 막지 못하며, 물리 기반 탐지(제2 방어선)는 **계측 채널(`pwr`)이 공격자로부터 격리된다는 가정(A1)** 하에서만 스텔스 위장 공격을 무력화할 수 있다. 두 계층의 책임 경계와 범위 밖 조건(A1 위반 포함)을 명시적으로 분리해야 현실적인 보안 보장이 성립한다.
- **세부 절**:
  - 3.1 테스트베드 전체 구조 (`pwr` 신뢰 채널, `env` 제어망 노드, 게이트웨이 TCB, `det` 탐지기)
  - 3.2 통신 규약 및 무결성 설계 (`bft/v1` 토픽, `{"body","tag"}` HMAC-SHA256 봉투, `(boot,seq)` 영속 카운터, `ts` 신선도, Dynamic Security ACL)
  - 3.3 공격자 모델(계층 1 네트워크 공격자 vs 계층 2 제어망·설비 장악 공격자) 및 핵심 가정·범위 밖 항목([`threat-model.md`](threat-model.md))
- **수록 그림/표**: Fig. 1 — 시스템 및 신뢰 경계 다이어그램 / Table 2 — 공격 표면 및 방어 계층 매핑표.

### 4장. 전력 기반 실시간 위변조 탐지 및 온도 복원 엔진 (Detection & Reconstruction Engine)
- **핵심 주장**: 순수 딥러닝(GRU)은 학습 분포 밖 과열 공격에서 외삽에 실패하지만, **앞뒤 두 분의 운전 상태를 반영한 1차 열물리식(Huber 회귀)을 뼈대로 두고 도메인 제한 ML 보정층·비지도 전력 GMM(`live_states()`)·주변 온도와 선형식을 결합한 가상 센서(`PlantVirtual`)·검벨 분포 기반 임계값을 결합한 스트리밍 CUSUM 엔진(PR #183, `d9a3471`)**은 미래 데이터 없이도 실시간(개발 PC에서 1분당 약 6~9 ms; Raspberry Pi는 미측정)으로 위장 공격을 탐지하고 실제 온도를 복원할 수 있다.
- **세부 절**:
  - 4.1 10초→UTC 1분 구간 집계(`binning.py`)와 `GRACE_MS=90s` 조기·지연 마감, `late` 수용, `Te → psat_r134a(Te)` 변환
  - 4.2 비지도 전력 상태 분류(3-성분 GMM + 돌입전력 필터링 + `live_states()`)
  - 4.3 앞뒤 2분 상태 기반 물리-ML 하이브리드 열모델(`PlantThermal`: $T_{k+1} = T_k + a(T_{a,k}-T_k) - b_0 u_k - b_1 u_{k+1} + h_0 d_k + h_1 d_{k+1} + g(\cdot)$), 주변 온도·선형 기저 가상 센서(`PlantVirtual`), 도메인 외삽 시 보정층 차단
  - 4.4 단측/양측 CUSUM, 임계값 규칙(최댓값×1.1, 검벨 1년 수준, 최소값), 압력·전력 결측 범위 판단 및 채널 두절 감시(`power_lost`/`env_lost`, 끝 조건 v1.6), 공격 시작 추정(`onset_ts`), 3중 정합성 기반 원인 판별(`T` vs `T+P`), 상황별 복원 온도(`reported`/`gap_thermal`/`virtual`/`thermal`)
  - 4.5 배치 기준선 대비 실시간 스트리밍의 구조적 차이(`live_states()`, 모델·임계값 개선, 결측 범위 판단, 원인 판별 창 변화, 상태 저장·복원 및 `ts` 발행 시각 규칙)
- **수록 그림/표**: Fig. 2 — 실시간 스트리밍 탐지·복원 파이프라인 / Table 3 — 배치 기준선 vs 실시간 스트리밍 구조적·정합성 비교표.

### 5장. 실험 환경 및 평가 결과 (Experimental Setup & Evaluation)
- **핵심 주장 (검증할 가설)**: 본 장에서는 ① EXP-A에서 거부해야 할 12종(공격 10종 + 시계가 틀어진 노드 2종)을 기대 판정 코드로 거부하고, 받아들여야 할 대조군(`late_control`, `normal`)을 각각 `late`·`ok`로 수용하는지(가설 H1), ② ESP32 및 게이트웨이 환경에서 보안 모드별 오버헤드가 운영 가능한 범위인지(가설 H3), ③ 패킷 손실 1~5% 구간에서 탐지·복원 성능 저하가 비열등 한계 이내인지, 그리고 `pwr` 채널 분리가 고손실 구간(10~20%)에서 복원 오차 급증을 억제하는지(가설 H2)를 정량 검증한다. *(진행 현황: EXP-A, EXP-C 루프백, EXP-B 및 `#174`·PR `#183`(`d9a3471`) 엔진 개선 초안이 [`paper-draft.md`](paper-draft.md) 5장에 반영됨. H2a는 `#183` 기준 53 충족·3 보류·0 악화로 가설 전체가 확인되지 않았고, EXP-C의 ESP32 측정(`D7`) 및 EXP-D는 미수행/후속 확장임.)*
- **세부 절**:
  - 5.1 테스트베드 구현 환경(에뮬레이터·ESP32 노드·Mosquitto/InfluxDB/Chrony 게이트웨이·`tc netem` 격리망; 하드웨어 BOM은 실물 확장 설계 참조)
  - 5.2 [EXP-A] 무결성 판정(`verdict`) 반복 검증(RQ1 검증, [PR #163](https://github.com/Jakpae/blood-fridge-testbed/pull/163)): 거부해야 할 12종 — 공격 10종(`no_signature`, `no_tag`, `bad_json`, `non_ascii_tag`, `forged_signature`, `id_spoof`, `unknown_node`, `replay`, `boot_rewind`, `stale_replay`)과 시계가 틀어진 노드 2종(`future_ts`, `past_stale`) — 및 받아들여야 할 대조군 2종(`late_control` 기대 `late`, `normal` 기대 `ok`). *(※ `A-09` `mitm_tamper`는 미구현으로 이번 실험에서 제외하고 별도 항목으로 명시하며, 익명 임시 브로커를 쓴 EXP-A에서 측정하지 않은 ACL·`clientid` 차단 및 TLS 경로는 별도 검증으로 구분한다.)*
  - 5.3 [EXP-B] 패킷 손실(0~20%)·극한 지연(`B-06`)·`late` 저장 및 최대 90초 대기 마감(규약 v1.5)·지터가 탐지율·TTD·6°C 안전 여유·복원 MAE에 미치는 영향, `env_only` vs `both`(`B-07`) 채널 분리 효과, 순수 드롭(`B-09`) 병행 비교(RQ2 검증, D2·D3·D4·D5·D6 확정)
  - 5.4 [EXP-C] 보안 전송 모드 4종(`plain`/`hmac`/`tls`/`hmac_tls`)의 바이트·지연·연결 수립·ESP32 CPU/전력·게이트웨이 처리시간 트레이드오프(RQ3 검증; 전력 계측 장비 D7 보류)
- **수록 그림/표 (1차 논문)**:
  - Table 4 — 네트워크 공격별 `verdict` 차단 결과
  - Fig. 3 — 패킷 손실률(0~20%)에 따른 탐지 지연(TTD) 및 복원 MAE 변화 곡선(`env_only` vs `both`, 부트스트랩 95% CI)
  - Fig. 4 — 네트워크 지연 증가에 따른 `stale` 거부율·`late` 비율(`30 s~3600 s`) 및 탐지 지연 변화
  - Fig. 5 / Table 5 — 4종 보안 모드별 바이트·지연·핸드셰이크 시간·ESP32 전력 비교

### 후속 확장 (2차 논문 또는 확장판 — D1 안 B 확정, 2026-12-20)
- **5.5 [EXP-D] 실물 소형 냉장고 보정 및 위변조 탐지·복원 실증 (RQ4 검증, 1차 논문 범위 밖)**: `D8` 안전 범위(`env` 센서 위조 + 릴레이 압축기 차단까지 실물 수행, 히터 강제 가동은 에뮬레이터 전용 또는 온도 컷오프 안전장치 필수) 아래에서 수행.
- **Fig. 6** — 실물 냉장고 위장 공격 탐지 및 온도 복원 시계열 예시.

### 6장. 논의 및 한계 (Discussion & Limitations)
- **핵심 주장**: 제안 기법은 기존 설비 비개조·저비용 배치 가능성이 있으나, ① 테스트베드의 논리적 분리만으로는 가정 A1을 완전히 보장할 수 없으므로 실운영에서 물리적 망분리와 운영 절차가 필요하며, ② 보안·실시간성 균형은 암호 비용(5.2절)보다 신선도 창·`90 s` 마감 대기(5.4절)·두절 경보·전력 채널 표적 차단 공격 사이에서 크게 나타나고, ③ 문 열림·과냉·고장/공격 혼동·인버터 압축기·단일 가상 냉장고 한계와 새 엔진(`#183`)의 `drift` 손실 민감도 및 남은 `switch` 오경보 조정 과제를 투명하게 다뤄야 한다. *([`paper-draft.md`](paper-draft.md) 6장 초안 반영; 초록·7장은 ESP32 실측 이후 작성.)*
- **세부 절**:
  - 6.1 계측 채널 분리의 실제 적용 (MVP 논리적 분리 보장/미보장, 실운영 물리적 분리, 재시작·수동 해제 등 운영 절차)
  - 6.2 보안과 실시간성의 주고받기 (`서명+TLS` 비용(5.2절), 신선도 창·`90 s` 마감 대기(5.4절)·`bin_ts`, `power_lost`/`env_lost` 두절 경보·끝 조건 v1.6, 전력 채널 표적 차단 공격의 효과)
  - 6.3 모델의 한계와 확장 (문 열림·과냉 방향·도어 리드 스위치, 냉매 누설 등 고장-공격 혼동, 인버터 압축기 연속 전력 모델, 단일 가상 냉장고·동일 시뮬레이션 학습/평가, 손실에 민감해진 `drift`와 남은 `switch` 오경보)

### 7장. 결론 및 향후 연구 (Conclusion & Future Work)
- **핵심 주장**: 제어망 침해를 전제로 한 혈액 콜드체인 보안에서 "전송 무결성(HMAC/TLS)"과 "대역 외 전력 기반 물리 역산"의 결합은 실용적이고 정량 검증된 심층 방어 해법이다. 향후 다중 냉장고 병원 현장 실증(인허가·안전 기준 준수 하), 인버터 냉장고용 연속 부하 열모델, 냉매 누설 고장-공격 자동 분류로 연구를 확장한다.

---

## 4. 단계별 집필 마일스톤 (프로젝트 일정 연계)

| 단계 | 선행 이슈 완료 | 논문 작업 |
| --- | --- | --- |
| **1단계 (현재, M1)** | #1, #2, #3, #5, #6, #9 | 2장(선행연구)·3장(위협 모델)·5.1절(실험 설계) 확정(D1~D6·D8 확정, D7 보류) |
| **2단계 (M3, 1차 논문)** | #4, #8 | EXP-A/B/C 데이터 수집 및 통계 검정 완료(에뮬레이터 + ESP32 네트워크 실측, D1 안 B) → **국내 학술대회(KICS 또는 CISC) 단편 논문 또는 1차 논문 투고** |

**후속 확장 (2차 논문 또는 확장판 — D1 안 B 확정)**

| 단계 | 선행 조건 | 논문 작업 |
| --- | --- | --- |
| **3단계 (실물 통합)** | 실물 냉장고 보정(`data/`), D8 안전 범위 준수 | EXP-D 실측 데이터 및 Fig. 6 반영 → **국내 학술지(J-KICS 또는 JKIISC) 또는 국제지(IEEE IoTJ) 확장판·2차 논문 투고** |
