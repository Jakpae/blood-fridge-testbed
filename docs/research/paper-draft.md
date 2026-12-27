# 논문 초안 (초록, 1~7장): 서론, 관련 연구, 시스템 아키텍처, 탐지 엔진, 실험 결과, 논의 및 결론 (`paper-draft.md`)

- **국문 가제**: 대역 외 전력 계측과 경량 인증 MQTT 기반 혈액 냉장고 센서 위변조 실시간 탐지·복원 테스트베드 설계 및 네트워크 성능 평가
- **영문 가제**: *Out-of-Band Power-Assisted Real-Time Detection and Temperature Reconstruction of Stealthy Sensor Tampering in Blood Cold-Chain Refrigerators: Testbed Design and Network Evaluation*
- **작성 범위 및 상태**: 국·영문 초록, 1장(서론), 2장(관련 연구), 3장(시스템 아키텍처 및 위협 모델), 4장(전력 기반 실시간 위변조 탐지 및 온도 복원 엔진), 5장(실험 결과 — 가상 냉장고 8대 시험과 C-06 PC 측정 포함), 6장(논의 및 한계), 7장(결론 및 향후 연구) 및 참고문헌 초안 완성 *(에뮬레이터 및 PC·M1 측정 기준. **실제 ESP32와 실물 냉장고 측정은 아직 없다.**)* — [`paper-outline.md`](paper-outline.md) 목차, [`experiment-design.md`](experiment-design.md) 연구 질문(1차 논문 RQ1~RQ3; RQ4는 D1 안 B 결정에 따라 후속 확장), [`literature.md`](literature.md) 검증 문헌, [`docs/interfaces.md`](../interfaces.md)(v1.7), [`threat-model.md`](threat-model.md), `detection/`(PR #183 `d9a3471`, 두절 중 제상 오경보 수정 PR #193 `1e5d1c3`) 및 `simulation/` 기준선 참조
- **집필 원칙**: 3~4장의 수식·임계값·규약 파라미터에는 근거 파일 경로와 행 번호를 표기하며(4장의 `detection/engine.py`·`detection/calibrate.py` 행 번호는 PR #193 `1e5d1c3` 기준, 그 외 `detection/` 파일은 `d9a3471` 이후 변경 없음), 5장의 모든 수치는 [이슈 #177](https://github.com/Jakpae/blood-fridge-testbed/issues/177), [이슈 #184](https://github.com/Jakpae/blood-fridge-testbed/issues/184), [이슈 #194](https://github.com/Jakpae/blood-fridge-testbed/issues/194), [이슈 #198](https://github.com/Jakpae/blood-fridge-testbed/issues/198), [이슈 #137](https://github.com/Jakpae/blood-fridge-testbed/issues/137), [이슈 #231](https://github.com/Jakpae/blood-fridge-testbed/issues/231) 지정 출처([#173 원인 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/173#issuecomment-7950715994), [PR #183](https://github.com/Jakpae/blood-fridge-testbed/pull/183), [#8 새 엔진 재평가 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7959119880), [#173 `switch` 분석 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/173#issuecomment-7959194897), [PR #193](https://github.com/Jakpae/blood-fridge-testbed/pull/193), [#8 B-09 `#190` 재측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7985841552), [PR #197](https://github.com/Jakpae/blood-fridge-testbed/pull/197), [#137 8대 계획 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/137#issuecomment-8126294589), [#137 8대 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/137#issuecomment-8127176990), [#231 C-06 PC 측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/231#issuecomment-8127177414), `detection/README.md`)에서만 가져와 출처 링크를 병기한다. **5.3~5.5절은 [#174](https://github.com/Jakpae/blood-fridge-testbed/pull/174) 수정 전 엔진, 5.6절의 "고친 뒤" 60일 값은 `#174`(`main` `94cdfce`) 실시간 엔진, 5.7절의 표 13~15와 표 14의 B-09·실시간 재채점·정상 1,000일은 PR #183(`d9a3471`; B-09·실시간 재채점은 커밋 `78a271f`) 엔진 결과, 5.7절의 표 16~20(두절 중 제상 수정 및 B-09 `#190` 재측정)과 5.8절(가상 냉장고 8대, `main` `98598bf`)·5.9절(C-06 PC 측정)은 `#190`(PR #193 `1e5d1c3`; B-09 재측정은 `main` `bc97287`) 엔진 결과**로 분리하며, 같은 시드·같은 조건에서 엔진만 다름이 확실한 표(표 11·12, 표 13, 표 14, 표 16, 표 17, 표 18~20) 말고는 서로 다른 엔진의 결과를 한 표에 섞지 않는다(5.6절의 1,000일 값은 배치 계산 결과로 별도 구분하고, 표 14·실시간 재채점의 "이전"은 `#174` 수정 전 엔진이므로 표 13의 "이전"=`#174` 엔진, 표 16~20의 "이전"=`#183` 엔진과 구분한다. **표 14의 `#183` B-09 값은 그대로 두고 `#190` 재측정 결과는 표 18~20에 따로 적으며, 저장한 실시간 기록 1,645회 재채점은 `#190` 엔진으로도 결과가 `#183`과 모두 같았고(전력이 빠진 분이 없는 기록), 정상 1,000일 결과는 `#190` 엔진으로 다시 재지 않았다.** 전력이 빠지지 않은 기록의 탐지·지연·오경보·복원 오차는 `#183`과 `#190`이 같다). 6장(논의 및 한계)은 새 실험 수치를 만들지 않고 5장 및 `detection/README.md`(PR #193, `1e5d1c3`), `docs/interfaces.md`(v1.7), [`threat-model.md`](threat-model.md)의 근거만 인용한다.

---

## 초록 (Abstract)

기존 혈액 냉장고 모니터링은 온도 센서 보고값을 신뢰하므로, 제어기와 센서가 동시에 장악되어 제상 히터를 강제 가동하거나 압축기를 끄면서 정상 온도 기록을 재생하는 위장 공격에 취약하다. 본 논문은 제어망(`env`)과 분리된 대역 외 전력·외기 온도 계측 채널(`pwr`), 앞뒤 두 분의 운전 상태를 반영한 1차 열물리-기계학습 하이브리드 실시간 스트리밍 탐지·복원 엔진, 그리고 HMAC-SHA256 서명 봉투·TLS·ACL·단조 카운터 기반 경량 보안 MQTT 파이프라인을 통합한 테스트베드를 설계하고 에뮬레이터 및 PC 환경에서 평가한다. 아래 수치는 모두 `#190` 탐지 엔진으로 **가상 냉장고에서 학습과 평가를 같은 시뮬레이션으로 수행한 결과**이며, 실제 ESP32와 실물 냉장고 측정은 아직 수행하지 않았다. 가상 냉장고 8대(물리식 형태는 같고 단열·냉각·히터·전력 계수만 다름, 같은 시드 재사용으로 합계는 독립 시행이 아님)에 대한 탐색적 시험에서 공격 7종 × 시드 30회(냉장고당 210회)는 손실 없을 때 8대 모두 207/210을 탐지했고(미탐은 변조가 일어나지 않은 `spike` 3개 시드; 평균 지연 9.3~11.1분, 경보 중 평균 복원 오차 0.11~0.15 °C), 두 채널이 2분씩 20% 끊기면 8대 모두 206/210(평균 지연 11.7~13.8분), 30분씩 20% 끊기면 7대는 202/210·가장 나쁜 `fr02`는 200/210(평균 지연 15.4~20.6분)을 탐지했다. 같은 8대의 정상 운전 합계 960일(냉장고당 120일)에서 위변조 오경보는 6건(냉장고별 0~2건, 합계 0.006건/일, 독립 가정 단측 95% 상한 0.012건/일)이었다. 기준 가상 냉장고 1대의 오프라인 순수 드롭(B-09)에서는 가설 H2a 범위(손실 1·5%, 독립 및 2분 이하 연속) 56개 비교 중 충족 53·보류 3·악화 0으로 대부분 유지됐지만 전체가 확인된 것은 아니었고, 두 채널 손실 정상 회차 오경보는 2/1,200회였다. 또한 전력 두절 중 숨은 제상 처리로 이전 `#183` 엔진 대비 제상과 겹친 오경보는 113/136에서 2/136으로, 무작위 시각 두절 오경보는 33/240에서 3/240으로 줄었으나 전력을 완전히 막은 공격에서는 재생 공격 탐지 감소(20/40 → 15/40)와 `drift` 지연 증가(중앙값 44.0 → 51.0분)가 뒤따랐다. 결정적 무결성 검증 함수 시험에서는 지정된 거부 대상과 정상·지연 대조군을 모두 기대 판정대로 처리했다.

Existing blood-fridge monitoring trusts reported temperature readings, leaving it vulnerable to stealthy attacks in which a compromised controller forces defrost heating or stops cooling while replaying normal temperature logs. This paper presents a testbed that integrates an out-of-band power and ambient-temperature channel (`pwr`) separated from the control network (`env`), a real-time streaming detector and temperature reconstructor combining a two-minute-state first-order thermal model with domain-gated machine learning residuals, and a lightweight authenticated MQTT pipeline based on HMAC-SHA256 envelopes, TLS, broker ACLs, and persistent monotonic counters. All quantitative results below are from the `#190` detection engine evaluated on **virtual refrigerators whose training and evaluation data come from the same simulation**; real ESP32 and physical refrigerator measurements have not yet been performed. In an exploratory test across eight virtual refrigerators (identical physical equation form with different insulation, cooling, heater, and power parameters; shared seeds across units mean totals are not independent trials), all eight detected 207/210 episodes (7 attacks × 30 seeds per unit; all misses were `spike` seeds without actual tampering; mean delay 9.3–11.1 min; mean alarm-period reconstruction error 0.11–0.15 °C) under no loss, 206/210 (mean delay 11.7–13.8 min) under 20% 2-minute paired-channel loss, and 202/210 for seven units and 200/210 for the worst unit `fr02` (mean delay 15.4–20.6 min) under 20% 30-minute paired-channel loss. Across 960 normal-operation days (120 days per unit), six tampering false alarms occurred (0–2 per unit; 0.006/day overall, one-sided 95% upper bound 0.012/day assuming independence). In offline message-drop evaluation (B-09) on the single reference virtual refrigerator, 53 of 56 comparisons in the H2a scope (1% and 5% loss, independent or up to 2-minute bursts) passed non-inferiority, 3 were inconclusive, and 0 worsened—so H2a was largely supported but not fully confirmed—with 2/1,200 normal paired-loss runs raising false alarms. Handling hidden defrost during power outages reduced defrost-overlapping false alarms from 113/136 to 2/136 and random-start outage false alarms from 33/240 to 3/240 relative to the prior `#183` engine, at the cost of fewer replay detections (20/40 to 15/40) and longer median `drift` delay (44.0 to 51.0 min) under complete power blocking. Deterministic verification-function tests also produced the expected verdict for every tested rejection case and control sample.

---

## 1. 서론 (Introduction)

### 1.1 연구 배경 및 동기

수혈용 적혈구 제제를 비롯한 혈액제제는 채혈·보관·불출 전 과정에서 규정된 냉장 온도 범위(미국 FDA 기준 1~6 °C [[29](https://www.law.cornell.edu/cfr/text/21/640.11)], 유럽·네덜란드 기준 2~6 °C [[14](https://doi.org/10.2196/medinform.9510)])를 엄격히 유지해야 하는 생명안전 자산이다. 보관 온도가 상한을 초과하면 세균 증식 위험이 커져 규정 이탈 제제(예: 유럽 기준 10 °C 초과 적혈구 제제)는 다시 보관(재출고)할 수 없고, 24시간 안에 수혈하지 않으면 폐기해야 하며 [[14](https://doi.org/10.2196/medinform.9510)], 온도 이탈 사실을 인지하지 못한 채 수혈이 이루어질 경우 환자 안전에 심각한 위협이 된다. *(참고: [13]은 유료 학술지 원문 미열람으로 본문 온도 범위의 직접 근거에서 제외하고, 아래 2.3절에서 온도 추적 센서 개발 사례로만 인용한다.)* 이에 따라 병원 혈액은행과 혈액원은 자동 디지털 온도 로거와 네트워크 기반 중앙 감시·경보 체계를 도입하여 냉장 설비의 내부 온도를 상시 추적하고 있다 [[14](https://doi.org/10.2196/medinform.9510)].

그러나 최근 산업·상업용 냉장 설비의 원격 유지보수 인터페이스가 네트워크에 연결되면서, 콜드체인 운영기술(Operational Technology, OT) 설비 자체가 실제 사이버 공격의 표적이 되고 있다. 2026년 프랑스 국가사이버보안청 산하 침해대응센터(CERT-FR)는 인터넷에 노출된 냉장설비 원격 제어기(`Danfoss série AK-SC`, `Danfoss série AK-SM`, `Copeland xweb`, `Dixell xweb`)를 겨냥한 다수의 침해 사고에 대해 공식 보안 경보(`CERTFR-2026-ALE-012`, 2026-10-12 최초 발행, 2026-12-01 종료)를 발령하고, 공인 IP 노출 제거와 함께 설비 설정 전체—특히 제상 일정(*"Vérifier l’intégralité de la configuration, notamment les plages de dégivrage."*)—을 점검할 것을 권고하였다 [[17](https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/)]. 해당 공식 경보는 특정 피해 기관명을 명시하지 않은 제어기 침해 전반에 대한 기술 경보이나, 같은 시기 보도를 통해 구체적인 피해 사례가 확인되었다. 2026년 10월에는 프랑스 내 다수 슈퍼마켓 체인(현지 매체 인용 250~350개 매장)에서 냉장 제어기가 야간에 원격 조작되어 자동 제상 기능이 강제 가동되면서 대량의 냉장·냉동 식품 손실이 발생하였다 [[18](https://www.bleepingcomputer.com/news/security/cyberattack-shuts-down-refrigerators-at-french-supermarkets/)]. 이어 2026년 11월 2일에는 프랑스 혈액원(Établissement français du sang, EFS)의 3개 보관 시설이 냉장설비 공급업체를 겨냥한 사이버 공격(원격 관리 경로를 통한 침해로 추정)의 여파로 고내 온도와 제상 임계값이 비정상적으로 높게 변경되는 사고를 겪었다 [[19](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)].

EFS 보도 사례 [[19](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)]가 혈액 콜드체인 보안 연구에 시사하는 바는 매우 크다. 해당 사건에서는 공격자가 냉장 제어 설정만 변경하고 온도 감시 데이터 자체는 위장하지 않았기 때문에, EFS의 기존 온도 모니터링·경보 시스템이 온도 상승을 즉시 감지하여 현장 인력이 혈액·혈장 제제를 다른 냉장 시설로 긴급 이송함으로써 혈액 손실 없이 대응할 수 있었다 [[19](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)]. 반대로 공격자가 동일한 설비 제어 또는 공급업체 관리 경로를 장악한 상태에서 제상 히터를 강제 가동하거나 압축기를 정지시키는 동시에, 모니터링 채널로 보고되는 온도 센서 값까지 정상 보관 범위로 조작하거나 전날의 정상 운전 기록을 그대로 재생(replay)한다면 기존 임계값 기반 경보 체계는 완전히 무력화된다.

### 1.2 문제 정의

혈액 냉장고 환경에서 이러한 사이버-물리 복합 위장(stealthy cyber-physical) 공격을 방어하고 보관 혈액의 안전을 보장하기 위해서는 기존 접근법이 해결하지 못한 세 가지 근본 문제를 동시에 다루어야 한다.

첫째, **암호학적 전송 보호만으로는 센서·제어기 단의 거짓 데이터 생성을 막을 수 없다.** 전송 계층 보안(TLS)이나 메시지 인증 코드(HMAC), 나아가 수집된 데이터를 블록체인 분산 원장에 기록하는 기법 [[15](https://doi.org/10.3390/app10093330), [16](https://doi.org/10.3390/s20143951)]은 네트워크 전송 구간의 제3자 패킷 변조와 사후 로그 조작을 차단하는 데는 유효하다. 그러나 센서 노드나 설비 제어기 자체가 침해되어 처음부터 거짓 온도 값을 유효한 암호 키로 서명해 발행하는 경우('오라클 문제')에는 모든 암호학적 무결성 검사를 정상 통과하게 된다.

둘째, **동일 제어망 내부의 신호만으로는 다중 센서 일관 위조와 재생 공격을 비침습적으로 식별하고 실제 온도를 복원하기 어렵다.** 공격자가 시스템의 물리적 상관관계를 파악해 표시 온도와 냉매 압력(또는 증발기 배관 온도)을 열역학적으로 모순 없이 함께 조작하거나 [[1](https://doi.org/10.1145/1952982.1952995)], 과거 정상 구간의 다변수 시계열을 통째로 재생하면 [[5](https://doi.org/10.1109/ALLERTON.2009.5394956)] 단일 도메인 내 잔차 검사는 이를 정상 운전과 구분하지 못한다. 제어망(BAS) 온도·유량 데이터를 물리 열모델과 결합한 최근 냉방 설비 보안 연구 [[31](https://doi.org/10.1016/j.energy.2025.135369)]도 독립 전력 채널이나 일관 위조·재생 공격, 실제 온도 복원까지는 다루지 않았다. 제어 입력에 임의의 인증 교란을 주입하는 능동적 물리 워터마킹 [[5](https://doi.org/10.1109/ALLERTON.2009.5394956)] 역시 인허가와 온도 안정성이 엄격히 요구되는 의료·혈액 냉장 설비의 본체 제어기를 개조해야 하므로 현장 적용이 어렵다. 더욱이 혈액 보관 현장에서는 단순히 "이상이 발생했다"는 경보를 내는 것만으로는 충분하지 않으며, 보고 온도가 오염된 동안 **실제 고내 온도가 상한(6 °C)에 얼마나 근접했는지 기준 궤적 없이 실시간으로 역산·복원**해 주어야 혈액 이송과 폐기 여부를 적시에 결정할 수 있다.

셋째, **경량 보안 통신 프로토콜과 실제 네트워크 손상(패킷 손실·지연)이 실시간 물리 기반 탐지·복원 성능에 미치는 종단 간(end-to-end) 상호작용이 규명되어 있지 않다.** 자원 제약 마이크로컨트롤러(ESP32 등) 기반 현장 노드에서 TLS와 애플리케이션 계층 서명 봉투를 적용할 때 발생하는 바이트·지연·재연결·전력 비용 [[20](https://doi.org/10.1109/ISCC.2017.8024687), [23](https://doi.org/10.1016/j.comnet.2021.108338), [24](https://doi.org/10.1109/NOMS54207.2022.9789806)]과, 무선·격리망의 패킷 손실 및 전송 지연이 수신 측 시각 신선도 검사(`stale` 차단)·구간 집계 대기 시간(`grace`)·누적합(CUSUM) 탐지 지연·개루프 열모델 온도 복원 오차로 어떻게 전파되는지를 하나의 실시간 파이프라인에서 통합 검증해야 실용적인 보안 설계 기준을 도출할 수 있다.

### 1.3 연구 질문 (Research Questions)

본 연구는 제어망과 분리된 대역 외(out-of-band) 전력·외기 온도 계측 채널을 물리적 신뢰 앵커(root of trust)로 삼고, 경량 인증 MQTT 프로토콜과 열물리-기계학습 하이브리드 실시간 스트리밍 탐지·복원 엔진을 결합한 테스트베드를 설계하여 1차 논문에서 다음 세 가지 연구 질문(RQ1~RQ3, [`experiment-design.md`](experiment-design.md) 1장)에 답하고자 한다.

- **RQ1 (전송 무결성 및 네트워크 공격 차단)**: 역할 분리 MQTT 브로커 접근 제어(ACL), TLS 암호화, 노드별 사전 공유 키 기반 HMAC-SHA256 서명 봉투, 영속 단조 카운터(`(boot, seq)`), 그리고 시각 신선도(`ts`) 검사를 결합한 전송 보안 계층은 제어망 네트워크 공격(미서명·위조 서명·노드 ID 사칭·단순 재전송·부팅 카운터 되감기·지연 재전송 등)을 정상 트래픽 오차단 없이 규약된 실패 코드로 정확히 차단할 수 있는가?
- **RQ2 (통신 손실·지연과 실시간 물리 탐지·복원 강건성)**: 네트워크 패킷 손실, 전송 지연 및 지터가 10초 주기 발행·1분 구간 집계 기반의 실시간 스트리밍 탐지 엔진의 탐지율, 탐지 지연, 실제 온도 복원 오차 및 오경보율에 어떤 영향을 미치며, 전력 계측 채널을 손상 없는 독립 경로로 분리하는 구조는 양 채널 동시 손상 대비 어느 정도의 강건성 이점을 제공하는가?
- **RQ3 (보안 전송 모드별 자원 오버헤드 트레이드오프)**: 네 가지 보안 전송 모드(`평문`, `HMAC`, `TLS`, `HMAC+TLS`)와 연결 유지 패턴(지속 연결 대비 재연결) 간 메시지당 전송 바이트, 종단 간 지연, 연결 수립 시간 및 임베디드 노드(ESP32) 연산·전력 비용*(측정 장비 `D7` 확정 후 측정)*의 정량적 트레이드오프는 어떠한가?

> **후속 연구 질문 (RQ4 — 1차 논문 범위 밖, `D1` 안 B 확정)**: 실물 소형 컴프레서 냉장고에 분리형 변류기(CT)와 증발기 배관 표면 온도(`Te`) 센서를 부착해 보정·공격 재현(EXP-D)을 수행하는 RQ4(비침습 실물 테스트베드 타당성)는 1차 논문의 연구 질문과 평가 범위에서 제외하고, 후속 연구에서 `D8` 안전 범위(`env` 센서 위조 + 릴레이 압축기 차단까지 실물 수행, 히터 강제 가동은 에뮬레이터 전용 또는 온도 컷오프 안전장치 필수) 아래 검증한다.

### 1.4 주요 기여 및 논문 구성

본 논문의 주요 기여는 다음과 같다.

1. **이종 채널 분리 기반 2계층 심층 방어 아키텍처 및 공개 인터페이스 규약 정립**: 제어망 환경 노드(`env`)와 분리된 대역 외 전력·외기 계측 노드(`pwr`)를 도입하여, 제1 방어선(TLS·ACL·HMAC-SHA256·영속 `(boot, seq)`·`ts` 신선도 검사)이 네트워크 전송 공격을 차단하고 제2 방어선(전력 기반 물리 교차 검증)이 정상 서명된 센서 위장 공격까지 포착하는 책임 분리형 보안 구조와 재현 가능한 공통 인터페이스 규약(`v1.7`, [`docs/interfaces.md`](../interfaces.md))을 제시한다 (RQ1).
2. **비침습 실시간 스트리밍 위변조 탐지·원인 분리·온도 복원 파이프라인 구현**: 열모델 기반 냉방 설비 공격 탐지 [[31](https://doi.org/10.1016/j.energy.2025.135369)]나 전력 기반 물리량 복원 [[12](https://doi.org/10.1109/TIFS.2024.3451362)]의 개별 요소가 아니라, **독립 전력 채널 + 기준 궤적 없는 실제 온도 복원 + 재생 공격·통신 손실/지연 평가**의 조합을 목표로 파이프라인을 구축하였다. 비인과적 미래 참조를 제거한 비지도 전력 상태 분류(GMM·`live_states()`), 앞뒤 두 분의 운전 상태를 반영하고 학습 분포 밖 외삽 위험을 완화하도록 설계한 1차 열물리-기계학습 하이브리드 열모델(`PlantThermal`), 주변 온도와 선형식을 결합한 가상 온도 센서(`PlantVirtual`), 검벨 분포 및 최소값 기반 임계값 규칙, 압력·전력 결측 범위 판단(두절 중 숨은 제상 처리 포함), 문 열림 외란을 견디는 강건 CUSUM 및 조작 원인 센서 판별(`T` 단독 대 `T+P` 동시 위조)을 1분 단위 실시간 스트리밍 엔진으로 통합하고 상황별 실제 온도 복원 메커니즘을 구현한다 *(PR #183 `d9a3471`, PR #193 `1e5d1c3`; **현재 평가 결과는 가상 냉장고(에뮬레이터) 기준**이며 실물 냉장고 보정·공격 검증은 후속 확장, D1)* (RQ2).
3. **4종 보안 전송 모드의 검증·오버헤드 측정 결과와 ESP32 측정 체계 준비**: **실제로 측정한 것**은 Apple M1 루프백(`plain`/`hmac`/`tls`/`hmac_tls`)에서의 페이로드 크기·종단 간 지연·연결 수립 시간(5.2절), 개발 PC에서의 게이트웨이 탐지 부하(C-06, 5.9절), 그리고 결정적 `verify()` 검증 시험(EXP-A, 5.1절)이다. **준비만 완료했고 아직 측정하지 않은 것**은 ESP32 보안 전송 비용 측정 펌웨어(`firmware/bench/`)와 시험 브로커·분석 도구(`network/experiments/README.md` ESP32 절), pcap 기반 와이어 바이트, 브로커 ACL·`clientid` 차단 및 TLS 경로, 중간자 변조(`A-09`), Raspberry Pi 탐지 부하(C-06)이다 (RQ1, RQ3).
4. **네트워크 손상과 물리 기반 이상 탐지 간의 종단 간 결합 영향 분석**: 격리망 트래픽 제어(`tc netem`)와 오프라인 재생(`B-09`)을 병행하여 패킷 손실·극한 지연(`B-06`)·시각 신선도 및 `late` 저장·90초 마감 정책(규약 v1.5, [PR #157](https://github.com/Jakpae/blood-fridge-testbed/pull/157))이 실시간 CUSUM 탐지 지연, 안전 상한(6 °C) 도달 전 경보 여유, 그리고 결측·공격 구간 온도 복원 오차에 미치는 연쇄 영향과 계측 채널 분리(`env_only` 대 `both`)의 차이를 가상 냉장고 환경에서 정량 분석하고, 가상 냉장고 8대에 대한 탐색적 결과까지 확인한다 (RQ2).

본 논문의 나머지 구성은 다음과 같다. 2장에서는 선행연구를 다섯 분야로 나누어 검토하고 기존 문헌의 공백과 본 연구의 차별성을 도출한다. 3장에서는 테스트베드 아키텍처, 통신 무결성 규약 및 위협 모델을 정의하고, 4장에서는 전력 기반 실시간 위변조 탐지 및 온도 복원 엔진의 설계를 기술한다. 5장에서는 실험 환경과 연구 질문별 평가 결과(가상 냉장고 8대 시험과 C-06 PC 측정 포함)를 제시하며, 6장에서 운영·물리 모델 상의 한계와 확장 방안을 논의한 뒤 7장에서 연구 질문별 결론과 향후 연구를 맺는다.

---

## 2. 관련 연구 (Related Work)

본 연구는 ① 산업 제어시스템(ICS/CPS) 물리 기반 공격 탐지, ② 전력 사이드채널 및 비침습 부하 모니터링(NILM), ③ 혈액·의약품 콜드체인 모니터링 보안, ④ IoT 경량 메시징 프로토콜 보안 오버헤드, ⑤ 통신 손실·지연 환경에서의 상태 추정 및 공격 탐지의 다섯 연구 영역이 교차하는 지점에 위치한다. 이하에서는 각 분야의 핵심 선행연구를 검토하고 본 연구와의 차이를 비교한다.

### 2.1 제어시스템 거짓 데이터 주입(FDI) 및 물리 모델 기반 이상 탐지

센서 측정값의 통계적 정상성만으로 공격을 가려낼 수 없다는 사실은 Liu 등 [[1](https://doi.org/10.1145/1952982.1952995)]이 전력망 상태 추정기를 대상으로 정식화한 거짓 데이터 주입(False Data Injection, FDI) 공격을 통해 널리 알려졌다. 공격자가 물리 시스템의 구조(관측 행렬)를 알면 잔차(residual)를 증가시키지 않고도 상태 추정값을 원하는 방향으로 왜곡하는 공격 벡터를 구성할 수 있으며, 이를 막기 위해서는 공격자가 접근할 수 없는 핵심 계측 지점을 선별 보호해야 한다 [[1](https://doi.org/10.1145/1952982.1952995)]. 동적 공정 제어 영역에서는 Cárdenas 등 [[2](https://doi.org/10.1145/1966913.1966959)]이 물리 동역학 모델의 예측 잔차에 Page [[6](https://doi.org/10.1093/biomet/41.1-2.100)]의 누적합(CUSUM) 변화점 탐지기를 결합하여 점진적 센서 조작을 탐지하고, 공격 인지 후 모델 예측값으로 제어 루프를 유지하는 안전 여유 관점을 제시하였다. 이어 Urbina 등 [[3](https://doi.org/10.1145/2976749.2978388)]은 수처리 테스트베드 분석을 통해 단일 시점 무상태(stateless) 탐지기보다 CUSUM과 같은 상태 기반(stateful) 탐지기가 허용 오경보율 제약 아래에서 스텔스 공격의 최대 물리적 피해량을 효과적으로 제한함을 입증하였다.

한편 Mo와 Sinopoli [[5](https://doi.org/10.1109/ALLERTON.2009.5394956)]는 공격자가 설비를 파괴하면서 과거 정상 구간의 센서 출력을 그대로 재전송하는 재생 공격 앞에서는 수동적 잔차 탐지기가 무력해짐을 증명하고, 제어 명령에 비밀 확률 신호를 중첩하는 물리 워터마킹을 제안하였다. 그러나 능동적 워터마킹은 본체 제어 루프를 직접 변조해야 하므로 인증된 의료·혈액 냉장고에는 적용하기 어렵고 압축기 수명과 온도 안정성을 저해할 우려가 있다. 또한 Giraldo 등 [[4](https://doi.org/10.1145/3203245)]은 CPS 물리 기반 공격 탐지 서베이에서 순수 블랙박스 기계학습 예측기가 학습 데이터 분포를 벗어난 극단적 공격 상황에서 외삽(extrapolation)에 실패할 위험과, 시뮬레이션에 편중된 연구들을 실제 네트워크·센서 제약이 존재하는 실물 테스트베드로 확장할 필요성을 핵심 과제로 지목하였다. 냉방 설비 영역에서는 Chen 등 [[31](https://doi.org/10.1016/j.energy.2025.135369)]이 열구역·냉각 코일 RC 모델을 동적 베이지안 네트워크(PIDBN)에 결합하고, Dymola 시뮬레이션과 실제 대학 건물(급기 온도 센서 2회·댐퍼 개도 2회)에서 온도 센서 조작과 제어 명령 차단을 시험하였다. 다만 이 연구는 건물 관리망(BAS)의 온도·유량(또는 댐퍼 개도) 데이터를 쓰며 제목의 *energy performance*가 독립된 전력 채널을 뜻하지 않고, 여러 센서를 물리적으로 일관되게 속이는 공격과 재생 공격, 실제 온도 복원, 통신 손실·지연 평가는 다루지 않았다. 본 연구는 설비 제어기를 개조하지 않는 수동·비침습 구조를 유지하면서, 독립 전력 계측 채널로 재생 공격(`defrost_replay`, `compoff_replay`)과 다중 센서 일관 위조(`multi`)의 물리적 모순을 포착하고 1차 열물리 방정식 골격 위에 도메인 제한 기계학습 보정층을 얹어 가상 냉장고(에뮬레이터) 환경에서 실제 온도 복원과 통신 손실·지연 영향을 함께 평가한다 *(탐지 지표 정의가 달라 PIDBN의 탐지율을 본 연구 수치와 직접 비교하지 않는다)*.

### 2.2 전력 사이드채널 및 비침습 부하 모니터링(NILM) 기반 상태 추정·보안

전원선에서 계측한 전력 신호만으로 기기의 내부 운전 상태를 파악하는 비침습 부하 모니터링(Non-Intrusive Load Monitoring, NILM)은 Hart [[7](https://doi.org/10.1109/5.192069)]에 의해 체계화되었다. Hart는 냉장고와 같이 압축기·히터를 가진 열 기기가 뚜렷한 유효전력 단차와 상태 전이 특성을 지닌다는 점을 보였으며, 이후 Kelly와 Knottenbelt [[8](https://doi.org/10.1145/2821650.2821672)]는 심층 신경망을 이용해 가전별 부하 분해 정확도를 높였다. 최근 Rafati 등 [[9](https://doi.org/10.3390/en15010341)]은 냉난방공조(HVAC)·냉동 설비에서 NILM을 활용한 비침습 고장 탐지·진단 연구들을 종합하면서, 빌딩 제어망 개조 없이 압축기·제상 이상을 식별할 수 있는 장점을 정리하는 동시에 가변속 인버터 압축기에서의 상태 중첩 한계를 지적하였다. 그러나 전통적 NILM 및 고장 진단 연구들은 에너지 분해나 우발적 기계 결함을 다룰 뿐, 공격자가 센서 보고값을 조작해 이상을 은폐하는 적대적 위협이나 내부 물리량(고내 온도) 역산을 목적으로 하지 않는다.

보안 분야에서는 제어망과 물리적으로 분리된 전력선을 대역 외 신뢰 채널로 활용하려는 시도가 이어졌다. Clark 등 [[10](https://www.usenix.org/conference/healthtech13/workshop-program/presentation/Clark)]의 WattsUpDoc은 소프트웨어 수정이 규제상 불가능한 임베디드 의료기기의 외부 전원선에서 소비 전력 파형을 수집해 악성코드 감염을 비침습적으로 탐지하였으며, 의료 설비 보안에서 '본체 비개조 전원선 감시'가 갖는 높은 실용성을 입증하였다. 산업 제어 영역에서는 Xiao 등 [[11](https://doi.org/10.1631/FITEE.1601540)]의 NIPAD가 PLC의 미세 전력 파형으로 제어 로직 변조를 탐지하였다. 이어 Li 등 [[12](https://doi.org/10.1109/TIFS.2024.3451362)]의 PowerGuard는 서보 모터의 상전류를 2 kHz로 수집해 전류 벡터 각으로부터 이동 궤적을 복원하고(평균 윤곽 오차 0.047 mm), 원래 정상 G-code에서 얻은 기준 궤적과 비교하여 궤적·파라미터 변조와 정상 이동 데이터 재생 공격을 검출하였다. 즉 WattsUpDoc [[10](https://www.usenix.org/conference/healthtech13/workshop-program/presentation/Clark)]과 NIPAD [[11](https://doi.org/10.1631/FITEE.1601540)]는 주로 고주파 파형 기반의 악성코드·로직 변조 탐지에 초점을 두며, PowerGuard [[12](https://doi.org/10.1109/TIFS.2024.3451362)]는 비교할 기준 궤적(정상 G-code)이 주어지고 2 kHz로 모터 상전류를 잰다. 본 연구는 별도 수동 라벨링이 필요한 지도형 딥러닝 [[8](https://doi.org/10.1145/2821650.2821672)]이나 기준 궤적·고속 오실로스코프 없이 저속(1 Hz 샘플링 → 10초 발행 → 1분 집계) 유효전력에 비지도 가우시안 혼합 모델(GMM)을 적용해 대기·냉각·제상 상태를 식별하고, 이를 동적 열역학 모델에 결합하여 긴 열 시정수를 갖는 냉장고의 실제 내부 온도를 연속 복원하고 조작된 센서 원인(`T` vs `T+P`) 분리 및 통신 손실·지연 평가까지 함께 수행한다는 점에서 차이가 있다 *(탐지 지표 정의가 달라 PowerGuard의 탐지율을 본 연구 수치와 직접 비교하지 않는다)*.

### 2.3 혈액·의약품 콜드체인 모니터링 및 데이터 무결성

혈액 및 온도 민감 의약품의 콜드체인 품질 관리를 위해 Abarca 등 [[13](https://doi.org/10.1016/j.sna.2009.03.018)]은 수혈용 혈액제제의 온도 이력을 연속 추적하는 지능형 센서를 개발하였고, Dusseljee-Peute 등 [[14](https://doi.org/10.2196/medinform.9510)]은 대학병원 수혈 체인 현장에서 능동 RFID 온도 태그를 실증하여 병원 내 보관·이송 과정의 실시간 가시성과 문 여닫기 등 일상 운영 요인의 영향을 분석하였다. 그러나 이러한 전통적 모니터링 시스템은 온도 센서와 네트워크가 항상 정직한 값을 보고한다고 전제하므로, 2026년 냉장설비 원격 제어기 침해 경보 [[17](https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/)] 및 슈퍼마켓·EFS 피해 보도 [[18](https://www.bleepingcomputer.com/news/security/cyberattack-shuts-down-refrigerators-at-french-supermarkets/), [19](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)]에서 확인된 적대적 제어 조작과 센서 위장 결합 위협에 대응할 수 없다.

콜드체인 데이터의 위변조를 막기 위한 최근 연구들은 주로 블록체인에 주목하였다. Kim 등 [[15](https://doi.org/10.3390/app10093330)]은 Hyperledger Fabric 기반 혈액 콜드체인 시스템을 구축해 다기관 간 혈액 이력과 온도 기록의 사후 불변성을 확보하였고, Singh 등 [[16](https://doi.org/10.3390/s20143951)]은 IoT 온도 센서와 스마트 컨트랙트를 결합한 의약품 콜드체인 감시 구조를 제안하였다. 하지만 블록체인은 데이터가 원장에 기록된 **이후**의 사후 조작만 방지할 뿐, 원장 입력 이전 단계에서 침해된 센서나 제어기가 정상 범위의 거짓 온도를 서명해 올리는 물리 계층 위조에는 스마트 컨트랙트 역시 정상으로 오판한다. 본 연구는 무거운 합의 오버헤드를 수반하는 블록체인 대신 경량 MQTT 보안 계층으로 전송 무결성을 보장하고, 계측 채널(`pwr`)을 공격자가 건드릴 수 없다는 가정(A1, [`threat-model.md`](threat-model.md)) 아래에서 센서 단 거짓 서명 문제를 전력·증발기 배관 온도·표시 온도의 3중 물리 교차 검증으로 탐지하도록 설계하였다.

### 2.4 IoT 경량 메시징(MQTT·CoAP) 보안 및 암호 오버헤드

산업·의료 IoT 테스트베드에서 널리 쓰이는 MQTT 프로토콜은 기본 명세에 페이로드 종단 간 서명이나 재전송 방지 카운터가 포함되어 있지 않아 별도의 보안 설계가 요구된다. Katsikeas 등 [[20](https://doi.org/10.1109/ISCC.2017.8024687)]은 산업용 IoT 환경에서 MQTT에 경량 페이로드 암호·인증을 적용했을 때의 지연과 임베디드 리소스 사용량을 평가하였고, Sanjuan 등 [[21](https://doi.org/10.1109/ACCESS.2020.3003998)]은 저성능 노드의 TLS 인증서 부담과 키 유출 위험을 줄이기 위해 암호화 스마트카드 기반 MQTT 보안 구조를 실측하였다. 또한 Westphall 등 [[22](https://doi.org/10.1109/SAS48726.2020.9220033)]은 CoAP/DTLS 환경에서 비대칭 핸드셰이크 비용이 전체 지연과 연산 부하를 지배하며 전송 주기에 따라 상각 양상이 달라짐을 정량화하였다.

프로토콜 및 연결 관리 차원의 비교 연구로서 Seoane 등 [[23](https://doi.org/10.1016/j.comnet.2021.108338)]은 패킷 손실·지연이 주입된 에뮬레이션 망에서 보안이 적용된 MQTT(TLS)와 CoAP(DTLS)의 대역폭·CPU·전달 지연을 체계적으로 대조하였으며, Dimov 등 [[24](https://doi.org/10.1109/NOMS54207.2022.9789806)]은 TLS 적용 MQTT에서 지속 연결(persistent) 대비 주기적 재연결(reconnect) 및 QoS 수준에 따라 자원 소비가 급증함을 실측하였다. 그러나 기존 IoT 보안 성능 연구들은 전송 계층의 트래픽·지연·전력 지표 측정에서 평가가 종료되며, 브로커나 전송 계층과 독립적으로 종단 간 메시지 무결성·단조 순서(`boot`, `seq`)·시각 신선도(`ts`)를 검증하는 애플리케이션 계층 HMAC 봉투와 TLS의 조합 비용, 그리고 그 보안 처리가 상위 CPS 이상 탐지 엔진에 미치는 영향까지는 다루지 않았다. 본 연구는 이들 연구의 실험 방법론(지속 연결 대 재연결 분리 측정, 네트워크 손상 주입)을 계승해 5.2절에서 Apple M1 루프백으로 `평문`, `HMAC`, `TLS`, `HMAC+TLS` 4개 모드의 페이로드 크기·지연·연결 수립 시간을 측정하였고(별도 실험용 평문 브로커 사용), ESP32 연산·전력과 pcap 와이어 바이트 측정을 위한 도구는 준비만 완료한 상태이며 실측은 남아 있다.

### 2.5 통신 패킷 손실·지연 환경에서의 상태 추정 및 공격 탐지

네트워크를 통해 계측값이 전달되는 제어·감시 시스템에서 통신 품질 열화는 상태 추정 정확도를 직접 제약한다. Sinopoli 등 [[25](https://doi.org/10.1109/TAC.2004.834121)]은 간헐적 패킷 손실이 존재하는 칼만 필터에서 손실률이 임계치를 넘으면 추정 오차 공분산이 발산함을 이론적으로 규명하였다. 보안 관점에서 Ding 등 [[26](https://doi.org/10.1016/j.neucom.2017.10.009)]은 네트워크 유도 지연과 패킷 드롭아웃이 상태 추정 잔차를 증가시켜 자연적인 통신 열화와 악의적 공격의 구분을 어렵게 만드는 복합 환경의 난제를 정리하였다. 또한 Abbadi와 Jamouli [[27](https://doi.org/10.1109/SYSTOL.2019.8864787)]는 패킷 드롭아웃과 재생 공격이 공존하는 CPS를 스위칭 시스템으로 모델링해 안정화 조건을 도출하였고, Sargolzaei 등 [[28](https://doi.org/10.1109/TII.2019.2952067)]은 통신 지연이 있는 네트워크 제어시스템에서 관측기와 신경망을 결합해 FDI 공격 신호를 실시간 추정·완화하는 기법을 제시하였다.

그러나 기존 제어 이론 중심의 연구들은 주로 이상화된 베르누이 드롭 모델이나 단일 공유 네트워크 상의 수치 시뮬레이션에 머물러 있으며, 실제 TCP 재전송 위에서 동작하는 MQTT QoS 1 스트림, 재전송 공격 방지를 위한 수신 측 시각 신선도 차단(`stale`), 늦게 도착한 표본을 기다리는 1분 구간 집계 대기 시간(`grace-ms`), 그리고 센서 결측 구간에서의 전력 열모델 개루프 복원(`gap_thermal`)이 맞물릴 때 나타나는 실제 탐지 지연과 복원 오차 특성을 규명하지 못하였다.

### 2.6 연구 공백 및 본 연구의 차별성

표 1은 앞서 검토한 다섯 분야 선행연구와 본 연구의 보장 범위를 핵심 요구사항별로 비교한 결과이다.

**Table 1. 선행연구 5개 분야와 본 연구의 기능 및 검증 범위 비교**

| 연구 분류 및 대표 문헌 | 대역 외 신뢰 채널 분리 | 센서 단 위장·재생 공격 탐지 | 실제 물리량(온도) 실시간 복원 및 원인 분리 | 경량 보안 프로토콜(HMAC/TLS) 오버헤드 실측 | 통신 손실·지연의 탐지·복원 종단 간 영향 분석 | 본체 비개조 콜드체인 실물 테스트베드 |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. CPS/ICS 물리 기반 공격 탐지**<br>[[1](https://doi.org/10.1145/1952982.1952995)–[6](https://doi.org/10.1093/biomet/41.1-2.100), [31](https://doi.org/10.1016/j.energy.2025.135369)] | △<br>*(일부 계측기 보호 가정; [[31](https://doi.org/10.1016/j.energy.2025.135369)]은 BAS 온도·유량 사용, 독립 전력 채널 없음)* | ●<br>*([[31](https://doi.org/10.1016/j.energy.2025.135369)]은 센서 조작·제어 차단 다룸, 일관 위조·재생은 다루지 않음)* | △<br>*(제어 유지·결함 상태 식별 위주; [[31](https://doi.org/10.1016/j.energy.2025.135369)]은 온도 복원 미수행)* | ○ | ○ | △<br>*(전력망·화학·수처리 및 [[31](https://doi.org/10.1016/j.energy.2025.135369)] 실제 대학 건물 HVAC)* |
| **2. NILM 및 전력 사이드채널 보안**<br>[[7](https://doi.org/10.1109/5.192069)–[12](https://doi.org/10.1109/TIFS.2024.3451362)] | ●<br>*(전원선 분리 계측)* | ●<br>*([[10](https://www.usenix.org/conference/healthtech13/workshop-program/presentation/Clark)–[12](https://doi.org/10.1109/TIFS.2024.3451362)]; [[12](https://doi.org/10.1109/TIFS.2024.3451362)] 재생 공격 포함)* | △<br>*([[12](https://doi.org/10.1109/TIFS.2024.3451362)]는 2 kHz 전류·기준 궤적 기반 이동 궤적 복원(0.047 mm); 온도 복원·원인 분리는 미수행)* | ○ | ○ | △<br>*(의료 CPU·PLC·CNC 모션 제어기)* |
| **3. 혈액·의약품 콜드체인 모니터링**<br>[[13](https://doi.org/10.1016/j.sna.2009.03.018)–[16](https://doi.org/10.3390/s20143951)] | ○ | ○<br>*(사후 원장 불변성만 보장, 오라클 한계)* | ○ | △<br>*(블록체인·기본 암호 위주)* | ○ | ●<br>*([[13](https://doi.org/10.1016/j.sna.2009.03.018), [14](https://doi.org/10.2196/medinform.9510)] 비적대적 환경)* |
| **4. IoT MQTT/CoAP 보안 성능 평가**<br>[[20](https://doi.org/10.1109/ISCC.2017.8024687)–[24](https://doi.org/10.1109/NOMS54207.2022.9789806)] | ○ | ○<br>*(전송 구간 보호 한정)* | ○ | ● | △<br>*(전송 지연·대역폭 지표 한정)* | ○ |
| **5. 손실·지연 하 상태 추정·공격 탐지**<br>[[25](https://doi.org/10.1109/TAC.2004.834121)–[28](https://doi.org/10.1109/TII.2019.2952067)] | ○ | ●<br>*([[26](https://doi.org/10.1016/j.neucom.2017.10.009)–[28](https://doi.org/10.1109/TII.2019.2952067)])* | △<br>*(공유 망 관측기 보상)* | ○ | △<br>*(이론·수치 모델 위주, 프로토콜 신선도 미결합)* | ○ |
| **본 연구 (제안 시스템)** | **●**<br>*(제어망 `env` ↔ 전력 `pwr` 분리)* | **●**<br>*(전송 차단 + 물리 위장·재생 탐지)* | **●**<br>*(전력 열모델·가상센서 복원 및 `T`/`T+P` 분리)* | **◐**<br>*(5.2절 M1 루프백·5.9절 PC 측정 완료; ESP32·와이어 바이트·RPi 미측정)* | **●**<br>*(5.3~5.8절 가상 냉장고 손실·지연·`stale`/`late`·채널 분리)* | **○→◐**<br>*(후속 확장, D1: 현재 평가는 에뮬레이터 기준; ESP32·실물 냉장고 EXP-D는 미수행)* |

*(범례: ● 충족 / 직접 다룸, ◐ 부분 수행 / 측정 도구 준비, △ 부분 충족 / 제한적 다룸, ○ 다루지 않음)*

이상의 비교에서 열모델 기반 냉방 설비 공격 탐지 [[31](https://doi.org/10.1016/j.energy.2025.135369)]나 전력 사이드채널 기반 물리량 복원 [[12](https://doi.org/10.1109/TIFS.2024.3451362)] 각각은 선행연구가 존재하나, **독립 전력 채널 + 기준 궤적 없는 실제 온도 복원 + 재생 공격·통신 손실/지연 평가의 조합** 측면에서 본 연구의 차별점은 다음 네 가지로 요약된다.

1. **콜드체인 오라클 문제에 대한 대역 외 교차 검증**: 사후 기록 불변성에 머무는 블록체인 기반 콜드체인 연구 [[15](https://doi.org/10.3390/app10093330), [16](https://doi.org/10.3390/s20143951)]나 BAS 온도·유량 데이터만 쓰는 HVAC 열모델 연구 [[31](https://doi.org/10.1016/j.energy.2025.135369)]와 달리, 계측 채널(`pwr`)을 공격자가 건드릴 수 없다는 가정(A1, [`threat-model.md`](threat-model.md)) 아래에서 설비 제어기와 온도·압력 센서가 동시에 장악되어 유효한 서명으로 거짓 온도를 보고하더라도 대역 외 전력 채널과의 열역학적 불일치를 통해 실시간으로 위변조를 검출하도록 설계하였다.
2. **기준 궤적 없는 저속 전력 기반 온도 복원 및 원인 분리**: 고주파 파형으로 악성코드·로직 변조를 탐지한 WattsUpDoc [[10](https://www.usenix.org/conference/healthtech13/workshop-program/presentation/Clark)]·NIPAD [[11](https://doi.org/10.1631/FITEE.1601540)]와, 2 kHz 모터 상전류로 이동 궤적을 복원(평균 윤곽 오차 0.047 mm)해 정상 G-code 기준 궤적과 비교하고 재생 공격까지 시험한 PowerGuard [[12](https://doi.org/10.1109/TIFS.2024.3451362)]와 달리, 본 연구는 비교할 기준 궤적 없이 10초 주기 저속 유효전력 데이터와 비침습 증발기 배관 표면 온도(`Te`)를 열모델에 결합해 공격 구간과 통신 결측 구간 모두에서 실제 고내 온도를 연속 복원하고 조작 범위(`T` 단독 위조 대 `T+P` 동시 위조)를 식별한다 *(가상 냉장고 에뮬레이터 기준)*.
3. **보안 프로토콜·네트워크 손상·물리 탐지 엔진의 종단 간 통합 평가**: 통신 손실·지연을 평가하지 않은 CPS 탐지 연구 [[2](https://doi.org/10.1145/1966913.1966959), [3](https://doi.org/10.1145/2976749.2978388), [31](https://doi.org/10.1016/j.energy.2025.135369)]와 전송 지표에서 멈춘 IoT 보안 연구 [[20](https://doi.org/10.1109/ISCC.2017.8024687), [23](https://doi.org/10.1016/j.comnet.2021.108338), [24](https://doi.org/10.1109/NOMS54207.2022.9789806)]를 하나의 실시간 MQTT 파이프라인으로 연결하여, 보안 모드별 오버헤드와 패킷 손실·지연·시각 신선도 정책이 최종 물리 탐지 지연과 온도 복원 오차에 미치는 영향을 종단 간으로 평가한다 *(5장은 가상 냉장고 에뮬레이터 결과이며 ESP32 실측은 후속)*.
4. **비개조 배치 가능성과 명시적 신뢰 경계 설계**: 냉매 배관 천공이나 본체 제어기 개조 없이 외장 분리형 CT와 배관 표면 온도 센서만으로 구성 가능한 하드웨어·펌웨어·게이트웨이 아키텍처를 설계하고, 계측 채널 격리 가정이 성립하는 범위와 한계를 위협 모델 차원에서 투명하게 정식화한다 *(1차 평가는 가상 냉장고 에뮬레이터 기준이며 실물 냉장고 검증은 후속 확장, D1)*.

---

## 3. 시스템 아키텍처 및 위협 모델 (System Architecture & Threat Model)

본 장에서는 암호학적 전송 보호(제1 방어선)와 대역 외 전력 계측 기반 물리 교차 검증(제2 방어선)의 책임 경계를 명확히 분리한 테스트베드 구조, 통신 무결성 규약(`v1.7`, [`docs/interfaces.md`](../interfaces.md)), 그리고 2계층 공격자 모델 및 핵심 신뢰 가정([`threat-model.md`](threat-model.md))을 정의한다. OT 보안의 일반 분류 체계는 NIST SP 800-82 Rev. 3 [[30](https://doi.org/10.6028/NIST.SP.800-82r3)]을 참고하였다.

### 3.1 테스트베드 전체 구조 및 신뢰 경계

본 테스트베드는 그림 1과 같이 **비신뢰 영역(제어망)**, **신뢰 영역 1(대역 외 계측 채널)**, **신뢰 영역 2(게이트웨이 TCB 및 격리망 `10.42.0.0/24`)**의 세 구역으로 나뉜다. 실제 의료기관 혈액 보관 장비에는 일절 연결하지 않으며(`AGENTS.md` 2-6), 1차 논문(`D1` 안 B)에서는 소프트웨어 에뮬레이터(`emulator/`)와 ESP32 노드를 격리망 게이트웨이에 연결해 검증한다.

![Fig. 1. 시스템 아키텍처 및 신뢰 경계 다이어그램](../figures/system-architecture-ko.png)

*Fig. 1. 제안 테스트베드의 3개 신뢰 구역(비신뢰 제어망 `env`, 신뢰 1 대역 외 계측 `pwr`, 신뢰 2 게이트웨이 TCB)과 데이터·제어 흐름(`docs/figures/system-architecture-ko.png`). 실물 대신 `emulator/`가 `pwr`과 `env`를 모사하며, `gt`는 평가 전용 정답 데이터로 탐지기(`det`)에 전달하지 않는다.*

각 구성요소의 역할과 신뢰 경계는 다음과 같다([`docs/interfaces.md`](../interfaces.md) 1장).

1. **전력 노드(`pwr`, 신뢰 영역 1)**: 냉장고 AC 전원선에서 비접촉 변류기(CT)와 `PZEM-004T` 계측 모듈로 유효전력(`W`), 전압(`V`), 전류(`I`), 역률(`PF`), 누적 전력량(`Wh`)을 측정하고, 외기(실내) 온도(`Ta`)를 함께 수집해 `bft/v1/{site}/{fridge}/pwr/tele`로 발행한다. 외기 온도 `Ta`는 열모델의 외란 입력이므로, 공격자가 `Ta`까지 오염시켜 역산 결과를 왜곡하지 못하도록 신뢰 채널(`pwr`) 쪽에 배치한다([`docs/interfaces.md`](../interfaces.md) 1장). 실운영 환경에서는 `pwr` 경로를 제어망과 물리적·네트워크 계층(유선·별도 VLAN·격리 AP 등)으로 완전히 분리해야 하나, 본 테스트베드 MVP에서는 동일 격리망 브로커 위에서 **노드별 독립 MQTT 계정과 독립 32바이트 HMAC 키**로 논리적 분리를 구현한다.
2. **환경 노드(`env`, 비신뢰 영역)**: 냉장고의 표시 온도(`T`)와 증발기 배관 표면 온도(`Te`; 냉매 흡입 압력 `P`의 비침습 대체 신호, 선택적으로 `P`·응축기 온도 `Tc` 지원)를 측정해 `bft/v1/{site}/{fridge}/env/tele`로 발행한다. 제어망에 노출된 **공격 대상 노드**로 가정하며, 네트워크 공격(계층 1)뿐 아니라 센서·펌웨어 장악 후 정상 서명된 거짓 값을 발행하는 위장 공격(계층 2)까지 발생할 수 있다.
3. **게이트웨이 TCB(`gateway/`, 신뢰 영역 2)**: 격리망(`10.42.0.0/24`) 내에서 Docker Compose로 실행되는 신뢰 컴퓨팅 기반(Trusted Computing Base)이다.
   - **Mosquitto 브로커**: 노드·서비스별 계정과 Dynamic Security ACL(기본 거부 정책)을 강제한다(`gateway/broker/policy.py`). 기본 구성에서는 평문 포트 `1883`을 게이트웨이 호스트 내부(`127.0.0.1`)에만 열고, 격리망 노출은 `8883`(TLS)만 허용한다(`1883` 격리망 개방은 EXP-C 평문 비교 실험 시 별도 구성으로만 수행; [`docs/interfaces.md`](../interfaces.md) 2장). TLS CA 개인키는 `certs/private/ca.key`로 분리해 일회성 `cert-init` 작업에만 마운트하고 평상시 오프라인 백업 후 분리 보관이 가능하며, 노드에는 공개 `ca.crt`만 배포한다(`gateway/certs/README.md`).
   - **수집기(`collector`)**: 모든 서명 토픽(`pwr/tele`, `env/tele`, `gt/tele`, `det/est`, `det/alarm`)을 구독해 무결성 검증 결과를 전량 SQLite `verdict` 로그에 기록하고, 수용 판정(`ok`, `late`)을 받은 측정값만 InfluxDB(`tele` 버킷, 평가 정답 `gt/tele`는 별도 `gt` 버킷)에 저장한다(`gateway/collector/integrity.py`, [`docs/interfaces.md`](../interfaces.md) 7장).
   - **시간 동기화(`chrony`)**: 격리망 로컬 NTP(UDP 123) 서버를 제공한다. 노드는 부팅 시와 1시간마다 SNTP로 시각을 동기화하며, 동기화 전(`status.sync=false`)에는 `tele`를 발행하지 않는다([`docs/interfaces.md`](../interfaces.md) 5장).
4. **실시간 탐지 엔진(`det`) 및 평가 정답(`gt`)**: `det`은 게이트웨이 내부에서 별도 프로세스로 실행되며 `pwr/tele`와 `env/tele`만 구독하고 `det/est`(1분 추정값)와 `det/alarm`(경보 이벤트)을 서명 발행한다. `gt/tele`는 에뮬레이터만 발행하는 실제 온도·문 열림·공격 라벨 정답 데이터이며, 브로커 ACL로 `det`의 `gt/#` 구독을 차단하고 평가 계정(`eval`)만 읽도록 격리한다(`gateway/broker/policy.py`).
5. **대시보드 및 경보(`dashboard/`)**: 별도 Compose 스택으로 실행되며, 구독 전용 `dashboard` 계정(`pwr`/`env`/`det`의 `status`와 `det/alarm`만 수신 허용, `gt/status` 제외; `gateway/broker/policy.py`)으로 경보 브리지·Prometheus·Grafana를 구동한다.

### 3.2 통신 규약 및 무결성 설계 (규약 `v1.7`)

모든 구성요소는 공개 인터페이스 규약 `v1.7`([`docs/interfaces.md`](../interfaces.md))를 단일 기준으로 삼는다. 노드 전체 식별자는 `{site}/{fridge}/{node}`(기본 `lab01/fr01/{node}`) 형식이며, MQTT 토픽은 `bft/v1` 접두사를 사용한다. 측정값(`tele`)과 경보(`det/alarm`)는 QoS 1·비유지(`retain=false`), 온라인 상태(`status`)는 QoS 1·유지(`retain=true`) 및 유언 메시지(LWT, `{"online":false}`)로 발행한다.

**서명 봉투 구조.** `tele`, `det/est`, `det/alarm`의 페이로드는 `simulation/integrity.py`에서 계승해 밀리초 시각(`ts`)과 부팅 카운터(`boot`)를 추가한 UTF-8 JSON 이중 봉투 `{"body":"...","tag":"..."}`를 사용한다([`docs/interfaces.md`](../interfaces.md) 3장). `body`는 공백 없는 압축 JSON **문자열**로 담고, `tag`는 노드별 32바이트 사전 공유 키로 계산한 $\text{HMAC-SHA256}(K_{\text{id}}, \text{UTF-8}(\text{body}))$의 소문자 16진수 64자 문자열이다. 수신 측은 `body`를 재직렬화하지 않고 수신된 UTF-8 바이트 그대로 검증하므로, C(ESP32)와 Python(게이트웨이·탐지기) 간 부동소수점 표기 차이로 인한 검증 실패를 원천 차단한다.

**시간 정렬 및 주기.** 노드는 1 Hz로 샘플링하고 10초마다 평균값을 발행한다(`TELE_PERIOD_S = 10`). `ts`는 UTC 기준 10초 구간(`:00, :10, ..., :50`)의 **시작 시각**(Unix epoch ms)으로 정렬하여 한 분에 속하는 6개 메시지가 정확히 같은 UTC 1분 구간에 귀속되게 한다([`docs/interfaces.md`](../interfaces.md) 5장). 에뮬레이터 가속 재생(`speed > 1`) 시에는 시뮬레이션 시각을 `ts`에 넣고 탐지기는 `--clock=message` 모드로 신선도 검사를 비활성화한다.

**접근 제어 및 클라이언트 ID 바인딩.** Mosquitto Dynamic Security는 기본 거부(`defaultACLAccess`: `publishClientSend`, `publishClientReceive`, `subscribe` 모두 `false`, `unsubscribe`만 `true`) 정책 아래, 비밀번호를 PBKDF2-HMAC-SHA512(12바이트 salt, 100,000회 반복)로 해시 저장하고 계정마다 고정 `clientid`를 강제한다(`gateway/broker/policy.py`, `gateway/collector/topology.py`). 예컨대 수집기는 `gateway`, 탐지기는 `det-{site}-{fridge}`, 대시보드는 `bft-dashboard-bridge`, 전력·환경 노드는 `{site}-{fridge}-{node}`로 고정되어 타 계정의 `clientid` 도용 및 연결 강제 해제를 방지한다.

**8단계 무결성 검증 및 `late` 수용.** 게이트웨이 수집기와 실시간 탐지기는 동일한 `verify()` 함수(`gateway/collector/integrity.py`, `detection/integrity.py`)를 공유하여 아래 순서로 검사하고 **최초 실패 코드**를 `verdict`에 기록한다([`docs/interfaces.md`](../interfaces.md) 6장).

1. **구문·스키마(`malformed`)**: UTF-8 JSON 파싱 실패, `NaN`/`Infinity` 상수(`parse_constant`), `body`/`tag`/`id` 문자열 또는 `v` 객체 누락, `boot`·`seq`·`ts`의 엄격한 정수 범위($0 \le x < 2^{63}$) 위반.
2. **미등록 노드(`unknown_node`)**: `body.id`가 키 저장소에 없음.
3. **토픽-ID 불일치(`id_mismatch`)**: `topic.rpartition("/")[0] != "bft/v1/" + id`.
4. **서명 검증(`auth_fail`)**: `tag`의 비ASCII 여부 차단(`tag.isascii()`) 후 `hmac.compare_digest` 상수 시간 비교 실패.
5. **순번 단조성(`replay`)**: `(boot, seq)`가 디스크에 영속화된 해당 노드의 마지막 수신값보다 사전순으로 작거나 같음. 재시작 직후를 노린 재전송을 막기 위해 수집기와 탐지기 모두 마지막 카운터를 디스크에 저장한다.
6. **과거 기한 초과(`stale`)**: `age = now_ms - ts`가 한도를 초과. 규약 `v1.2` 이후 `tele`는 펌웨어 오프라인 보관 한도(10초 표본 360개 = 3,600 s)와 일치시켜 **3,600 s(`TELE_LIMIT_MS`) 초과**만 `stale`로 거부하고, 규약 `v1.7`부터 경보 `det/alarm`은 **24시간(86,400 s) 초과**, 실시간 추정값 `det/est`는 **30 s(`FRESH_MS`) 초과** 시 `stale`로 거부한다([`docs/interfaces.md`](../interfaces.md) 6장).
7. **미래 시각(`future`)**: `ts - now_ms > 5,000 ms` (`age < -5,000`, `gateway/collector/integrity.py:60`).
8. **지연 수용(`late`) 및 정상(`ok`)**: `tele` 토픽에서 `30 s < age <= 3,600 s`(v1.2)이거나 `det/alarm`에서 `30 s < age <= 86,400 s`(24시간, v1.7)이면 거부하지 않고 **`late`로 수용**하여 `ok`와 동일한 시계열 버킷·measurement에 불리언 필드 `late=true`를 붙여 저장한다(`ok` 메시지에는 이 필드를 붙이지 않음; 시리즈 분리를 막기 위해 태그가 아닌 필드로 기록; [`docs/interfaces.md`](../interfaces.md) 7장). **`ok`와 `late` 모두** 마지막 `(boot, seq)`를 갱신하므로, 동일 `late` 메시지의 재전송은 `replay`로 거부된다. 실시간 탐지기는 자기 1분 구간이 닫히기 전에 도착한 `late` 표본을 `ok`와 동일하게 사용한다(규약 `v1.5`).

**늦게 발행된 `det/*` 시각 규칙 및 채널 두절 경보 분리 (규약 `v1.5`).** `det/est`와 `det/alarm`의 `ts`는 원칙적으로 집계 구간 끝 시각(`bin_ts + 60 s`)이나, 표본을 기다리느라 구간 종료 후 **15 s(`BACKDATE_MAX_MS`)를 초과**해 내보내면 발행 시각을 `ts`로 기록해 `det/est`의 30 s `stale` 한도에 걸리지 않게 한다(`detection/service.py:23, 330, 336-347`, [`docs/interfaces.md`](../interfaces.md) 4장). 수신·평가 측은 `ts`가 아닌 `bin_ts`로 해당 분을 식별하며, 같은 시각에 복수 메시지가 발생할 때는 `ts`를 1 ms씩 증가시켜 덮어쓰기를 방지한다. 또한 `det/alarm`의 `module`이 `"power_lost"`(`v1.3`/`v1.4`) 또는 `"env_lost"`(`v1.5`)이면 위변조 경보가 아닌 **채널 두절 경보**로 구분한다. 두 경보는 `sensors="?"`로 발행되며 평가 및 대시보드 알림에서 위변조 경보와 별도 집계·표시된다.

### 3.3 공격자 모델, 핵심 가정 및 공격 표면 매핑

2026년 냉장설비 원격 제어기(`Danfoss AK-SC/AK-SM`, `Copeland xweb`, `Dixell xweb`) 침해 전반에 대한 CERT-FR 공식 경보(`CERTFR-2026-ALE-012`, [[17](https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/)])와 프랑스 슈퍼마켓·혈액원(EFS) 피해 보도([[18](https://www.bleepingcomputer.com/news/security/cyberattack-shuts-down-refrigerators-at-french-supermarkets/), [19](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)])—여기서 공식 경보 [[17](https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/)]는 피해 기관을 특정하지 않으며 슈퍼마켓·EFS 사례는 보도 [[18](https://www.bleepingcomputer.com/news/security/cyberattack-shuts-down-refrigerators-at-french-supermarkets/), [19](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)]에 근거한다—및 CPS 스텔스 공격 문헌([[1](https://doi.org/10.1145/1952982.1952995), [3](https://doi.org/10.1145/2976749.2978388), [5](https://doi.org/10.1109/ALLERTON.2009.5394956)])을 바탕으로 공격자를 두 계층으로 모델링한다([`threat-model.md`](threat-model.md) 4장).

- **계층 1 — 제어망 네트워크 공격자**: 제어망(Wi-Fi/Ethernet) 트래픽을 도청(평문 1883 환경)하거나 미서명·위조 서명·타 노드 ID 사칭 메시지를 주입하고, 가로챈 정상 봉투를 단순 재전송하거나 `boot` 되감기·장기 지연 재전송을 수행할 수 있다. 유효한 HMAC 키, TLS 서버 개인키, `pwr` 채널 및 게이트웨이 내부에는 접근할 수 없다. 제1 방어선(TLS·ACL·`clientid` 바인딩·8단계 검증)이 대응한다.
- **계층 2 — 제어망·설비 장악 공격자**: 냉장설비 공급업체 침해(원격 관리 경로 추정 [[19](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)])나 제어망 침투를 통해 제상 일정·히터(`"notamment les plages de dégivrage"`, [[17](https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/)])를 강제 가동하거나 압축기를 정지시키면서, 동시에 장악한 `env` 노드와 키($K_{\text{env}}$)로 거짓 `T`·`Te`/`P`를 **유효한 서명과 최신 `(boot, seq, ts)`**로 발행한다. 테스트베드가 다루는 물리 공격 시나리오 7종(`simulation/attacks.py`)은 단순 센서 조작 4종(`offset`, `spike`, `drift`, `multi`)과 제어 조작 결합 위장 공격 3종(`defrost_freeze`, `defrost_replay`, `compoff_replay`)이다. 제2 방어선(4장)이 대응한다.

**핵심 신뢰 가정(A1~A4, [`threat-model.md`](threat-model.md) 3장).** 본 연구의 보안 보장은 다음 네 가지 가정 위에 성립한다.
- **A1 (핵심 — 계측 채널 격리)**: `pwr` 노드, AC 전원선 계측부(CT/`PZEM-004T`), 외기 온도 센서(`Ta`), `pwr` 전송 경로 및 키($K_{\text{pwr}}$)에는 공격자가 접근·변조·차단·위조할 수 없다.
- **A2 (TCB 무결성)**: 게이트웨이 호스트, Mosquitto 브로커, 수집기, 실시간 탐지기, `chrony` NTP 서버, SQLite `verdict` 및 InfluxDB 저장소는 침해되지 않았다.
- **A3 (정상 보정 데이터)**: `calibrate`에 투입되는 학습·검증·보정 기간 데이터(시뮬레이션 정상 구간 또는 실측 4일 이상)는 위변조가 없는 정상 운전이다.
- **A4 (전력 상태 분리성)**: 대상 냉장고는 정속형 압축기와 제상 히터를 갖추어 대기·냉각·제상 상태가 유효전력 수준으로 구분된다.

**범위 밖(Out of Scope, [`threat-model.md`](threat-model.md) 6장).** ① **A1 위반**: `pwr` 노드·키·경로 동시 침해, 전원선 계측기 우회·더미 부하 주입, 공격 전 구간에 걸친 `pwr` 완전 차단(단기·간헐 두절은 4.4절의 이중 경계 검사와 `power_lost`로 완화), MVP 공유 AP 자체 장악; ② **A2~A4 위반**: 게이트웨이/NTP 루트 장악, 보정 데이터 포이즈닝, 인버터 가변속·펠티어 냉장고; ③ **전력 비관측 외란 및 기타**: 문 강제 개방·외부 열풍기 가열, 냉매 누설 등 기계적 고장과 공격의 자동 구분, 1 °C 미만 과냉 은폐 공격(현재 단측 `ONE_SIDED_LOW` 검사), 실제 의료기관 혈액 보관 장비 연결.

표 2는 구성요소별 공격 표면과 두 방어 계층 및 `verdict` 코드의 매핑을 정리한 것이다([`threat-model.md`](threat-model.md), `network/attacks/campaign.py` 기준).

**Table 2. 공격 표면별 위협, 방어 계층 및 규약 `v1.7` 판정 매핑**

| 공격 표면 / 유형 | 세부 시나리오 | 제1 방어선 (전송·프로토콜) | 제2 방어선 (물리·채널 감시) | 기대 `verdict` / 상태 | 범위 |
| --- | --- | --- | --- | --- | :---: |
| **형식·서명 누락** (`A-01`) | `no_tag`, `bad_json` / `no_signature`, `non_ascii_tag` | 8단계 검증 1·4단계(`parse_constant`, `tag.isascii()`) | — | `malformed` / `auth_fail` | 범위 내 (EXP-A) |
| **서명 위조·사칭** (`A-02`~`A-04`) | `forged_signature`, `id_spoof`, `unknown_node` | 2·3·4단계(`id_mismatch`: 자기 토픽 내 타 `body.id`) + Dynamic Security ACL(타 노드 토픽 발행 차단) *(고정 `clientid`는 연결 ID 도용 방지용 별도 대책)* | — | `auth_fail`, `id_mismatch`, `unknown_node` | 범위 내 *(ACL·`clientid`는 별도 검증)* |
| **재전송·되감기** (`A-05`, `A-06`) | `replay`, `boot_rewind` | 5단계 `(boot, seq)` 디스크 영속 단조 검사 | — | `replay` | 범위 내 (EXP-A) |
| **지연·시계 오차** (`A-07`, `A-08`) | `stale_replay`, `past_stale` / `future_ts` / `late_control`(대조) | 6·7·8단계 (`tele`: 30~3,600 s `late`, `>3,600 s` `stale`; `det/alarm`: 30 s~24시간 `late`, `>86,400 s` `stale`; `det/est`: `>30 s` `stale`; 미래 `>5 s` `future`) | 마감 전 도착한 `late`만 실시간 모델 투입; 초과 시 `env_lost` 가능 | `stale`, `future`, `late`(수용) | 범위 내 (EXP-A) |
| **중간자 변조** (`A-09`) | 제어망 평문 패킷 변조 | TLS 8883 + HMAC-SHA256 | — | *(미구현, 향후 확장)* | 제외(`A-09`) |
| **`env` 단독 센서 위조** | `offset`, `spike`, `drift` | 통과 (`ok`) | 8개 모듈 + 원인 `T` → 가상 센서 복원(`virtual`) | `ok` → `det/alarm` | 범위 내 |
| **설비 조작 없는 `T`·`P` 일관 위조** | `multi` (제어기 조작 없음, `T`·`P` 동시 변조) | 통과 (`ok`) | `pwr` 기반 열모델 CUSUM + 원인 `T+P` → 열모델 복원(`thermal`) | `ok` → `det/alarm` | 범위 내 |
| **제어 조작 + `T`,`P` 일관 위장** | `defrost_freeze`, `defrost_replay`, `compoff_replay` | 통과 (`ok`) | `pwr` 기반 열모델 CUSUM + 원인 `T+P` → 열모델 복원(`thermal`) | `ok` → `det/alarm` | 범위 내 |
| **제어망·전력 채널 두절·지연 방해** | 단기 손실, 간헐 드롭, `>90 s` 메시지 지연 | `tele` `late`(≤3,600 s)·`det/alarm` `late`(≤24시간) 수용 | `power_lost`/`env_lost` 별도 경보, 전력 결측 이중 경계 검사 | `ok`/`late` → 두절 경보 | 범위 내 |
| **`pwr` 침해·물리 우회·장기 마비** | A1 위반(동시 위조, 더미 부하, 장기 단선) | — | 역산 근거 소실·우회 가능 | 탐지 불가 | **범위 밖** |
| **문 개방·고장·인버터·과냉 은폐** | A2~A4 위반 및 비관측 외란 | — | 현 모델 미대응 | 한계 | **범위 밖** |

---

## 4. 전력 기반 실시간 위변조 탐지 및 온도 복원 엔진 (Detection & Reconstruction Engine)

본 장에서는 배치 기준선(`simulation/models.py`, `simulation/detect.py`, `simulation/step2_train.py`)을 미래 데이터 없이 1분 단위로 동작하도록 이식하고 규약 `v1.6` 결측·지연·채널 두절 대응과 오경보 원인 수정([PR #174](https://github.com/Jakpae/blood-fridge-testbed/pull/174), [PR #183](https://github.com/Jakpae/blood-fridge-testbed/pull/183) `d9a3471`, [PR #193](https://github.com/Jakpae/blood-fridge-testbed/pull/193) `1e5d1c3`)을 통합한 실시간 스트리밍 엔진(`detection/`)의 설계를 기술한다. 모든 수식과 상수에는 근거 파일 및 행 번호를 병기한다(`detection/engine.py`·`detection/calibrate.py`는 PR #193 `1e5d1c3` 기준, 그 외 `detection/` 파일은 `d9a3471` 이후 동일; 기준선 `simulation/`은 수정하지 않는다).

```mermaid
flowchart TD
    IN_P["pwr/tele (10 s)<br/>W, V, I, PF, Wh, Ta"] --> VER["8단계 무결성 검증<br/>gateway/collector/integrity.py"]
    IN_E["env/tele (10 s)<br/>T, Te (또는 P)"] --> VER
    VER -->|"ok 또는 late"| BIN["MinuteBinner (UTC 1분 평균)<br/>양 노드 완료 시 즉시 / 최대 90 s 대기<br/>Te → psat_r134a(Te)"]
    VER -->|"거부 코드"| DROP["폐기 · verdict 집계"]
    BIN -->|"마감 뒤 도착"| LATE_DROP["실시간 제외 · 계수"]
    BIN -->|"1분 구간 (T, P, W, Ta)"| CW["ChannelWatch<br/>power_lost / env_lost"]
    BIN -->|"1분 구간 (T, P, W, Ta)"| GMM["PowerState (3-성분 GMM)<br/>live_states() · def_floor · min_defrost=5분"]
    GMM -->|"u, d, since"| VT["PlantVirtual (Ridge + HGBR)<br/>Tsat(P) 지연·Ta 특징 → Tv"]
    GMM -->|"u, d, since"| TH["PlantThermal (Huber + HGBR)<br/>앞뒤 2분 상태 · 도메인 게이트 · 30분 개루프"]
    TH -->|"P·W 결측 시 범위 판단"| SIG["8개 원신호 & 표준화<br/>z_T, z_P, maha, cusum_T,<br/>virtual, virtual_pt, thermal, switch"]
    VT --> SIG
    SIG --> CUS["강건 CUSUM / 점별 임계값<br/>(thermal 단측 k=2.0, 그 외 k=1.0)<br/>max(최댓값×1.1, 검벨 1년 수준, 최소값)"]
    CUS -->|"예열 30분 이후 경보"| ATTR["원인 판별 attribute()<br/>T / T+P / ? & onset_ts"]
    ATTR --> EST["복원 온도 T_est<br/>reported / gap_thermal / virtual / thermal"]
    CW --> PUB["서명 발행 (det/est, det/alarm)<br/>지연 >15 s 시 ts = 발행 시각"]
    EST --> PUB
```

*Fig. 2. 규약 `v1.6` 및 탐지 엔진 개선(PR #183 `d9a3471`, PR #193 `1e5d1c3`) 기반 실시간 스트리밍 탐지·복원 파이프라인(`detection/binning.py`, `detection/plant_models.py`, `detection/calibrate.py`, `detection/engine.py`, `detection/service.py`).*

### 4.1 10초→UTC 1분 구간 집계, 마감 정책 및 압력 변환

탐지 엔진의 시뮬레이션 모델 스텝은 1분이므로, `MinuteBinner`(`detection/binning.py:46-103`)는 10초 주기로 도착하는 `pwr/tele`와 `env/tele` 메시지를 `ts`(10초 구간 시작 시각) 기준 UTC 1분 구간(`MIN_MS = 60_000 ms`, `TELE_MS = 10_000 ms`, `detection/binning.py:18-19`)으로 모아서 평균낸다.

- **조기 마감 및 최대 90 s 대기(규약 `v1.5`, `detection/binning.py:20, 77-94`)**: 수신 측 무결성 검증이 `(boot, seq)`의 엄격한 증가만 허용하므로, 어떤 노드에서 해당 분의 마지막 슬롯(`last_slot = (m + 1) * MIN_MS - TELE_MS`, 즉 `:50`) 또는 그 이후 표본을 수신했다면 그 분의 이전 표본은 나중에 도착해도 `replay`로 거부된다. 따라서 `pwr`와 `env` 두 노드 모두 `newest[n] >= last_slot`을 만족하고 해당 분이 끝났으면(`m < ended`) **지연 없이 즉시 구간을 닫는다**. 그렇지 않으면 분 종료 후 최대 **`GRACE_MS = 90_000 ms`(90초)**까지 기다린 뒤 닫는다. *(참고: `MinuteBinner.__init__`의 기본 인자 `15_000`은 이전 실험 도구 호환용이며, 실시간 `DetectorService`는 항상 `GRACE_MS = 90_000`을 전달한다; `detection/service.py:113`.)*
- **`late` 표본 수용 및 공백 분 생성(`detection/binning.py:57-75, 88-93`)**: 자기 1분 구간이 닫히기 전에 도착한 `late` 표본은 `ok`와 동일하게 평균에 포함한다. 이미 닫힌 구간은 다시 열지 않으며, 마감 이후 도착한 표본은 버리고 개수(`self.late`)만 센다. 엔진이 연속된 1분 간격을 가정하므로 데이터가 전혀 없는 분도 `None` 값의 빈 구간으로 내보낸다. 가속 재생(`--clock=message`)에서는 노드별 MQTT 도착 속도 차이에 따른 누락을 막기 위해 살아 있는 노드들의 최신 `ts` 중 최솟값을 워터마크로 삼는다(`stall_s = 10.0 s`, `stall_ms = 1,800,000 ms`, `idle_close_s = 30.0 s`; `detection/service.py:113, 188-205`).
- **증발기 온도 → 포화압력 변환(`detection/binning.py:23-32`, `simulation/sim.py:17-24`)**: `env/tele`에 냉매 압력 `P`(kPa)가 있으면 `P / 100.0` [bar]을 사용하고, 없으면 비침습 증발기 배관 온도 `Te`(°C)를 R-134a 2점 근사 포화압력식으로 변환한다:
  $$P_{\text{sat}}(T_e) = \exp\!\left(10.975 - \frac{2705.0}{T_e + 273.15}\right) \;[\text{bar abs}], \qquad T_{\text{sat}}(P) = \frac{2705.0}{10.975 - \ln P} - 273.15 \;[^{\circ}\text{C}]$$
  가상 온도 센서(`PlantVirtual`, 이전 `VirtualTemp`)가 다시 $T_{\text{sat}}(P)$를 입력으로 취하므로 냉매 종류와 무관하게 증발 온도 `Te`를 직접 전달하는 것과 등가이다(`detection/README.md`).

### 4.2 비지도 전력 상태 분류 (`PowerState`)

`PowerState`(`simulation/models.py:16-51`)는 라벨 없이 유효전력 $W$ 시계열에 3-성분 가우시안 혼합 모델(`GaussianMixture(3, random_state=0)`)을 적합하고, 성분 평균의 오름차순으로 `0=idle`(정지), `1=cool`(냉각), `2=defrost`(제상)를 부여한다. 압축기 기동 직후 1~2분의 돌입전력이 제상 히터와 혼동되는 현상을 억제하기 위해 두 단계 후처리를 적용한다.

1. **전력 하한 필터**: 학습 데이터에서 제상으로 분류된 표본 중앙값보다 30 W 이상 낮은 값은 제상에서 제외하고 냉각으로 재분류한다(`def_floor = median(W[s==2]) - 30`, `simulation/models.py:27-31, 36`).
2. **최소 제상 지속 필터**: 연속된 제상 구간 길이가 `min_defrost = 5`분 미만이면 냉각(`1`)으로 보정한다(`simulation/models.py:34, 40-51`). *(실시간 스트리밍에서는 `live_states()`가 끝에서 이어지는 5분 미만의 제상을 일단 제상으로 유지한다; 4.5절 표 3 참고, `detection/engine.py:174-190`.)*

분류 결과로부터 이진 운전 지시변수 $u_k = \mathbb{I}[s_k = 1]$, $d_k = \mathbb{I}[s_k = 2]$, 그리고 상태가 바뀐 뒤 지난 분 수(바뀐 첫 분은 0) $\text{since}_k = \min(\text{경과 분 수}, 600)$을 산출한다(`simulation/models.py:54-61`).

### 4.3 물리-ML 하이브리드 열모델과 가상 온도 센서 (`#183` 개선)

**왜 모델과 임계값을 바꾸었는가.** `simulation/` 기준선 모델을 스트리밍 엔진으로 옮겨 정상 운전 1,000일 오경보를 분석한 결과 세 가지 원인이 확인되었다([#173 원인 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/173#issuecomment-7950715994), `detection/plant_models.py:1-10`, `detection/calibrate.py:46-50`). 첫째, 원본 열모델(`ThermalModel`)은 $k$분에서 $k+1$분으로의 온도 변화를 앞 분($k$)의 운전 상태만으로 설명하였다. 다음 분($k+1$)에 압축기가 꺼지면 온도는 이미 오르는데도 모델은 "아직 냉각 중"으로 학습하게 되며, 이런 표본이 냉각 끝자락에 몰려 보정층이 "냉각이 6분을 넘으면 덜 식는다"고 잘못 익혔다. 그 결과 냉각이 길게 이어지는 제상 직후에 예측이 빗나갔다(실물의 1분 평균에도 앞뒤 두 분의 상태가 섞인다). 둘째, 원본 가상 온도 센서(`VirtualTemp`)는 주변 온도($T_a$)를 입력으로 쓰지 않고 상태 지속 시간으로 온도를 짐작하여, 춥거나 더운 날과 표본이 적은 제상 구간에서 한쪽으로 치우쳤다. 셋째, 원본 임계값 규칙(정상 최댓값 $\times 1.1$)은 보정에 쓴 며칠에 우연히 무엇이 들어갔는지에 크게 흔들려 같은 냉장고도 다시 보정할 때마다 오경보율이 달라졌다. 이에 기준선(`simulation/`)은 그대로 두고 `detection/` 아래에서 두 모델과 임계값 규칙을 교체하였다(`MODEL_VERSION = 2`, `detection/calibrate.py:31, 181`; 표시가 없는 이전 형식 아티팩트도 그대로 실행되나 수정 효과는 없다).

**앞뒤 2분 상태 기반 열모델 (`PlantThermal`, `detection/plant_models.py:27-99`).** $k$분에서 $k+1$분으로의 고내 온도 전이식은 앞뒤 두 분의 운전 상태 $(u_k, d_k)$와 $(u_{k+1}, d_{k+1})$를 모두 사용한다:

$$T_{k+1} = T_k + a(T_{a,k} - T_k) - b_0 u_k - b_1 u_{k+1} + h_0 d_k + h_1 d_{k+1} + \mathbb{I}_{\text{dom}}(k) \cdot g(u_{k+1}, d_{k+1}, \text{since}_{k+1}, u_k, d_k, \text{since}_k, T_{a,k}, T_{a,k} - T_k)$$

- **물리층 $(a, b_0, b_1, h_0, h_1)$**: 절편 없는(`fit_intercept=False`) `HuberRegressor(epsilon=1.35, alpha=0.0, max_iter=500)`로 추정하며, 요약 계수는 $b = b_0 + b_1$, $h = h_0 + h_1$로 저장한다(`detection/plant_models.py:48-49`). 절편을 생략하는 이유는 $T_a - T$가 거의 일정하여 상수항과 단열 손실 계수 $a$가 공선성을 띠기 때문이며, 문 열림처럼 드물고 큰 양의 이상치에 끌리지 않도록 최소제곱 대신 Huber 손실을 사용한다.
- **도메인 제한 ML 보정층 $g(\cdot)$**: 물리층 잔차에 절대오차 손실 기반 `HistGradientBoostingRegressor(loss="absolute_error", max_iter=200, learning_rate=0.05, random_state=0)`을 적합하여 주변 온도에 따른 냉각 효율 변화나 기동 램프 같은 비선형 오차를 보정한다(`detection/plant_models.py:58-59`). 학습 분포를 벗어난 장시간 제상이나 고온 외삽 구간에서 트리 보정기가 왜곡된 값을 내는 것을 막기 위해 원본과 동일한 도메인 게이트를 둔다(`detection/plant_models.py:52-55, 70-73`):
  $$\mathbb{I}_{\text{dom}}(k) = \mathbb{I}\!\left[q_{0.005} \le T_{a,k} - T_k \le q_{0.995} \;\land\; \text{since}_{k+1} \le \text{since}_{\max}(s_{k+1})\right]$$
  여기서 $[q_{0.005}, q_{0.995}]$는 학습 데이터의 $T_a - T$ 분위수 범위이고, $\text{since}_{\max}(s_{k+1})$은 다음 분 상태별 학습 최대 지속시간이다. 게이트 밖에서는 보정층을 0으로 차단하고 해석 가능한 물리층만 사용한다. 탐지기용 `PlantThermal`에는 부트스트랩(`fit_bootstrap`)을 두지 않는다(`detection/plant_models.py:98-99`). *(원본 `simulation/models.py`의 `ThermalModel`은 단일 분 상태 $(u_k, d_k)$와 `block=360`·`n_boot=30` 부트스트랩을 유지한다.)*

**주변 온도·선형 기저 기반 가상 온도 센서 (`PlantVirtual`, `detection/plant_models.py:137-171`).** 압력(증발기 포화온도 $T_s = T_{\text{sat}}(P)$)에서 고내 온도로 가는 큰 흐름은 상태별 계수가 다른 **선형식(`Ridge`)**으로 먼저 맞추고, 남은 잔차를 **트리 보정층(`HistGradientBoostingRegressor`)**으로 학습한다(`uses_ambient = True`, `LAGS = 5`, `CONTEXT = 5`). 먼저 상태별 공통 입력 벡터를 다음과 같이 정의한다(`detection/plant_models.py:146-152`):

$$\mathbf{c}_k = \left[1,\; T_{s,k}, T_{s,k-1}, \dots, T_{s,k-5},\; T_{a,k},\; u_{k-1}, \dots, u_{k-5},\; d_{k-1}, \dots, d_{k-5}\right]$$

과거 값이 결측(`NaN`)인 지연항은 그다음 분의 값으로 메운다(`lagged()`, `detection/plant_models.py:102-110`). 현재 상태($1 - u_k - d_k$: 정지, $u_k$: 냉각, $d_k$: 제상)별로 서로 다른 선형 계수를 적용한 기저 예측에 주변 온도 $T_{a,k}$를 포함한 8개 특징의 트리 잔차 보정 $m(\cdot)$을 더한다(`detection/plant_models.py:154-171`):

$$\hat{T}_{v,k} = \bigl[(1 - u_k - d_k)\mathbf{c}_k,\; u_k \mathbf{c}_k,\; d_k \mathbf{c}_k\bigr]\,\boldsymbol{\beta} + m\!\left(T_{s,k}, T_{s,k-1}, T_{s,k-3}, T_{s,k}-T_{s,k-3}, u_k, d_k, \text{since}_k, T_{a,k}\right)$$

여기서 선형 기저 계수 $\boldsymbol{\beta}$는 `Ridge(alpha=1.0, fit_intercept=False)`로 추정하고, $m(\cdot)$은 선형 잔차 $T - \hat{T}_{\text{base}}$에 `HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=0)`을 적합한다(`detection/plant_models.py:162-164`). 현재 분의 압력 $P_k$가 결측이면 추정 근거가 없으므로 출력은 `NaN`이다(`detection/plant_models.py:168-170`). 스트리밍 엔진에서는 지연 특징(`CONTEXT = 5`분)을 포함해 필요한 마지막 구간만 국소 계산하며, 첫 5분은 지연값이 모자라 추정하지 않는다(`detection/engine.py:202, 368-379`).

**보정 데이터 (`simulation/config.py:96`, `detection/calibrate.py:110-173`).** 시뮬레이션 기본 보정은 냉장고별 학습 10일, 검증 30일(2일×15회), 보정 20일(2일×10회)을 사용하며(`--quick`: 4/8/4일), 실측 CSV(`calibrate --csv`)는 최소 **4일** 이상이 필요하고 앞 40%를 학습, 나머지를 1일 단위로 검증:보정 2:1로 분할한다. 결측 보간 한도는 `GAP_FILL_MIN = 10`분(`T`·`P` 선형 보간, `W`·`Ta` 직전 값)이며 초과 시 학습을 거부한다.

### 4.4 강건 CUSUM, 임계값 규칙, 결측·두절 대응, 원인 판별 및 온도 복원

**탐지 모듈 및 점수화 (`simulation/detect.py:8-115`, `simulation/config.py:90-98`, `detection/engine.py:39-45, 463-482`).** 최종 엔진(`FINAL_MODULES`)은 8개 모듈을 병행 운용한다: 점별 판정 4종(`POINTWISE`: `z_T`, `z_P`, `maha`, `virtual_pt`)과 누적합(CUSUM) [[6](https://doi.org/10.1093/biomet/41.1-2.100)] 4종(`cusum_T`, `virtual`, `thermal`, `switch`). 여기서 `thermal`은 $T_t - \hat{T}_{t|t-H}$($H = \text{WINDOW\_H} = 30$분 개루프 예측), `switch`는 전력으로 포착한 정지↔냉각 전환 직전 보고 온도와 학습 평균 전환 온도(`art["switch_T"]`)의 차이며, `thermal_P`와 `switch_P`는 원인 판별 전용 보조 신호다.

각 원신호 $x_t$는 검증 정상 데이터에서 구한 중앙값과 MAD 기반 척도 $\sigma = \max(1.4826 \cdot \text{median}(|x - \text{med}|), 10^{-6})$으로 표준화한다(`simulation/detect.py:8-12`). 단, `ONE_SIDED_LOW = {"thermal", "thermal_P"}`는 조용한 현장에서 척도가 과도하게 작아져 임계값이 비대해지는 것을 막기 위해 하한 **`THERMAL_SCALE_FLOOR = 0.2` °C**를 적용한다(`simulation/config.py:98`, `simulation/detect.py:93-97`). 점별 모듈은 $|z_t|$(`NaN`이면 0)를 점수로 쓰며, CUSUM 모듈은 `NaN`에서 누적값을 유지하고 유효 시점에서 $z_c = \text{clip}(z_t, -Z_{\text{CLIP}}, Z_{\text{CLIP}})$ ($Z_{\text{CLIP}} = 4.0$)으로 다음 점화식을 갱신한다:
$$S^+_t = \max(0, S^+_{t-1} + z_c - k), \qquad S^-_t = \max(0, S^-_{t-1} - z_c - k)$$
문 열림은 항상 실제 온도를 예측보다 높이므로 `thermal`·`thermal_P`는 여유값 **$k = 2.0$**으로 과열 은폐 방향($S^-_t$)만 단측 누적하고, 나머지 CUSUM 모듈은 **$k = \text{CUSUM\_K} = 1.0$**으로 $\max(S^+_t, S^-_t)$를 출력한다(`simulation/detect.py:78, 102-106`, `detection/engine.py:475-481`). 처음 `WINDOW_H = 30`분은 예열 구간으로 점수만 갱신하고 경보를 억제한다(`detection/engine.py:348-351`).

**임계값 규칙 (`#183` 개선, `detection/calibrate.py:26-58, 102`).** 원본(`simulation/step2_train.py:79`)은 정상 최댓값 $\times 1.1$만 사용하였으나, `#183`에서는 검증(`va`)과 보정(`ca`) 정상 구간별 최댓값 $M_{k,j}$(예열 `H = 30`분 제외)를 모아 다음 세 값 중 가장 큰 값을 모듈 $k$의 임계값으로 쓴다:

$$\text{thr}_k = \max\!\left(\text{THR\_MARGIN} \cdot \max_j M_{k,j},\;\; \text{yearly\_level}(M_k, \bar{D}),\;\; \text{THR\_FLOOR}_k\right)$$

- **여유 배수**: `THR_MARGIN = 1.1`(`simulation/config.py:93`).
- **검벨 분포 기반 1년 1회 수준(`yearly_level`, `detection/calibrate.py:27-28, 38-43`)**: 구간 평균 길이 $\bar{D}$일과 구간별 최댓값 $M_k$에 적률법으로 검벨(Gumbel) 분포를 적합해, `ALARM_YEARS = 1.0`년마다 모듈 하나당 평균 한 번쯤 넘는 수준을 산출한다(모듈이 8개면 합쳐서 한 해 약 8회 수준):
  $$\beta = \frac{s_M \sqrt{6}}{\pi}, \qquad \mu = \bar{M} - \gamma \beta, \qquad p = 1 - \min\!\left(\frac{\bar{D}}{365 \cdot \text{ALARM\_YEARS}},\; 0.5\right), \qquad \text{yearly\_level} = \mu - \beta \ln(-\ln p)$$
  여기서 $s_M$은 표본 표준편차(`ddof=1`), $\gamma$는 오일러 상수(`np.euler_gamma`)이다. 정상 구간 수가 `MIN_BLOCKS = 4` 미만이면 분포를 맞추지 않고 0.0을 돌려준다(`detection/calibrate.py:56`).
- **누적 점수 최소값(`THR_FLOOR`, `detection/calibrate.py:30`)**: 정상 자료 점수가 모두 0에 가까워 임계값이 0에 수렴하는 것을 막기 위해 `{"thermal": 2.0, "thermal_P": 2.0, "cusum_T": 3.0, "virtual": 3.0, "switch": 3.0, "switch_P": 3.0}`을 하한으로 둔다.

**온도·압력 및 전력이 빠졌을 때의 범위 판단 (`#124`, `#183`, `#190`, `detection/plant_models.py:113-134`, `detection/engine.py:111-190, 322-334, 382-425, 448-459`).** 결측 분을 단일 값으로 단정하면 오경보가 나므로, 가능한 경로와 운전 상태의 범위를 계산해 보고 온도가 그 범위를 벗어난 만큼만 잔차로 삼는다(`_outside()`).

- **압력(`P`) 결측 (`possible_pressures()`, `detection/plant_models.py:113-134`)**: `PlantVirtual`은 최근 6분(`CONTEXT = 5`)의 압력을 사용한다. 그 사이에 압력이 빠졌고 현재 압력(`P[t]`)이 존재하면, 운전 상태가 그대로인 동안 압력이 앞값에서 뒷값으로 한 방향으로 변한다고 보고 바뀌는 분만 달리한 후보 압력 경로를 모두 만든다(선형 기저의 최댓값·최솟값은 한 번에 바뀌는 경로에서 나오며, 트리 보정층까지 더한 값에서는 어림이다). 상태가 바뀌는 사이에 빠졌거나 5분 이상 빠졌으면(`right - left > max_gap`, `max_gap = HIDDEN_CYCLE_MIN = 5`, 즉 결측 구간이 5분 이상) 냉각 끝 최저 압력처럼 앞뒤 값 밖으로 나갔다가 돌아올 수 있어 판단하지 않고(`NaN`), 압력이 5분 이어진 뒤에 검사가 돌아온다. 상태가 그대로인 채 1~4분 빠진 경우에는 즉시 범위로 검사한다.
- **전력(`W`) 결측 (`possible_states()`, `_open_loop_range()`, `_virtual_range()`)**: 두절 앞뒤 상태가 같고 결측 길이가 **`HIDDEN_CYCLE_MIN = 5`분** 미만이면 중간에 다른 상태가 끼어들기 어렵다고 보아 기존 상태를 유지하지만, 그 이상이거나 미종료 두절이면 가능한 최다 냉각(`cold`: `1=cool`)과 최소 냉각(`warm`: 제상 인접 시 `2`, 아니면 `0=idle`) 두 가설을 만든다.
  - `thermal`, `thermal_P`: 창 `[t-H, t + two_minutes)`에 전력 결측(`W_miss > 0`)이 있으면(2분 상태 모델은 현재 분 `t`도 포함; `detection/engine.py:326`) 두 가설 경로를 30분 개루프 굴림하여 `[lo, hi]` 안이면 판단을 보류(`NaN`, CUSUM 유지)하고 벗어나면 가까운 경계를 예측값으로 쓴다.
  - `virtual`, `virtual_pt`: 최근 30분에 전력 결측이 있거나 최근 6분에 압력 결측이 있으면(`detection/engine.py:323`) 가능한 운전 상태와 가능한 압력 경로의 모든 조합으로 추정 범위를 구한다(`detection/engine.py:382-407`). 범위 안이면 판단을 미루고(`NaN`, 누적 점수 유지) 짧게 막아 점수를 깎는 공격을 억제한다. 다만 **전력이 5분(`HIDDEN_CYCLE_MIN`) 이상 연속으로 끊겼을 때만** 보고 온도를 범위 안으로 잘라(`np.clip`) 어긋남을 0으로 두고 누적 점수를 줄인다(긴 두절 중 경계 부근 오차가 쌓여 나는 오경보 방지; 5분 끊기면 `power_lost`가 따로 울린다).
  - **두절 중의 제상 (`#190`, `detection/calibrate.py:61-73, 97, 200-205`, `detection/engine.py:50-52, 111-190, 397-425`)**: 제상 중에는 압력이 올라가 제상인 줄 모르면 온도를 최대 약 1 °C 높게 추정하므로, 전력이 빠진 동안 제상이 있었을 경우도 가능한 온도 범위에 넣는다.
    - *숨은 제상 가정*: `defrost_paths()`가 지금 이어지거나 최근 `5`분(`CONTEXT`) 안에 끝난 제상 구간(끝난 제상은 `5`분 이상, 이어지는 제상은 `1`분 이상)을 하나씩 가정해 전력을 받은 분과 모순되지 않는 경로만 남긴다. 두절 앞뒤에서 제상의 일부가 실제로 보인 경우(`seen`)와 통째로 가려진 경우(`guess`)를 구분하며, `seen`이 있으면 바로 앞뒤에 또 숨은 제상이 있었다고 보지 않는다.
    - *악용 방지 인정 조건*: `calibrate`가 이어진 정상 자료에서 배운 가장 짧은 제상 주기(`every`)와 가장 긴 길이(`length`)를 `art["defrost"]`에 저장한다(제상을 두 번 이상 못 보았거나 주기가 길이의 2배 이하면 미사용). 추측한 제상(`guess`)은 **보고 온도가 추정 범위 하한보다 낮을 때만**(어긋남이 `virtual_pt` 임계값의 `DEFROST_GUESS = 0.75`배를 넘고 제상 가정의 하한이 더 낮을 때) 의심하며, **`_defrost_due()`가 배운 주기의 `90%`(`DEFROST_EARLY = 0.9`)가 지났을 때, 한 주기에 한 번, `제상 길이 + 5분` 동안만** 인정한다(켠 뒤 제상을 본 적이 없으면 첫 한 번은 주기를 기다리지 않는다). 두절 앞뒤에서 일부가 보인 `seen`은 이 제한 없이 범위에 넣는다. *(제한 없이 인정하면 개발용 시험에서 전력을 완전히 막은 `drift` 탐지가 `6/6`에서 `1/6`으로 떨어졌다; `detection/README.md`.)*
    - *가려져 짧게 보인 제상*: `cut_defrosts()`가 두절과 맞닿아 `5`분보다 짧게 보인 제상 분을 기동 전류로 바꾸지 않고 제상으로 유지한다(기동 전류가 `def_floor`를 넘는 장비에서는 두절과 맞닿은 기동도 제상으로 읽음; `detection/engine.py:159-190`). 주기 정보가 없는 이전 아티팩트도 실행되나 숨은 제상은 따지지 않으며, 전력이 빠지지 않은 기록에서는 새 코드가 실행되지 않는다.
  - `switch`, `switch_P`: 판단 대상 분 `s`(대개 현재 분 `t`, 늦게 밝혀진 기동은 기동 분 `i`)부터 현재까지 전력 결측이 맞닿아 있으면(`miss[s - 1:t + 1].any()`, `detection/engine.py:333-334`) 판정에서 제외한다.

**채널 두절 감시 (`ChannelWatch`, `detection/engine.py:561-565, 568-642`).** `power_lost`(전력 `W` 감시)와 `env_lost`(표시 온도 `T` 감시)는 위변조 경보와 독립적으로 동작한다. 연속 **`5`분**(`POWER_LOST_MIN = ENV_LOST_MIN = 5`) 이상 값이 없거나, 간헐 방해를 포착하기 위해 최근 **`30`분(`POWER_LOST_WINDOW`) 중 `15`분(`POWER_LOST_IN_WINDOW`) 이상** 값이 없으면 `start`를 발행한다(`onset_ts` = 최초 결측 분, `sensors = "?"`). 끝 조건(규약 `v1.6`)은 **기준(기본 `5`분) 연속으로 값이 들어왔고 최근 `30`분 중 없는 분이 `5`분 이하(`LOST_END_IN_WINDOW = 5`)일 때**이며, `end`를 보낸 뒤에도 최근 `30`분 기록(`recent`)은 지우지 않는다. 그래서 기본값 기준 한 번 `6`분 이상 끊겼으면 복구 `25`분째에, `5`분 끊겼으면 `5`분째에 `end`가 나간다. 탐지기 프로세스가 꺼져 있던 재시작 공백(`outage=True`)은 두절로 세거나 해제하지 않는다.

**조작 시작 추정, 원인 판별 및 복원 온도 `T_est` (`simulation/detect.py:118-151`, `detection/engine.py:485-558`).** 점별 모듈(`z_T`, `z_P`, `maha`, `virtual_pt`)의 `onset_ts`는 경보 발생 분이며, CUSUM 모듈은 점수가 직전에 0이었던 마지막 분까지 역추적한다. 원인 판별 `attribute()`는 구간 내 절대 표준화 잔차 평균을 임계값 **`attr_limit = 2.0`**(`detection/calibrate.py:101`)과 비교해 ① 보고 온도 `T`, ② 가상 온도 `Tv`, ③ 전력 기반 열모델의 3중 정합성으로 조작 범위를 결정한다:

- ① $\ne$ ②, ② $=$ ③ → **`"T"`** (온도 센서 단독 위조)
- ① $\ne$ ②, ② $\ne$ ③ 또는 ① $=$ ②, ① $\ne$ ③ → **`"T+P"`** (온도·압력 동시 또는 일관 위조)
- 그 외 → **`"?"`**

이에 따라 `T_est`는 ① 경보 없음·`T` 존재 시 보고값(`reported`), ② 경보 없음·`T` 결측 시 직전 보고값에서 열모델 굴림(`gap_thermal`), ③ 경보·원인 `"T"` 또는 `"?"` 시 가상 온도 센서(`virtual`; 단, 압력이 빠져 `Tv`가 `NaN`이면 열모델로 대체), ④ 경보·원인 `"T+P"` 시 추정 시작 직전 값에서 전력 기반 열모델 굴림(`thermal`)으로 복원한다(`detection/engine.py:539-558`).

### 4.5 배치 기준선 대비 실시간 스트리밍의 구조적 차이 및 서비스 운영

표 3은 배치 기준선(`simulation/`)과 실시간 스트리밍 엔진(`detection/`)의 구조적 차이와 구현된 운영 메커니즘을 요약한다.

**Table 3. 배치 기준선(`simulation/`) 대비 실시간 스트리밍 엔진(`detection/`)의 구조적·설계 비교**

| 비교 항목 | 배치 기준선 (`simulation/`) | 실시간 스트리밍 엔진 (`detection/`) | 근거 파일 |
| --- | --- | --- | --- |
| **실행 단위 및 인과성** | 에피소드 전체 시계열 일괄 입력(비인과). `PowerState.predict()`의 5분 미만 제상 보정이 미래 시점을 참조 | 1분 구간 순차 처리(인과적). `live_states()`가 끝의 5분 미만 제상과 두절과 맞닿은 짧은 제상을 제상으로 유지하고, 나중에 짧은 기동으로 밝혀지면 그때 `switch`를 검사(`#174`, `#190`) | `detection/engine.py:7-10, 159-190`, `simulation/models.py:34-51` |
| **모델·임계값 규칙** | 단일 분 상태 `ThermalModel`, `Ta` 없는 트리 `VirtualTemp`, 최댓값 $\times 1.1$ | 앞뒤 2분 상태 `PlantThermal`, `Ta`+선형 기저 `PlantVirtual`(`CONTEXT=5`), `max(최댓값×1.1, 검벨 1년 수준, THR_FLOOR)` (`MODEL_VERSION=2`; `calibrate`가 제상 주기·길이를 `art["defrost"]`에 저장; 이전 형식 아티팩트는 호환 유지, `#183`, `#190`) | `detection/plant_models.py:27-171`, `detection/calibrate.py:26-73, 97` |
| **구간 집계·지연 처리** | 이상적 1분 표본 전제 | 10초→UTC 1분 평균, 양 노드 완료 시 즉시 / 미완료 시 최대 `90 s` 대기, 마감 전 `late` 수용 | `detection/binning.py:20, 77-94` |
| **전력·압력 결측 처리** | 결측 없음 전제 | `W` 결측 시 직전 값 유지(복원), `thermal`은 `[t-H, t+two_minutes)` 범위 검사(`HIDDEN_CYCLE_MIN=5분`), `P` 결측(상태 동일·1~4분) 및 `W` 결측은 `virtual`/`virtual_pt` 범위 판단(5분 이상 연속 `W` 두절 시에만 점수 감쇠), 두절 중 제상은 `defrost_paths()`로 관측과 맞는 경로를 가정하고 통째로 가려진 제상은 보고 온도가 범위 하한보다 낮을 때만 주기 90%·한 주기에 한 번·길이+5분 조건으로 인정(`#190`), `switch`는 인접 전환 생략, 경보 중 `Tv` 결측 시 `thermal` 복원 전환 | `detection/plant_models.py:113-134`, `detection/engine.py:50-52, 111-190, 322-334, 382-425, 448-459, 539-545` |
| **채널 두절 경보** | 없음 | `power_lost`·`env_lost` 별도 발행(시작: 연속 5분 또는 30분 중 15분 이상; 끝 v1.6: 5분 연속 수신·최근 30분 결측 5분 이하, `recent` 유지), 재시작 공백 제외 | `detection/engine.py:561-565, 568-642` |
| **원인 판별 구간** | `[경보 시점, 에피소드 끝]` 1회 판정 | 시작 시 `[추정 시작, 지금]`, 유지 중 매분 `[경보 시점, 지금]` 재판정(`end` 이벤트가 최종) | `detection/engine.py:11-12, 510-537` |
| **버퍼·예열·재시작 복원** | 전체 구간 메모리 보관, 예열(`[WINDOW_H:]`) 후평가 | 링 버퍼(`buffer_min=1440`, 하한 `640`), 예열 `30`분; `STATE_VERSION=2` 상태 파일(`artifact_id` 지문 검증, `hidden_defrost` 포함·검사, 최대 공백 `30`분·역행 `2`분 이내 이어 쓰기; 아티팩트 재보정 시 예열 30분부터 시작) | `detection/engine.py:53-54, 193-278`, `detection/service.py:22-24, 274-292` |
| **발행 `ts` 규칙** | 해당 없음 | 구간 끝 시각(`bin_ts + 60 s`); 대기 지연 `>15 s`(`BACKDATE_MAX_MS`) 시 발행 시각 사용, 동시 발행 `+1 ms` | `detection/service.py:23, 330, 336-347` |
| **정합성·성능 참고** | 기준선 | 단위 회귀 테스트(`test_engine_regression.py`)로 원신호 8종(`z_T`, `z_P`, `maha`, `virtual`, `thermal`, `thermal_P`, `switch`, `switch_P`)의 시점 절단 배치와 일치성 검증(제상 시작 직후 4분과 늦은 기동 판정 제외); 1분 처리 시간(`Ryzen 5 7500F`, Windows 11, Python 3.12, scikit-learn 1.9.1, 24시간 버퍼)은 새 엔진(`#183`) **약 6 ms**(중앙값 6.3 ms, 95백분위 7.0 ms; 200분 측정), 최근 30분 압력·전력 결측 시 **약 9 ms**(중앙값 9.1 ms, 95백분위 11.9 ms; 100분 측정). *(참고: 이전 모델 최적화 측정은 원래 36.5 ms → 빠른 트리 6.7 ms / 95백분위 9.3 ms, [#176](https://github.com/Jakpae/blood-fridge-testbed/pull/176); `Raspberry Pi 5` `(미측정)`)* | `detection/README.md` (`#183`) |

운영 상의 알려진 한계로서, 공격이 종료된 뒤에도 `switch` 등 일부 CUSUM 점수는 다음 상태 전환 시점까지 값을 유지하여 경보가 자동 해제되지 않을 수 있으며, 재시작 공백 중 종료된 경보의 `end` 이벤트는 발행되지 않고 재시작 직후 `det/est`의 `alarm=false`로만 확인된다(`detection/README.md`). 또한 90초 최대 대기 시간(`GRACE_MS`)은 현 실험 지연 분포 기준의 초기 설계값이며, 실제 현장 망에서는 재조정이 필요하다.

---

## 5. 실험 결과 (Experimental Results)

본 장은 소프트웨어 에뮬레이터(`emulator/`), 로컬 격리망 Mosquitto 브로커, 실시간 탐지 엔진(`detection/`)을 활용해 수행한 1차 평가 결과를 보고한다. **엔진 버전 분리 원칙**에 따라 **5.3~5.5절은 [#174](https://github.com/Jakpae/blood-fridge-testbed/pull/174) 수정 전 엔진**, **5.6절의 "고친 뒤" 60일 값은 `#174`(`main` `94cdfce`) 실시간 엔진**(1,000일 값은 같은 모델의 배치 계산으로 별도 구분), **5.7절의 표 13~15와 표 14의 B-09·실시간 재채점·정상 1,000일은 열모델·가상 센서·임계값·결측 범위 판단을 고친 PR #183(`d9a3471`; B-09·실시간 재채점은 커밋 `78a271f`)**, **5.7절의 표 16~20은 두절 중 제상 오경보를 고친 `#190`(PR #193 `1e5d1c3`; 표 18~20 B-09 재측정은 `main` `bc97287`)**, **5.8절(가상 냉장고 8대)과 5.9절(C-06 PC 측정)은 `#190` 엔진(5.8절은 `main` `98598bf`)**의 결과이다. **표 14의 B-09 값, 실시간 재채점, 정상 1,000일 결과는 `#183` 엔진의 값이며, 정상 1,000일은 `#190` 엔진으로 다시 재지 않았다**(B-09를 `#190`으로 다시 잰 결과는 표 18~20에 따로 적으며, 저장한 실시간 기록 1,645회 재채점은 `#190` 엔진으로도 `#183`과 모든 값이 같았고 전력이 빠지지 않은 기록의 탐지·지연·오경보·복원 오차는 `#183`과 `#190`이 같다). 같은 시드·같은 조건에서 엔진만 다름이 확실한 표(표 11·12, 표 13, 표 14, 표 16, 표 17, 표 18~20) 말고는 서로 다른 엔진의 결과를 한 표에 섞지 않으며, 서로 다른 시드 조건의 오경보 건수를 백분율 감소로 비교하지 않는다. 표 13의 "이전"은 `#174` 엔진, 표 14와 실시간 재채점의 "이전"은 `#174` 수정 전 엔진, 표 16~20의 "이전"은 `#183` 엔진이므로 차이를 해석할 때 구분한다. 모든 수치는 지정된 출처에서만 인용하고 출처 링크를 병기한다.

**통계 방법 및 계획과의 차이.** [`experiment-design.md`](experiment-design.md) 4.2절(D5, 2026-12-20)에서 계획한 비모수 검정(Friedman, Wilcoxon, Cochran's Q, McNemar, Kruskal-Wallis, Mann-Whitney)과 Holm-Bonferroni 다중비교 보정은 저장소(`network/`, `detection/`)에 계산 코드가 없으며 실제로 수행하지 않았다. 본 장에서 실제로 사용한 방법은 ① EXP-A: 결정적 `verify()` 일치 건수 보고(신뢰구간 없음; 4.1절 8종 × 100회 계획 대신 거부 대상 12종 × 100회 + `late_control` 100건 + 정상 2,207건, 변경 이유 미기록), ② EXP-C: `network/experiments/expc.py`의 `paired_summary`(같은 회차 중앙값끼리 뺀 짝지은 차이의 중앙값과 회차 단위 10,000회 부트스트랩 95% 구간, 다중비교 보정 없음; 설계 4.1절의 5회 반복 대신 [PR #171](https://github.com/Jakpae/blood-fridge-testbed/pull/171) 이후 시드마다 30회차로 실행했으며 변경 이유는 따로 기록하지 않았다), ③ EXP-B(B-09): [#137](https://github.com/Jakpae/blood-fridge-testbed/issues/137) 비열등 기준(손실 때문에 놓친 비율의 단측 95% 정확 상한 5%p 이하 및 같은 시드끼리 짝지은 지연 차이의 **100,000회** 부트스트랩 95% 구간 — 계획 10,000회와 다름, [#8 B-09 재측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7946068929) 확인·`#190` 재측정 판정 스크립트 동일·`#183`은 같은 기준으로 이전 133·93·54 재현 확인 — 상한 1분 이하, 280개 판정에 **다중비교 보정 없음**; 차이가 없다는 검정 결과는 비열등의 증거가 아니므로 비열등 한계로 판정)이다. 이 기록은 결과를 본 뒤에 정리한 것이다([`experiment-design.md`](experiment-design.md) 4.2절 "계획과 달라진 점").

### 5.1 공격 메시지 검증 (EXP-A)

수신 측 무결성 검증 함수의 판정 일관성을 확인하기 위해 `127.0.0.1`의 테스트용 Mosquitto 브로커를 거쳐, 수집기와 동일한 `verify()` 함수에 **거부해야 할 메시지 12종(공격 10종 + 시계가 틀어진 노드 2종)**을 각각 100회씩 무작위 순서로 전송하고 정상 표본 및 지연 대조군(`late_control`)을 섞어 시험하였다([루트 README](../../README.md), [PR #163](https://github.com/Jakpae/blood-fridge-testbed/pull/163), [PR #167](https://github.com/Jakpae/blood-fridge-testbed/pull/167)).

**Table 4. EXP-A 공격 메시지 및 대조군 판정 결과 ([루트 README](../../README.md), [PR #163](https://github.com/Jakpae/blood-fridge-testbed/pull/163), [PR #167](https://github.com/Jakpae/blood-fridge-testbed/pull/167))**

| 구분 | 대상 | 회차 / 건수 | 판정 결과 | 출처 |
| --- | --- | :---: | --- | --- |
| **거부 대상 (12종)** | 공격 10종(`no_signature`, `no_tag`, `bad_json`, `non_ascii_tag`, `forged_signature`, `id_spoof`, `unknown_node`, `replay`, `boot_rewind`, `stale_replay`) + 시계 이상 노드 2종(`future_ts`, `past_stale`) | 각 100회 | 12종 모두 100/100 기대 판정(`malformed`, `auth_fail`, `id_mismatch`, `unknown_node`, `replay`, `stale`, `future`)으로 거부 | [루트 README](../../README.md), [PR #163](https://github.com/Jakpae/blood-fridge-testbed/pull/163), [PR #167](https://github.com/Jakpae/blood-fridge-testbed/pull/167) |
| **지연 대조군** | `late_control` (순서대로 전송한 60~120초 늦은 정상 표본) | 100건 | 100/100 거부하지 않고 `late`로 수용 | [루트 README](../../README.md), [PR #167](https://github.com/Jakpae/blood-fridge-testbed/pull/167) |
| **정상 대조군** | 사이사이 전송한 정상 표본 | 2,207건 | 2,207/2,207 `ok`로 수용 | [루트 README](../../README.md), [PR #167](https://github.com/Jakpae/blood-fridge-testbed/pull/167) |

- **해석 주의**: `verify()` 검증 함수에는 무작위 요인이 없는 결정적(deterministic) 로직이다. 따라서 위 결과는 **시험한 경로가 매번 같은 판정을 냈음을 확인한 것**일 뿐, 확률적 "공격 차단율 100%"가 아니며 통계적 신뢰구간도 붙이지 않는다([루트 README](../../README.md)).
- **미포함 항목**: 순서가 뒤바뀐 늦은 표본, 중간자 변조(`A-09`), 브로커 ACL 차단, TLS 경로, 수집기 재시작 직후 재전송은 본 반복 실험에 포함하지 않았다([루트 README](../../README.md)).

### 5.2 보안 전송 비용 (EXP-C)

네 가지 보안 전송 모드(평문, 서명, TLS, 서명+TLS)의 오버헤드를 동일 하드웨어(Apple M1 맥북, Docker ARM64 Linux CPU 1개, 외부 네트워크 없음, Mosquitto 2.0.11, 코드 `main` `62c9a9c`([#171](https://github.com/Jakpae/blood-fridge-testbed/pull/171)), 2026-12-22 13:24~13:26 KST)에서 측정하였다([#8 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7937126549)). 시드 3개(2026·2027·2028)마다 모드별 루프백 QoS 1 한 건씩 전송 1,000건 × 30회차(30,000건)와 재연결 50회를 측정하였다. 다른 PC에서 잰 첫 측정([#162](https://github.com/Jakpae/blood-fridge-testbed/pull/162))의 값과는 섞지 않는다.

**Table 5. 보안 모드별 페이로드 및 전송 지연 (M1 맥북, 시드 3개 범위, [#8 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7937126549))**

| 모드 | 페이로드 | 전송 지연 중앙값 범위 (ms) | p99 범위 (ms) |
| --- | :---: | :---: | :---: |
| 평문 | 111 B | 0.119~0.120 | 0.209~0.244 |
| 서명 | 216 B | 0.141~0.146 | 0.231~0.290 |
| TLS | 111 B | 0.126~0.129 | 0.235~0.275 |
| 서명+TLS | 216 B | 0.142~0.145 | 0.247~0.311 |

**Table 6. 평문 대비 회차별 중앙값 차이 및 복원추출 95% 구간 (M1 맥북, ms, [#8 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7937126549))**

| 비교 항목 | 시드 2026 | 시드 2027 | 시드 2028 |
| --- | :---: | :---: | :---: |
| 서명, 전송 | 0.024 [0.021, 0.027] | 0.031 [0.025, 0.043] | 0.023 [0.021, 0.025] |
| TLS, 전송 | 0.009 [0.005, 0.011] | 0.004 [0.001, 0.009] | 0.006 [0.004, 0.009] |
| 서명+TLS, 전송 | 0.027 [0.021, 0.030] | 0.022 [0.020, 0.026] | 0.022 [0.017, 0.027] |
| TLS, 새 연결 (50회) | 1.257 [1.242, 1.291] | 1.223 [1.205, 1.229] | 1.230 [1.199, 1.234] |
| 서명+TLS, 새 연결 (50회) | 1.256 [1.239, 1.291] | 1.218 [1.193, 1.230] | 1.204 [1.181, 1.218] |

- 서명은 전송 지연을 약 0.02~0.03 ms 늘렸고, TLS는 새 연결 수립 시간을 약 1.2 ms 늘렸다([#8 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7937126549)).
- 서명과 서명+TLS의 전송 지연 차이, 그리고 서명의 새 연결 시간 차이는 모두 세 시드에서 95% 구간이 0을 포함하여 구분되지 않았다([#8 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7937126549)).
- 드물게 전송 한 건이 8~27 ms 걸린 사례가 평문을 포함한 모든 모드에서 관찰됐으나 원인은 확인하지 못했다. 측정 중 맥북 전체 CPU 사용률은 평균 26.8%(88초, 측정 부하 포함·타 앱 몫 미분리)였다([#8 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7937126549)).

### 5.3 실시간 손실·짧은 지연 (B-00~B-05, B-07, 수정 전 엔진)

MQTT QoS 1 실시간 전송(회차당 330분, 전송 코드 `main` `52fe091`, 채점 `main` `62c9a9c` — **[#174](https://github.com/Jakpae/blood-fridge-testbed/pull/174)로 고치기 전 엔진**)으로 손실 1~20%와 지연 50~1,000 ms 조건을 평가하였다([#8 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7949900460)). 계획한 1,290회 중 **1,285회를 채점**하였다. 빠진 5회(B-01 `none` 2030, B-02 `defrost_replay` 2033, B-03 `multi` 2033·`defrost_replay` 2036·`none` 2050)는 330분 전송 종료 시 paho MQTT 라이브러리(`loop_stop`) 오류로 기록을 저장하지 못했으며 다시 돌리지 않았다([#8 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7949900460)).

**Table 7. 실시간 입력 조건별 탐지/회차 및 B-00 무손실과의 일치 여부 (`#174` 수정 전 엔진, [#8 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7949900460))**

| 조건 | 채널 | `offset` | `multi` | `defrost_replay` | `compoff_replay` | B-00과 다른 회차 |
| --- | --- | :---: | :---: | :---: | :---: | :---: |
| B-00 무손실 | – | 29/30 | 29/30 | 29/30 | 30/30 | – |
| B-01 손실 1% | 온도 | 29/30 | 29/30 | 29/30 | 30/30 | 0/120 |
| B-02 손실 5% | 온도 | 29/30 | 29/30 | 28/29 | 30/30 | 0/119 |
| B-03 손실 10% | 온도 | 29/30 | 28/29 | 28/29 | 30/30 | 0/118 |
| B-04 손실 20% | 온도 | 29/30 | 29/30 | 29/30 | 30/30 | 0/120 |
| B-07 손실 5·10·20% (각각) | 온도+전력 | – | – | 29/30 | 30/30 | 0/180 |
| B-05 지연 50·200·1,000 ms (각각) | 온도 | – | – | 29/30 | 30/30 | 0/180 |

- 같은 시드로 짝지은 공격 **837회 모두** 무손실(B-00)과 탐지 여부, 탐지 지연(분), 오경보 수, 온도 복원 오차가 같았다([#8 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7949900460)). 저장 후 재집계(`stored`)도 탐지 여부와 탐지 지연이 같았다.
- 잃은 패킷은 TCP/QoS 1 재전송으로 모두 도착해 유실은 0건이었고, `late`는 B-07 20%의 3건뿐이었으며 빠진 분과 두절 경보도 없었다. 늘어난 알림 지연은 평균 0.02분 이하(최대: 지연 1,000 ms 조건)였고, 2묶음에서 PC 부하로 생긴 지연은 최대 1.1초였다([#8 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7949900460)).
- 놓친 1회는 모두 시드 2045로, 공격 전부터 오경보([#173](https://github.com/Jakpae/blood-fridge-testbed/issues/173))가 켜져 있던 회차이다. 또한 2묶음 시작 시 컨테이너 하나에서 약 500회를 넘긴 뒤 126회(시드 2050~2055)가 측정 전에 브로커 접속에 실패(원인 미확인)하여 별도 컨테이너에서 처음부터 다시 돌렸다([#8 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7949900460)).
- **해석 주의**: 본 실험은 조건·종류당 시드 30개라 **비열등 판정([#137](https://github.com/Jakpae/blood-fridge-testbed/issues/137))이 아니다**. `0/30`의 단측 95% 상한은 **9.5%**, `0/29`의 단측 95% 상한은 **9.8%**이며, 조건마다 같은 시드를 쓰므로 **837회를 독립 표본으로 세지 않는다**([#8 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7949900460)). 또한 B-00은 1묶음에서 전송해 2묶음과 시간대가 다르다.

### 5.4 큰 지연 (B-06, 수정 전 엔진)

온도 채널에만 큰 지연을 건 360회(회차당 실시간 330분, 메시지 유실 0건, 고정 시작 시각, **[#174](https://github.com/Jakpae/blood-fridge-testbed/pull/174) 수정 전 엔진**)의 저장된 수신 기록을 규약 `v1.5`와 [#172](https://github.com/Jakpae/blood-fridge-testbed/pull/172) 채점 기준으로 재채점하였다(전송을 다시 수행한 것은 아님; [루트 README](../../README.md)). 표 8은 `defrost_replay`·`compoff_replay` 합계(종류별 시드 30개씩)이다.

**Table 8. 큰 지연 조건에서의 규약 `v1.4` vs `v1.5` 탐지 비교 (`#174` 수정 전 엔진, [루트 README](../../README.md))**

| 설정 지연 | 실제 지연 중앙값 | 탐지: 규약 `v1.4` | 탐지: 규약 `v1.5` | 늘어난 알림 지연 평균 |
| --- | :---: | :---: | :---: | :---: |
| 0초 | 0.03초 | 60/60 | 60/60 | 기준 |
| 5±1초 | 5.0초 | 60/60 | 60/60 | 0.1분 |
| 20±5초 | 30.0초 | 4/60 | 60/60 | 0.5분 |
| 35±2초 | 52.3초 | 0/60 | 60/60 | 0.9분 |

- 규약 `v1.4`까지는 30초를 넘은 `late` 표본을 실시간에 쓰지 않아 `35±2초` 지연에서 탐지가 0/60으로 멈추면서도 경보가 없었다([#154](https://github.com/Jakpae/blood-fridge-testbed/issues/154)). 규약 `v1.5`([#157](https://github.com/Jakpae/blood-fridge-testbed/pull/157))는 양 노드 표본이 다 오면 바로, 아니면 최대 90초까지 기다려 마감하므로 60/60을 모두 탐지하였고, 원인이 된 분까지의 탐지 지연과 복원 오차가 지연 0초일 때와 모든 회차에서 같았다([루트 README](../../README.md)). 늦어지는 것은 기다린 시간만큼의 알림 시각(`alert_delay_min`)뿐이다.
- **사후 정의 명시**: 탐지 지연을 "경보의 원인이 된 분"으로 재는 정의([#172](https://github.com/Jakpae/blood-fridge-testbed/pull/172))는 **B-06 결과를 본 뒤에 정한 기준**이다.
- **오경보 상한**: 공격이 없는 회차의 오경보는 0건이지만 시드 30개를 네 지연 조건에 똑같이 쓴 고정 시작 시각 조건의 값이므로, 회차당 오경보 확률의 단측 95% 상한은 **9.5%**이다([루트 README](../../README.md)).

### 5.5 메시지가 사라질 때 (B-09 재측정, 수정 전 엔진)

TCP/QoS 1 재전송 없이 표본이 끝내 사라지는 오프라인 순수 드롭 조건(`b09-v15-20261222`, 24,000행, 정식 보정 모델, 공격 7종 × 시드 60개, `--random-start`, `none` 포함, 손실 1~20%, 독립 및 2·5·15·30분 연속 손실, 온도만 또는 두 채널, **[#174](https://github.com/Jakpae/blood-fridge-testbed/pull/174) 수정 전 엔진**)으로 비열등 판정을 수행하였다([루트 README](../../README.md), [#8 검증 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7946127131)).

[#137](https://github.com/Jakpae/blood-fridge-testbed/issues/137)(2026-12-22 확정, 결과를 본 뒤 변경 금지)에서 정한 비열등 한계는 **① 손실 때문에 놓친 비율 5%p 이하**(두 탐지율의 단순 차이가 아니라, 시드 60개 중 무손실에서는 탐지했으나 손실 때문에 놓친 회차 / 60의 단측 95% 정확 상한 — 0회 4.87%, 1회 7.66%)와 **② 평균 탐지 지연 증가 1분 이하**(짝지은 100,000회 부트스트랩 95% CI 상한; 백분위수 2.5%·97.5%, NumPy RNG 시드 2026, [#8 B-09 재측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7946068929))이다. **다중비교 보정은 하지 않았다.**

**Table 9. B-09 재측정 비열등 판정 요약 (총 280개 비교: 충족 133 · 악화 54 · 보류 93, `#174` 수정 전 엔진, [루트 README](../../README.md), [#8 검증 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7946127131))**

| 손실 방식 | 비교 수 | 충족 | 악화 | 보류 |
| --- | :---: | :---: | :---: | :---: |
| 독립 | 56 | 50 | 0 | 6 |
| 2분 연속 | 56 | 33 | 3 | 20 |
| 5분 연속 | 56 | 22 | 10 | 24 |
| 15분 연속 | 56 | 14 | 19 | 23 |
| 30분 연속 | 56 | 14 | 22 | 20 |
| **합계** | **280** | **133** | **54** | **93** *(보류↑ 52)* |

- **가설 H2a 평가**: H2a 범위(손실률 1·5%, 독립 손실과 120초 이하 연속 손실)의 비교 56개 중 **충족 50 · 악화 0 · 보류 6**으로 **"대부분 충족, 일부 판정 보류"**이다([#8 검증 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7946127131)). 가설 전체가 확인됐다고 쓰지 않는다. *(보류 6건: `spike` 독립 5%의 온도만·온도+전력 두 조건 모두(추가 미탐이 무변조 시드 2078), 그리고 온도+전력 2분 연속의 `drift` 1%·5%, `defrost_replay` 5%, `defrost_freeze` 5%.)*
- 가장 나쁜 조건은 두 채널이 30분씩 20% 끊길 때로, `compoff_replay` 탐지가 60/60에서 53/60으로 떨어지고 평균 16분 늦어졌다([루트 README](../../README.md)). `spike`는 60회 중 7회에서 실제 변조가 일어나지 않았으며, 무손실 탐지 54회 중 1회는 변조가 없던 회차의 오경보이다([루트 README](../../README.md)).
- 무손실 구간의 오경보 5건은 다음 5.6절에서 다룬다. 이전 측정([#99](https://github.com/Jakpae/blood-fridge-testbed/pull/99), [#120](https://github.com/Jakpae/blood-fridge-testbed/pull/120))은 시드 30개 탐색적 결과이며 일부는 [#125](https://github.com/Jakpae/blood-fridge-testbed/pull/125) 이전 엔진 값이라 위 표로 대체한다([루트 README](../../README.md)).

### 5.6 정상 운전의 오경보

공격과 손실이 모두 없는 무작위 시작 시각 정상 운전에서 위변조 오경보가 관찰되었다([#173](https://github.com/Jakpae/blood-fridge-testbed/issues/173)). 원인 조사 결과, 주된 원인은 `PowerState.predict()`가 5분 미만의 제상을 압축기 기동 전류로 바꿔 버리는 배치 규칙이 실시간에서는 **막 시작된 진짜 제상의 첫 4분을 `cool`로 오판**하여 `switch` 점수를 한 번에 크게 올린 것이었다(예: 시드 2045의 239분, 584 W 제상 시작, 어긋남 −0.527 °C로 점수 1.43 → 4.43, 임계값 4.38; [#173 원인 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/173#issuecomment-7946127718)).

**Table 10. 수정 전 엔진의 정상 운전 오경보 관측치와 단측 95% 상한 ([#173](https://github.com/Jakpae/blood-fridge-testbed/issues/173))**

| 자료 | 정상 운전 시간 | 오경보 | 하루당 (단측 95% 상한) |
| --- | :---: | :---: | :---: |
| B-09 재측정, 손실 0% (시드 60개) | 13.75일 | 5건 | 0.36 (0.76) |
| 실시간 B-00 (시드 30개, 위 시드 일부) | 6.9일 | 3건 | 0.44 (1.13) |
| 별도 연속 운전 (시드 3000~3007, 3일씩, 네트워크 없음) | 24일 | 6건 | 0.25 (0.49) |

[#174](https://github.com/Jakpae/blood-fridge-testbed/pull/174)(`main` `94cdfce`)에서는 끝에서 이어지는 5분 미만의 제상을 냉각으로 바꾸지 않고 제상 전력 하한(`def_floor`)으로 기동 전류를 거르도록 수정하였다. **쓰지 않은 새 시드**로 수정 전(`62c9a9c`)과 수정 후(`94cdfce`)를 비교한 결과는 표 11·12와 같다(정식 보정 `fr01`, 손실 없는 분 평균; [#174](https://github.com/Jakpae/blood-fridge-testbed/pull/174)).

**Table 11. 새 시드 정상 운전 60일(시드 6000~6029)에서의 `#174` 수정 전후 오경보 비교 ([#174](https://github.com/Jakpae/blood-fridge-testbed/pull/174))**

| 항목 | 수정 전 (`62c9a9c`) | 수정 후 (`94cdfce`, 새 엔진) |
| --- | :---: | :---: |
| 오경보 (관측 60일) | 11건 | 3건 |
| 하루당 (단측 95% 상한) | 0.18 (0.30) | 0.05 (0.13) |
| 모듈별 (`switch` / `virtual` / `cusum_T` / `thermal`) | 6 / 2 / 2 / 1 | 0 / 0 / 2 / 1 |

**Table 12. 새 시드 공격 7종(시드 5000~5059, 무작위 시작)에서의 `#174` 수정 전후 탐지 비교 ([#174](https://github.com/Jakpae/blood-fridge-testbed/pull/174))**

| 공격 | 탐지 전 → 후 | 지연 중앙값 전 → 후 (분) | 평균 지연 차이 [95% 구간] (분) | 지연이 바뀐 회차 |
| --- | :---: | :---: | :---: | :---: |
| `offset` | 60 → 60 | 0 → 0 | 0 | 0 |
| `multi` | 60 → 60 | 0 → 0 | 0 | 0 |
| `defrost_replay` | 60 → 60 | 8 → 8 | −0.17 [−0.88, 0.68] | 30 |
| `compoff_replay` | 60 → 60 | 15.5 → 15.5 | 0 | 0 |
| `spike` | 56 → 56 | 19 → 19 | +0.61 [0.00, 1.62] | 2 |
| `drift` | 60 → 60 | 35.5 → 36 | +0.57 [0.05, 1.27] | 6 |
| `defrost_freeze` | 60 → 60 | 8 → 8 | +0.25 [−0.22, 0.82] | 16 |

- 새로 놓친 회차는 7종 모두 0/60(단측 95% 상한 4.9%)이었다([#174](https://github.com/Jakpae/blood-fridge-testbed/pull/174)). 다만 `spike`(최대 +23분), `drift`(최대 +15분), `defrost_replay`(최대 +14분) 등 일부 회차는 늦어졌고 `spike`·`drift`의 95% 구간 상한이 1분을 넘으므로 평균 지연이 1분 이내로 유지된다고 단정할 수 없다.
- 표 10(시드 2026~2085·3000~3007)과 표 11(시드 6000~6029)은 **서로 다른 시드**이므로 "오경보가 몇 % 감소했다"고 쓰지 않는다.
- 수정 후 새 실시간 엔진에서도 정상 운전 60일 중 3건(`cusum_T` 2, `thermal` 1, 하루 0.05건, 단측 95% 상한 0.13)의 오경보가 남았다([#174](https://github.com/Jakpae/blood-fridge-testbed/pull/174)).
- **배치 계산을 통한 1,000일 재측정 ([#173 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/173#issuecomment-7950715994))**: `#174`로 고친 엔진과 같은 모델을 실시간 엔진이 아니라 **배치 계산**으로 돌려(가상 냉장고 한 대, 잡음 없는 분 평균 입력, 실시간 엔진 미측정) 새 시드의 정상 운전 **1,000일(2일 × 500회)**을 평가한 결과, 위변조 경보 **97건**, **하루 0.097건(단측 95% 상한 0.115)**이 관측되었다. 표 11의 60일 실시간 엔진 결과와 어긋나지 않으나 표본이 훨씬 크며, 60일 평가에서 나타나지 않았던 `virtual` 경보가 가장 많았다(겹침 포함 `virtual` 58, `cusum_T` 16, `thermal` 15, `switch` 11, `maha` 4, `z_T` 1, `virtual_pt` 1). 이때 상한 0.115는 경보가 서로 독립이라고 본 값이며, `virtual` 경보는 한 회차에 몰려 나므로 실제 불확실성은 더 크다.
- **확인된 원인**: 남은 오경보를 [#173](https://github.com/Jakpae/blood-fridge-testbed/issues/173#issuecomment-7950715994)에서 추적한 결과, 주원인은 세 가지—① 열모델(`thermal`) 입력의 1분 어긋남, ② 가상 온도 센서(`virtual`)의 제상 구간 오차(및 주변 온도 미반영), ③ 정상 30일만으로 정한 임계값 규칙의 표본 의존성—로 확인되었다. 이를 반영한 코드 수정([PR #183](https://github.com/Jakpae/blood-fridge-testbed/pull/183), `d9a3471`)과 재평가 결과는 5.7절에 따로 보고한다.

### 5.7 탐지 엔진 개선(`#183`) 후 재평가

4.3~4.4절의 수정 사항을 구현한 [PR #183](https://github.com/Jakpae/blood-fridge-testbed/pull/183)(`d9a3471`)으로 수행한 재평가 결과를 **이전 엔진과 섞지 않고** 따로 보고한다. 모델과 규칙은 개발용 시드(정상 20000·30000번대, 공격 5000번대)로만 정했다. 정상 1,000일은 쓰지 않은 40000번대 시드로 한 번 평가했고, 공격은 세 번 평가했다(7000번대 평가 뒤 긴 전력 두절 점수 누적 결함 수정, 8000번대 평가 뒤 리뷰 결함 2건 수정; 수정할 때마다 쓰지 않은 시드로 재평가). 표 13의 공격 값은 현재 코드의 9000번대 결과이며, 앞의 두 번도 비슷했다(손실 없음 415/420, 평균 지연 13.4 → 9.8분 및 13.2 → 9.7분). 위 수정들은 자료가 빠졌을 때만 작동하며, 40000번대 정상 60회(경보가 났던 15회 모두 포함)를 현재 코드로 다시 돌려 경보가 같음을 확인했다([PR #183](https://github.com/Jakpae/blood-fridge-testbed/pull/183)).

**Table 13. 새 엔진(`#183`) vs 이전 엔진(`#174`) 최종 평가 — 같은 시드, 엔진만 다름 (가상 냉장고 1대, 실제 스트리밍 엔진; [PR #183](https://github.com/Jakpae/blood-fridge-testbed/pull/183), `detection/README.md`)**

| 지표 | 이전 (`#174`) | 새 엔진 (`#183`) |
| --- | :---: | :---: |
| 정상 1,000일의 오경보 (2일 × 500회, 40000번대 시드) | 104건 | **20건** |
| 〃 하루당 오경보 (단측 95% 푸아송 정확 상한) | 0.104건 (상한 0.122) | **0.020건 (상한 0.029)** |
| 경보가 난 정상 2일 회차 (건수) | 70/500 | **15/500** |
| 〃 비율 (단측 95% 이항 정확 상한) | 14.0% (상한 16.8%) | **3.0% (상한 4.6%)** |
| 공격 7종 × 60회 탐지, 손실 없음 (9000번대 시드) | 415/420 | 415/420 |
| 〃 평균 탐지 지연 | 13.8분 | **9.9분** |
| 공격 7종 × 60회 탐지, 두 채널 20% 손실 (2분 연속) | 413/420 | 413/420 |
| 〃 평균 탐지 지연 | 15.4분 | **11.9분** |
| 정상 60회의 오경보, 같은 손실 (두 채널 20%, 2분 연속) | 2회 | **0회** |

- **오경보 상한 해석**: 하루당 오경보의 푸아송 정확 상한(0.122, 0.029)은 경보가 서로 독립이라고 본 값이다. 경보가 한 회차에 몰려 나므로, 2일 회차 기준 이항 정확 상한(16.8%, 4.6%)이 더 믿을 만하다. *(두 채널 20% 손실 정상 60회의 `0회`는 출처 [PR #183](https://github.com/Jakpae/blood-fridge-testbed/pull/183)에 단측 95% 상한이 따로 보고되지 않았으며, 손실 주입 조건이라 기본 오경보율로 쓰지 않는다.)*

- **공격 종류별 평균 탐지 지연 (손실 없음, 이전 → 새 엔진; `detection/README.md`)**: `defrost_replay` 9.0 → 0.7분, `compoff_replay` 16.3 → 4.8분, `defrost_freeze` 8.2 → 1.2분, `drift` 35.8 → 35.7분이며, `offset`·`multi`(0분)와 `spike`(28.6분)는 같다.
- **미탐 회차 원인**: 놓친 회차는 모두 `spike`이다([PR #183](https://github.com/Jakpae/blood-fridge-testbed/pull/183)). 손실 없음의 5회는 변조가 한 번도 일어나지 않았고, 20% 손실에서 더 놓친 2회는 변조된 1~2분이 전송 중에 모두 사라졌다. 즉 변조된 값이 한 번이라도 도착한 회차는 두 엔진 모두 전부 탐지했다.
- **단독 전력 두절 및 표적 차단 (`#183` 당시 관측)**: `#183` 때 적은 "10·30·60분 두절 오경보 0건"(무작위 시작 시각, 시드 30개; `120분` 27 → 6건, `virtual` 4·`virtual_pt` 2)은 **제상과 겹치는 경우가 드물어 놓친 값**이었다(`detection/README.md`). 당시 "두절 중 제상 같은 가정 외 상태 의심, 미확인"으로 남긴 원인은 이후 `#190`에서 확인되어 수정되었다(아래 표 16~17). 압축기가 켜지고 꺼지는 순간만 골라 전력을 4분씩 막으면(`power_lost` 미발생, 시드 30개, `#183`) 모두 탐지하지만 `drift` 지연 중앙값이 **36.5 → 50.5분**으로 늘어난다(`#173` 전 엔진은 35.5 → 39분; 재생 공격 2종과 0.6 °C 위조 지연은 변화 없음; [PR #183](https://github.com/Jakpae/blood-fridge-testbed/pull/183), `detection/README.md`). 같은 순간에 온도·압력을 1분만 막아도 `virtual`과 `virtual_pt`는 그 분을 포함해 6분 동안 판단하지 않는다(이 방법만 쓰는 공격의 지연은 미측정; `detection/README.md`).
- **1분 처리 시간**: 개발 PC(`Ryzen 5 7500F`, Windows 11, Python 3.12, scikit-learn 1.9.1, 24시간 버퍼)에서 중앙값 **5.8 → 6.3 ms**(95백분위 7.0 ms), 최근 30분 내 자료 결측 시 **9.1 ms**(95백분위 11.9 ms)였다([PR #183](https://github.com/Jakpae/blood-fridge-testbed/pull/183), `detection/README.md`).

**B-09 재측정 (커밋 `78a271f`).** 표 9와 동일한 조건(시드 2026~2085 60개, 무작위 시작, `interp`·잡음 1, 24,000행, [#137](https://github.com/Jakpae/blood-fridge-testbed/issues/137) 비열등 기준)에서 새 엔진(`#183` 커밋 `78a271f`)으로 다시 잰 결과이다([#8 새 엔진 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7959119880)). **여기서 비교 대상("이전")은 표 9를 낸 `#174` 수정 전 엔진**으로 표 13의 "이전"(`#174` 엔진)과 다르며, **아래 차이는 `#174`와 `#183`을 합친 효과**다. 판정 스크립트가 이전 원본의 133·93·54를 똑같이 재현하는지 먼저 확인했다.

**Table 14. 새 엔진(`#183` 커밋 `78a271f`)의 B-09 비열등 판정 재측정 — 같은 시드(2026~2085), 이전(`#174` 수정 전, 표 9) → 새 엔진 (`#174`+`#183` 합친 효과; [#8 새 엔진 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7959119880))**

| 손실 방식 | 충족 (이전 → 새) | 보류 (이전 → 새) | 악화 (이전 → 새) |
| --- | :---: | :---: | :---: |
| 독립 | 50 → 54 | 6 → 2 | 0 → 0 |
| 2분 연속 | 33 → 37 | 20 → 13 | 3 → 6 |
| 5분 연속 | 22 → 29 | 24 → 20 | 10 → 7 |
| 15분 연속 | 14 → 14 | 23 → 24 | 19 → 18 |
| 30분 연속 | 14 → 14 | 20 → 24 | 22 → 18 |
| **합계 (280)** | 133 → **148** | 93 → **83** | 54 → **49** |

- **H2a 범위 (56개: 손실 1·5%, 독립 또는 2분 이하 연속)**: 충족 **53**, 보류 **3**, 악화 **0** (이전 50, 6, 0). 보류 3개는 모두 2분 연속의 `drift`이며, **가설 H2a 전체가 확인된 것은 아니다**([#8 새 엔진 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7959119880)).
- **무손실·극한 손실**: 무손실에서 실제 변조가 있던 413회를 모두 탐지했다(`spike` 7회는 변조 미발생). 정상 60회(13.75일) 무손실 오경보는 5건 → **0건**(하루 0건, 단측 95% 상한 **0.22건**)이었다. 가장 나빴던 조건(두 채널 30분씩 20%)에서 `compoff_replay`는 53/60 → **60/60**, 평균 지연 31.2 → **11.2분**으로 개선되었다. `spike`를 뺀 6종은 모든 손실 조건에서 추가 미탐이 **0**이었다(이전 합계 35).
- **나빠진 점 (`drift`)**: B-09에서 `drift`의 악화 판정이 **7개 → 15개**로 늘었다(`#174` 수정 전 대비, `#174`+`#183` 합친 효과; [#8 새 엔진 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7959119880)). 2분씩 20% 끊길 때 `drift` 평균 탐지가 두 채널 **40.0 → 44.8분**, 온도 채널만 **38.7 → 41.2분**으로 늦어진다(모두 탐지는 함; `#174` 대비 `#183` 효과인 9000번대 시드 평가에서도 두 채널 **39.7 → 42.2분**, 온도 채널만 **37.7 → 39.1분**; [PR #183](https://github.com/Jakpae/blood-fridge-testbed/pull/183)). 원인은 압력이 빠진 뒤 판단을 미루는 규칙이며, 이를 느슨하게 하는 방법 두 가지를 개발용 시드로 시험했으나 얻는 것이 1~2분인 반면 5분 손실에서 오경보가 늘어 넣지 않았다. 또한 두 채널이 함께 길게 끊기면 정상 회차에서도 오경보가 난다(15분씩 20%에서 **5건/60회**).

**실시간 수신 기록 재채점 (B-00~B-07, 1,645회; 커밋 `78a271f`).** 새로 전송한 것이 아니라 저장된 수신 기록 1,645회를 새 엔진으로 다시 채점하였다([#8 새 엔진 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7959119880)). **여기서 비교 대상("이전")은 표 7·표 8의 `#174` 수정 전 엔진**이며, **차이는 `#174`와 `#183`을 합친 효과**다.

- **B-00~B-05, B-07 (1,285회)**: 공격 회차를 모두 탐지했다(이전에는 시드 2045 미탐). 정상 30회 오경보는 3건 → **0건**이다(조건마다 같은 시드 30개를 다시 쓴 고정 시작 시각의 값이고, 회차당 오경보 확률의 단측 95% 상한은 **9.5%**이며 `B-01`·`B-03`의 29회 조건은 **9.8%**; 회차 수를 합쳐 독립 표본처럼 계산하지 않음). 손실 1~20%·지연 1초 이하 1,135회의 탐지 여부, 탐지 지연, 오경보, 복원 오차가 모두 무손실(B-00)과 같았다. 무손실 평균 탐지 지연은 `defrost_replay` **8.8 → 1.2분**, `compoff_replay` **16.9 → 3.1분**으로 줄었다.
- **B-06 (360회)**: 지연 5·20·35초에서 모두 탐지했고 오경보는 없었다(0건; 조건마다 같은 시드 30개를 다시 쓴 고정 시작 시각의 값이고, 회차당 오경보 확률의 단측 95% 상한은 **9.5%**; 회차 수를 합쳐 독립 표본처럼 계산하지 않음). 탐지 지연은 지연과 관계없이 같았고, 알림 지연은 35초 조건에서 평균 **0.84분** 늘어났다(이전 0.85~0.88분).
- **`#190` 엔진 재채점 (`main` `458832f`)**: 같은 저장 기록 1,645회를 `#190` 엔진으로 다시 채점한 결과도 `#183`과 모든 값이 같았다(공격 1,197/1,197 탐지, 정상 오경보 0/448 — 조건마다 같은 시드 30개를 다시 쓴 고정 시작 시각의 값이라 448회를 독립 표본처럼 계산하지 않으며 회차당 오경보 확률의 단측 95% 상한은 **9.5%**, `B-01`·`B-03`의 29회 조건은 **9.8%**; [#8 비교 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7987181033)). 이 기록에는 전력이 빠진 분이 없어 예상한 결과이며, `#190`의 두절 처리를 실시간으로 시험한 것은 아니다.

**남은 `switch` 오경보 분석.** 표 13의 정상 1,000일에 남은 오경보 20건은 `switch` **15건**, `virtual_pt` **5건**이다([PR #183](https://github.com/Jakpae/blood-fridge-testbed/pull/183)). `switch` 오경보는 모델 결함이 아니라 서로 무관한 측정 오차가 우연히 겹친 것으로 판단하였다([#173 `switch` 분석 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/173#issuecomment-7959194897)). 주변 온도 의존 가설(기울기 1 °C에 0.003 °C로 관찰된 어긋남 약 0.16 °C를 설명 못 함)과 여러 주기 연속 지속 가설(정상 240일에서 주기 간 자기상관 0.04 이하)이 모두 기각되었고, 꺼짐 온도 어긋남의 표준편차(1.14)가 누적 검사 여유값(1)보다 조금 커서 같은 방향 어긋남이 가끔 겹치는 현상으로 남았다.

**Table 15. `switch` 임계값 조정 트레이드오프 (개발용 시드, 정상 1,000일·공격 7종 × 60회; [#173 `switch` 분석 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/173#issuecomment-7959194897))**

| `switch` 임계값 | 정상 오경보 | 탐지 | `drift` 평균 지연 |
| :---: | :---: | :---: | :---: |
| 4.6 (현재) | 16건 | 416 | 35.9분 |
| 5.5 | 12건 | 416 | 37.5분 |
| 7.0 | 10건 | 416 | 37.8분 |

임계값을 올리면 오경보는 줄지만 `drift` 탐지가 약 2분 늦어지므로 현재 값(4.6)을 유지하였다. 실제 현장에서 오경보 부담이 더 크다면 이 값부터 올릴 수 있다([#173 `switch` 분석 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/173#issuecomment-7959194897)).

**두절 중 제상 오경보 수정 (`#190`, PR #193 `1e5d1c3`).** 4.4절의 숨은 제상 처리를 추가한 `#190` 엔진을 개발에 쓰지 않은 시드(73000번대, 정식 모델, **가상 냉장고 한 대**)로 평가해 **`#183` 엔진("이전")과만 비교**한다([PR #193](https://github.com/Jakpae/blood-fridge-testbed/pull/193), `detection/README.md`). 위의 표 13~15, 표 14의 B-09, 실시간 재채점 결과는 `#183` 엔진의 값이며, 실시간 재채점(1,645회)은 `#190`으로도 결과가 모두 같았고 정상 1,000일은 `#190`으로 다시 재지 않았다. B-09를 `#190` 엔진으로 다시 잰 결과는 아래 표 18~20에 따로 둔다.

**Table 16. 정상 운전 중 단독 전력 두절 오경보 회차 — `#183`("이전") → `#190` (공격 없음, 시드 60개, 정식 모델, 가상 냉장고 한 대; [PR #193](https://github.com/Jakpae/blood-fridge-testbed/pull/193), `detection/README.md`)**

| 두절 길이 | 제상이 두절 안에서 시작 (`이전` → `#190`) | 무작위 시각 (`이전` → `#190`) |
| :---: | :---: | :---: |
| 10분 | 18/34 → **0/34** | 1/60 → **0/60** |
| 30분 | 28/34 → **0/34** | 3/60 → **0/60** |
| 60분 | 34/34 → **0/34** | 7/60 → **0/60** |
| 120분 | 33/34 → **2/34** | 22/60 → **3/60** |
| 합계 | 113/136 → **2/136** | 33/240 → **3/240** |

- **독립성 주의**: 왼쪽 열은 시드 60개 가운데 기록 안에 제상이 있는 **34개**를 네 두절 길이에 다시 쓴 것이므로 **136회를 독립 시행으로 보지 않는다**. 오른쪽 열 역시 같은 시드 60개를 네 길이에 다시 쓴 값이다.
- **남은 120분 오경보**: 무작위 시각 `3/60`과 제상 겹침 `2/34`는 모두 `virtual`이다. 두절 중 압축기가 켜지고 꺼지는 시각을 몰라 작은 어긋남이 쌓인 것으로 보이나, 그 경우까지 넣어 보니 개발용 시드에서 `3/16 → 1/16`으로 줄어든 반면 전력을 완전히 막은 `drift` 지연이 `49분 → 57분`으로 늘어 넣지 않았다(이때는 `power_lost`가 5분째부터 울린다; `detection/README.md`).

**Table 17. 공격과 함께 전력을 완전히 막았을 때의 탐지·지연 — `#183`("이전") → `#190` (시드 40개, 정식 모델, 가상 냉장고 한 대, 지연은 중앙값; [PR #193](https://github.com/Jakpae/blood-fridge-testbed/pull/193), `detection/README.md`)**

| 공격 (전력 완전 차단) | 이전 (`#183`) | `#190` |
| --- | :---: | :---: |
| `drift` | 39/40, 44.0분 | 39/40, **51.0분** |
| 온도를 0.6 °C 낮춤 | 40/40, 11.0분 | 40/40, **14.0분** |
| 온도를 0.6 °C 낮춤, 제상 30분 전에 시작 | 13/13, 4.0분 | 13/13, **18.0분** |
| 온도를 1.0 °C 낮춤, 제상 30분 전에 시작 | 13/13, 0.0분 | 13/13, **1.0분** |
| 재생 공격 (두 종류 각각) | 20/40 | **15/40** |

- **재생 공격 감소 원인**: 전력을 완전히 막으면 재생 공격 두 종류(`compoff_replay`·`defrost_replay`)는 탐지기가 받는 값이 시드 40개 모두에서 똑같아 결과도 같으며, 독립된 두 번의 확인으로 세지 않고 줄어든 5회도 같은 시드다([PR #196](https://github.com/Jakpae/blood-fridge-testbed/pull/196)). 5회 중 **4회**는 재생된 기록 속의 제상을 위에서 고친 옛 오경보로 우연히 잡던 것이고, 나머지 **1회**는 이전 엔진이 공격 1분째에 잡았지만 `#190` 엔진이 숨은 제상일 수 있다고 보고 넘겨 실제로 잃은 탐지다(오경보를 줄인 대가). 또 두 엔진이 모두 잡은 15회 중 1회는 탐지가 `1분`에서 `39분`으로 늦어졌으나, 지연 중앙값은 `1분` 그대로다([PR #196](https://github.com/Jakpae/blood-fridge-testbed/pull/196)).
- **부분 차단 및 20% 연속 손실**: 전력을 일부만 막는 공격(`10분마다 4분`, `5분마다 4분`, 압축기가 켜지고 꺼지는 순간의 `4분`, 시드 40개)은 `drift`, `compoff_replay`, `0.6 °C` 낮춤 모두 `40/40` 탐지했으며 지연은 `0~3분` 늘었다. 두 채널 20% 연속 손실(`2·5·15·30분` 연속, 시드 30개, 가상 냉장고 한 대)에서는 두 엔진 모두 `offset`·`drift`·`compoff_replay`를 **`360/360`** 탐지했고, `drift` 지연 중앙값은 `30분` 연속 손실에서 **`47.5 → 52.5분`**으로 늘었으며 나머지는 `1분` 이내로 같았다. 공격이 없는 `120회`(네 길이 × 시드 30개) 중 오경보가 난 회차는 **`2/120 → 0/120`**으로 줄었다(같은 시드 30개를 네 길이에 다시 쓴 값이라 120회를 독립 표본으로 보지 않으며, 길이별 `0/30`의 회차당 단측 95% 상한은 **9.5%**; [PR #193](https://github.com/Jakpae/blood-fridge-testbed/pull/193), `detection/README.md`).

**B-09 `#190` 재측정 (`main` `bc97287`).** `main`(`bc97287`)의 `#190` 엔진과 정식 모델(제상 주기 포함)로 B-09 `24,000회`를 다시 돌렸다([#8 B-09 `#190` 재측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7985841552), [PR #197](https://github.com/Jakpae/blood-fridge-testbed/pull/197)). 시드(`2026~2085`), 조건, 실행 환경, 판정 기준([#137](https://github.com/Jakpae/blood-fridge-testbed/issues/137))은 `#183` 때와 같으며, **아래 표 18~20의 비교("이전")는 오직 `#183` 엔진이다.** 표 9(`#174` 수정 전)나 표 14의 "이전" 열과 한 표에 섞지 않으며, 표 14의 `#183` 수치는 바꾸지 않았다. 손실 0% 회차 `4,800/4,800`, 온도만 사라진 회차 `12,000/12,000`의 탐지·지연·오경보·복원 오차는 이전(`#183`)과 같았고, 두 채널이 함께 사라진 `9,600회` 중 `203회`의 결과가 달라졌다.

**Table 18. B-09 비열등 판정 비교 (280개 비교) — `#183`("이전") → `#190` (`main` `bc97287`, 같은 시드 2026~2085, 가상 냉장고 1대; [#8 B-09 `#190` 재측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7985841552), [PR #197](https://github.com/Jakpae/blood-fridge-testbed/pull/197))**

| 연속 손실 | `#183` 충족/보류/악화 | `#190` 충족/보류/악화 |
| --- | :---: | :---: |
| 10초(독립) | 54/2/0 | 54/2/0 |
| 2분 | 37/13/6 | 37/13/6 |
| 5분 | 29/20/7 | 29/20/7 |
| 15분 | 14/24/18 | 14/23/19 |
| 30분 | 14/24/18 | 14/24/18 |
| **합계** | **148/83/49** | **148/82/50** |

- **판정 변화 및 H2a 범위**: 바뀐 판정은 하나로, **두 채널 15분 연속 5% 손실의 `drift`가 보류에서 악화로 바뀌었다**(평균 지연 증가 `2.00 → 2.77분`). H2a 범위 `56개`는 충족 `53`, 보류 `3`, 악화 `0`으로 `#183`과 같으며, 가설 H2a 전체가 확인된 것은 아니다([#8 B-09 `#190` 재측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7985841552), [PR #197](https://github.com/Jakpae/blood-fridge-testbed/pull/197)).

**Table 19. 정상 회차 중 오경보가 난 회차 (두 채널 손실, 칸마다 시드 60개) — `#183`("이전") → `#190` ([#8 B-09 `#190` 재측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7985841552), [PR #197](https://github.com/Jakpae/blood-fridge-testbed/pull/197))**

| 연속 손실 | 1% | 5% | 10% | 20% |
| --- | :---: | :---: | :---: | :---: |
| 10초(독립) | 0 → 0 | 0 → 0 | 1 → 1 | 1 → 1 |
| 2분 | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 |
| 5분 | 0 → 0 | 1 → 0 | 1 → 0 | 1 → 0 |
| 15분 | 0 → 0 | 1 → 0 | 3 → 0 | 4 → 0 |
| 30분 | 0 → 0 | 2 → 0 | 2 → 0 | 2 → 0 |

- **오경보 감소와 독립성**: 정상 운전에서 두 채널이 함께 끊길 때 오경보가 난 회차는 합계 **`19 → 2 / 1,200회`**로 줄었다. `5분` 이상 이어서 끊기는 조건의 `17회`가 모두 없어졌고, 남은 `2회`는 10초 단위 독립 손실 `10%`와 `20%`에서 `1회`씩으로 이전에도 있던 것이다. 같은 시드 `60개`를 `20가지` 손실 조건에 다시 쓴 것이라 합계 `1,200회`는 독립 시행이 아니다([#8 B-09 `#190` 재측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7985841552), [PR #197](https://github.com/Jakpae/blood-fridge-testbed/pull/197)).

**Table 20. 결과가 달라진 공격 조건 (두 채널 손실, 지연은 두 엔진이 모두 잡은 회차의 평균) — `#183`("이전") → `#190` ([#8 B-09 `#190` 재측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7985841552))**

| 공격 | 연속 손실 | 손실률 | 탐지 `#183` → `#190` | 평균 지연 `#183` → `#190` (분) |
| --- | :---: | :---: | :---: | :---: |
| `compoff_replay` | 2분 | 5% | 60 → 60 / 60 | 3.48 → 3.53 |
| `compoff_replay` | 2분 | 10% | 60 → 60 / 60 | 4.18 → 4.23 |
| `compoff_replay` | 2분 | 20% | 60 → 60 / 60 | 4.80 → 4.85 |
| `compoff_replay` | 15분 | 20% | 60 → 60 / 60 | 10.92 → 10.93 |
| `compoff_replay` | 30분 | 20% | 60 → 60 / 60 | 11.22 → 11.65 |
| `defrost_replay` | 30분 | 20% | 60 → 60 / 60 | 9.02 → 9.23 |
| `drift` | 15분 | 5% | 60 → 60 / 60 | 38.18 → 38.95 |
| `drift` | 15분 | 10% | 60 → 60 / 60 | 39.75 → 40.52 |
| `drift` | 15분 | 20% | 60 → 60 / 60 | 43.77 → 45.43 |
| `drift` | 30분 | 5% | 60 → 60 / 60 | 39.28 → 39.55 |
| `drift` | 30분 | 10% | 60 → 60 / 60 | 43.05 → 43.52 |
| `drift` | 30분 | 20% | 60 → 60 / 60 | 44.18 → 46.18 |
| `multi` | 2분 | 10% | 60 → 60 / 60 | 0.23 → 0.28 |
| `multi` | 2분 | 20% | 60 → 60 / 60 | 0.45 → 0.50 |
| `multi` | 5분 | 10% | 60 → 60 / 60 | 0.25 → 0.27 |
| `multi` | 5분 | 20% | 60 → 60 / 60 | 1.32 → 1.37 |
| `multi` | 15분 | 5% | 60 → 60 / 60 | 0.87 → 1.20 |
| `multi` | 15분 | 10% | 60 → 60 / 60 | 1.50 → 2.08 |
| `multi` | 15분 | 20% | 60 → 60 / 60 | 3.22 → 4.30 |
| `multi` | 30분 | 5% | 60 → 60 / 60 | 0.70 → 0.88 |
| `multi` | 30분 | 10% | 60 → 60 / 60 | 1.67 → 2.22 |
| `multi` | 30분 | 20% | 60 → 60 / 60 | 4.87 → 6.25 |
| `offset` | 5분 | 10% | 60 → 60 / 60 | 0.20 → 0.23 |
| `offset` | 5분 | 20% | 60 → 60 / 60 | 1.15 → 1.18 |
| `offset` | 15분 | 5% | 60 → 60 / 60 | 0.85 → 1.18 |
| `offset` | 15분 | 10% | 60 → 60 / 60 | 1.50 → 1.83 |
| `offset` | 15분 | 20% | 60 → 60 / 60 | 3.17 → 4.00 |
| `offset` | 30분 | 5% | 60 → 60 / 60 | 0.43 → 0.60 |
| `offset` | 30분 | 10% | 60 → 60 / 60 | 1.40 → 1.82 |
| `offset` | 30분 | 20% | 60 → 60 / 60 | 4.57 → 5.80 |
| `spike` | 5분 | 20% | 52 → 51 / 60 | 25.22 → 25.22 |

- **나빠진 점 (`#190` B-09)**: 두 채널 손실 공격 `8,400회`의 탐지는 **`8,250 → 8,249`**이다. 새로 잡은 회차는 `0`, 놓친 회차는 `1`(`spike`, 5분 연속 20%, `52 → 51 / 60`)이다. **두 엔진이 모두 잡은 회차 중 `74회`가 늦어졌고(중앙값 `10.5분`, 최대 `46분`) 빨라진 회차는 없다.** 30분 연속 20% 손실의 평균 지연은 `drift` `44.18 → 46.18분`, `multi` `4.87 → 6.25분`, `offset` `4.57 → 5.80분`으로 늘었다. 두 채널 15분 연속 5% 손실의 `drift` 판정은 보류에서 악화로 바뀌었다(평균 지연 증가 `2.00 → 2.77분`).
- **한계**: 가상 냉장고 한 대의 값이고, 학습과 평가가 같은 시뮬레이션에서 나왔다. 시드 `2026~2085`는 `#174`·`#183` 이전 엔진의 오경보를 분석할 때 본 것이며(`#190`을 만드는 데는 쓰지 않았으나 새 시드는 아님), 조건마다 같은 시드 `60개`를 쓰므로 합계 횟수는 독립 시행이 아니다. `280개` 비교에 다중비교 보정을 하지 않았고, 정상 `1,000일`은 `#190` 엔진으로 다시 재지 않았다(실시간 기록 1,645회 재채점은 `#190`에서도 `#183`과 같았으나 전력이 빠진 분이 없는 기록)([#8 B-09 `#190` 재측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7985841552), [PR #197](https://github.com/Jakpae/blood-fridge-testbed/pull/197)).

### 5.8 가상 냉장고 8대 (`#190` 엔진)

5.3~5.7절의 결과는 모두 기준 가상 냉장고 한 대(`fr01`)의 값이다. [이슈 #137](https://github.com/Jakpae/blood-fridge-testbed/issues/137)에 남아 있던 다중 냉장고 시험을 실행 전에 기록한 계획([#137 계획 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/137#issuecomment-8126294589)) 그대로 수행하였다([#137 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/137#issuecomment-8127176990)). 엔진은 `#190`(`main` `98598bf`)이며, `simulation/config.py`의 `FRIDGES` 8대마다 `calibrate --sim N` 정식 모델을 하나씩 만들어 썼다. 임계값과 엔진은 냉장고에 맞춰 고치지 않았다.

- **조건**: 공격 7종과 정상 대조 × 새 시드 30개(`80000~80029`) × 8대, 무작위 시작 시각, `--intra interp --noise 1`. 손실 조건은 손실 없음, 두 채널이 2분씩 20% 끊김, 두 채널이 30분씩 20% 끊김이다. 정상 운전은 냉장고마다 2일 × 60회(시드 `81000~81059`), 합계 960일이며 두절 경보는 빼고 위변조 경보만 셌다.

**Table 21. 가상 냉장고 8대 시험 결과 — `#190` 엔진(`main` `98598bf`), 공격 7종 × 시드 30개(냉장고마다 210회) 및 정상 120일([#137 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/137#issuecomment-8127176990))**

| 냉장고 | 손실 없음: 탐지 | 평균 지연 | 두 채널 2분씩 20%: 탐지 | 평균 지연 | 두 채널 30분씩 20%: 탐지 | 평균 지연 | 정상 120일 오경보 |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `fr01` | 207/210 | 9.5분 | 206/210 | 11.7분 | 202/210 | 16.3분 | 2건 |
| `fr02` | 207/210 | 11.1분 | 206/210 | 13.7분 | 200/210 | 20.6분 | 0건 |
| `fr03` | 207/210 | 9.9분 | 206/210 | 12.2분 | 202/210 | 16.6분 | 2건 |
| `fr04` | 207/210 | 9.9분 | 206/210 | 12.3분 | 202/210 | 17.4분 | 0건 |
| `fr05` | 207/210 | 9.6분 | 206/210 | 11.8분 | 202/210 | 16.7분 | 0건 |
| `fr06` | 207/210 | 9.8분 | 206/210 | 12.3분 | 202/210 | 18.6분 | 0건 |
| `fr07` | 207/210 | 11.0분 | 206/210 | 13.8분 | 202/210 | 18.3분 | 0건 |
| `fr08` | 207/210 | 9.3분 | 206/210 | 11.9분 | 202/210 | 15.4분 | 2건 |
| **합계** | **1,656/1,680** | **10.0분** | **1,648/1,680** | **12.5분** | **1,614/1,680** | **17.5분** | **6건 / 960일** |

- **손실 없음**: 8대의 탐지 수가 모두 같다. 놓친 24회는 시드 3개(`80010`, `80017`, `80027`)의 `spike`를 8대가 똑같이 놓친 것이며, 이 회차에서는 변조가 한 번도 일어나지 않았다(보고 온도 오차가 센서 잡음 수준인 `0.04 °C`).
- **손실에서 가장 나쁜 냉장고 (`fr02`)**: 두 채널이 30분씩 20% 끊길 때 `drift`와 `defrost_freeze`를 1회씩 더 놓치고 평균 지연이 `20.6분`이다. 나머지 7대는 `spike`만 놓친다(변조된 순간이 전송 중에 사라짐). 평균 지연은 탐지한 회차만의 값이다.
- **`drift` 지연**: 모든 냉장고에서 가장 늦다. 손실 없음은 `34.8분`(`fr08`)~`45.8분`(`fr07`), 30분씩 20% 끊기면 `41.1분~58.3분`이다.
- **복원 오차**: 경보 중 평균(손실 없음)은 `0.11~0.15 °C`이고 보고 온도 오차는 `2.91~3.21 °C`다. 가장 큰 값은 `fr02`의 `defrost_freeze` `0.32 °C`다.
- **정상 운전 오경보**: 960일에 `6건`(하루 `0.006건`, 단측 95% 상한 `0.012건`)이고 480회 중 `6회`(상한 `2.5%`)에서 났다. 냉장고별로는 120일에 `0건`(상한 `0.025건/일`) 또는 `2건`(상한 `0.052건/일`)이라 냉장고끼리 차이가 있다고 말할 수 없다. 원인은 `virtual_pt` `3건`, `switch` `3건`이다. 상한은 경보가 서로 독립이라고 보고 계산했다.
- **표 밖 오경보**: 공격 회차의 공격 전 구간 오경보와 정상 대조의 오경보(조건마다 시드 `0~3개`)는 표 21에 넣지 않았다. 정상 대조 240회(시드 30개 × 8대) 중 손실 없음 `1회`, 2분 끊김 `3회`, 30분 끊김 `1회`다.
- **한계**: 합격 기준이 없는 **탐색적 실험**이며 비열등 판정에 쓰지 않는다. **같은 시드를 8대와 세 조건에 썼으므로 합계를 독립 시행으로 세지 않는다.** 8대는 단열(±20%), 냉각 능력(±15%), 히터(±10%), 전력만 다르고 물리식의 형태가 같으며, 학습과 평가가 같은 시뮬레이션에서 나왔다. 실제 냉장고는 따로 보정하고 재야 한다. 결과를 보고 엔진이나 임계값을 고치지 않았다.

### 5.9 게이트웨이 탐지 부하 (C-06, `#190` 엔진)

PC 한 대에서 탐지기 프로세스를 1·4·8대 동시에 띄웠을 때의 처리 시간과 자원 사용량을 `python -m network.experiments detection-load`로 쟀다([#231 C-06 PC 측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/231#issuecomment-8127177414)). 환경은 `Ryzen 5 7500F`(6코어 12스레드), Windows 11, Python 3.12이며 다른 작업은 없었다(측정 전 CPU 1%). 냉장고마다 탐지기 프로세스 하나를 두고 24시간 버퍼가 찬 상태에서 대수마다 `200분 × 3회(600분)` 측정했다. 엔진은 `#190`이고 모델은 5.8절(`#137` 8대 시험)과 같다.

**Table 22. 게이트웨이 탐지 부하 PC 측정 결과 (C-06, `#190` 엔진, `Ryzen 5 7500F`; [#231 C-06 PC 측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/231#issuecomment-8127177414))**

| 동시 탐지기 | 1대가 1분을 처리한 시간: 중앙값 / 95% / 최대 | 모두 끝날 때까지: 중앙값 / 95% / 최대 | CPU (코어 1개 기준) | 메모리: 1대 / 합계 |
| :---: | :---: | :---: | :---: | :---: |
| 1 | 15.2 / 19.2 / 26.1 ms | 15.2 / 19.2 / 26.1 ms | 0.03% | 154 / 154 MB |
| 4 | 16.7 / 22.1 / 46.9 ms | 18.8 / 23.4 / 46.9 ms | 0.12% | 155 / 613 MB |
| 8 | 22.1 / 26.6 / 66.1 ms | 24.2 / 28.7 / 66.1 ms | 0.28% | 154 / 1,225 MB |

- 서명 검사, 1분 평균, 엔진, 결과 서명, 상태 파일 저장까지 포함한 값이다. `detection/README.md`의 약 `6 ms`는 엔진만의 값이라 더 작다.
- 60초마다 한 번 하는 일이라 PC에서는 CPU가 제약이 아니다. 대수를 늘릴 때 먼저 볼 것은 대당 약 `155 MB`의 메모리다. 합계는 함께 쓰는 라이브러리를 겹쳐 세어 실제보다 크다.
- MQTT 전송, 브로커, InfluxDB, 대시보드의 부하는 들어 있지 않다. 경보가 없는 정상 표본으로 쟀다.
- **Raspberry Pi에서는 아직 재지 않았다.** 기기가 생기면 같은 명령을 돌린다.

### 5.10 한계

본 장의 실험 결과 해석 시 다음 한계를 반드시 함께 고려해야 한다.

1. **엔진 버전 분리 및 비교 기준 구분**: 5.3~5.5절(실시간 손실·지연, B-06, B-09)은 [#174](https://github.com/Jakpae/blood-fridge-testbed/pull/174) 수정 전 엔진, 5.6절의 "고친 뒤" 60일 값은 `#174`(`94cdfce`) 실시간 엔진(1,000일 값은 같은 모델의 배치 계산), 5.7절의 표 13~15와 표 14의 B-09·실시간 재채점은 PR #183(`d9a3471`; B-09·실시간 재채점은 커밋 `78a271f`) 엔진, 5.7절의 표 16~20(두절 중 제상 오경보 수정 및 B-09 `#190` 재측정)과 5.8절(가상 냉장고 8대, `main` `98598bf`)·5.9절(C-06 PC 측정)은 `#190`(PR #193 `1e5d1c3`; B-09 재측정은 `main` `bc97287`) 엔진 결과이다. **실시간 재채점과 정상 1,000일 결과는 `#183` 엔진의 값이며, 정상 1,000일은 `#190` 엔진으로 다시 재지 않았다**(실시간 기록 1,645회 재채점은 `#190` 엔진으로도 모든 값이 같았으나 전력이 빠진 분이 없는 기록이다. B-09 `#190` 재측정 결과는 표 18~20에 별도로 두며 표 14의 `#183` 값은 그대로 유지한다). 두 엔진(`#183`과 `#190`)의 수치를 한 비교로 섞지 않으며, 같은 시드로 엔진만 비교하는 표 11·12, 표 13, 표 14, 표 16, 표 17, 표 18~20 말고는 서로 다른 엔진을 한 표에 섞지 않는다. 전력이 빠지지 않은 기록의 탐지·지연·오경보·복원 오차는 `#183`과 `#190`이 같다. 특히 **표 13의 "이전"은 `#174` 엔진(`#183`만의 효과)**, **표 14와 실시간 재채점의 "이전"은 `#174` 수정 전 엔진(`#174`+`#183` 합친 효과)**, **표 16~20의 "이전"은 `#183` 엔진(`#190`만의 효과)**이다.
2. **절별 손상 주입 방식의 제약과 가상 냉장고·동일 시뮬레이션 한계**: 5.3~5.5절 및 5.7절 B-09·재채점의 손상 조건은 절마다 다르며 실제 무선망과 차이가 있다.
   - **5.3절(B-00~B-05, B-07)**: 한 PC 안의 가상 망에서 나가는 한 방향에만 건, 패킷마다 독립인 손실 또는 지연이다.
   - **5.4절(B-06)**: 손실이 아니라 온도 채널에만 건 지연이다.
   - **5.5절·5.7절(B-09)**: 망을 거치지 않는 오프라인 재생에서 표본을 버린 조건으로, 독립 손실과 2~30분 연속 손실을 모두 포함한다.
   또한 **5.3~5.7절은 가상 냉장고 한 대(`fr01`), 5.8절만 가상 냉장고 8대(`fr01`~`fr08`)**를 사용하였다. 8대도 단열·냉각 능력·히터·전력만 다르고 **물리식의 형태는 같으며**, 모든 절에서 **학습과 평가가 같은 시뮬레이션에서 나왔다**([PR #183](https://github.com/Jakpae/blood-fridge-testbed/pull/183), [#8 새 엔진 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7959119880), [#137 결과 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/137#issuecomment-8127176990)). 손실이 몰리거나 왕복 시간이 긴 실제 Wi-Fi 환경 및 실제 냉장고에서는 다시 보정하고 다시 재야 한다.
3. **EXP-A의 결정적 성격과 미포함 범위**: EXP-A는 무작위 요인이 없는 검증 함수를 반복 시험한 것이므로 신뢰구간이나 확률적 차단율로 해석하지 않는다. 또한 순서가 뒤바뀐 늦은 표본, 중간자 변조(`A-09`), 브로커 ACL 차단, TLS 경로, 수집기 재시작 직후 재전송은 제외되었다.
4. **EXP-C 및 C-06의 측정 환경 제약**: 5.2절은 Apple M1 한 대의 루프백 측정이므로 무선망, ESP32 연산·전력(장비 `D7` 보류), TLS 레코드 크기(와이어 바이트)는 포함되지 않았다. 드물게 나타난 8~27 ms 전송 지연과 맥북 전체 CPU 평균 26.8%의 타 앱 몫은 원인을 분리하지 못했다. 5.9절 C-06도 Windows 11 PC 한 대에서 경보 없는 정상 표본만으로 잰 결과이며 MQTT 전송·브로커·InfluxDB·대시보드 부하와 Raspberry Pi 측정은 빠졌다.
5. **실시간 5.3절의 표본 수·기록 누락**: 조건·종류당 시드 30개(`0/30` 단측 95% 상한 9.5%, `0/29` 9.8%)로 비열등 판정에 쓰지 않으며, 같은 시드를 공유하는 837회를 독립 표본으로 세지 않는다. 1,290회 중 5회는 paho `loop_stop` 오류로 기록이 남지 않았고, 2묶음 시작 전 126회는 컨테이너 접속 실패(원인 미확인)로 별도 컨테이너에서 처음부터 재실행했으며, B-00은 1묶음에서 실행되어 2묶음과 시간대가 다르다. 5.7절의 실시간 기록 재채점 역시 새로 전송한 것이 아니라 기존 기록을 다시 채점한 것이다.
6. **B-06 사후 정의 및 고정 시작 시각**: 경보의 원인이 된 분으로 탐지 지연을 재는 정의([#172](https://github.com/Jakpae/blood-fridge-testbed/pull/172))는 B-06 결과를 본 뒤에 정했다. 지연을 처음부터 끝까지 걸었고 한 분 안의 표본이 모두 같으며, 오경보 0건도 고정 시작 시각·동일 시드 30개의 값(회차당 단측 95% 상한 9.5%)이다.
7. **B-09 다중비교, 시드 재사용 및 `spike` 특성**: 280개 비교에 다중비교 보정을 적용하지 않았고, 조건마다 같은 시드 `60개`를 쓰므로 조건을 합쳐 독립 표본으로 세면 안 된다(표 14·표 18~20 공통). `#183` 엔진(표 14)과 `#190` 엔진(표 18) 모두 H2a 범위 `56개`에서 충족 `53`, 보류 `3`, 악화 `0`이므로 가설 H2a 전체가 확인된 것이 아니다. **B-09 시드 2026~2085는 `#174`·`#183` 이전 엔진의 오경보를 분석할 때 이미 본 시드**로, 새 모델(`#183`)이나 `#190`을 만드는 데 쓰지는 않았지만 완전히 새로운 시드는 아니다(새 시드 40000·9000번대 값은 표 13; [#8 새 엔진 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7959119880), [#8 B-09 `#190` 재측정 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7985841552)). `spike` 60회 중 7회(B-09) 또는 5회(표 13)는 실제 변조가 일어나지 않았다.
8. **새 엔진(`#183`)의 약점, 오경보율 표기 및 남은 과제**: 고정 시작 시각의 "오경보 0건"을 일반 오경보율로 사용하지 않으며, 모든 오경보율은 관측 일수와 단측 95% 상한을 함께 적는다.
   - **`drift`의 손실·표적 차단 민감도 증가**: 새 엔진에서는 2분 연속 20% 손실 시 `drift` 탐지가 이전보다 늦어졌고(5.7절 B-09: 40.0 → 44.8분 / 38.7 → 41.2분, 악화 판정 7 → 15 — 이전은 `#174` 수정 전 엔진이므로 `#174`+`#183` 합친 효과; 5.7절 9000번대 시드: 39.7 → 42.2분 / 37.7 → 39.1분 — `#174` 대비 `#183` 효과), 압축기 전환 순간만 골라 전력을 4분씩 막으면 `drift` 지연 중앙값이 36.5 → 50.5분으로 늘어난다(`#173` 전 엔진 35.5 → 39분).
   - **장기 두절·남은 오경보**: `#183`에서 양 채널이 15분씩 20% 끊기면 정상 60회 중 5건의 오경보가 남았다. `#190`으로 두절 중 제상 오경보를 고친 뒤(시드 34·40·60개, 가상 냉장고 한 대; 표 16~17)에도 120분 두절에서는 `virtual` 오경보가 남았고(제상 겹침 `2/34`, 무작위 시각 `3/60`), 표 16 왼쪽 열의 136회는 같은 시드 34개를 네 길이에 다시 쓴 값이라 독립 시행이 아니다. `#190`에서 전력을 완전히 막은 공격은 `drift` 지연(`44.0 → 51.0분`)이 늘고 재생 공격 탐지가 `20/40 → 15/40`으로 줄었으며(두 재생 공격의 입력이 시드 40개 모두에서 같아 독립 확인이 아니며, 줄어든 5회 중 4회는 옛 오경보로 우연히 잡던 것이고 1회는 숨은 제상 인정으로 실제로 잃은 탐지다; 공통 탐지 15회 중 1회는 `1 → 39분` 지연, 중앙값 `1분` 유지; [PR #196](https://github.com/Jakpae/blood-fridge-testbed/pull/196)), 두 채널 30분 연속 20% 손실에서도 `drift` 지연 중앙값이 `47.5 → 52.5분`으로 늘었다. B-09 `#190` 재측정(표 18~20, `#183` → `#190`, 가상 냉장고 1대, 같은 시드 60개 재사용)에서도 두 채널 손실 정상 오경보 회차가 `19 → 2 / 1,200회`(5분 이상 연속 손실 `17회` 해소, 10초 독립 10%·20% 각 1회 잔존)로 줄어든 반면, 두 채널 손실 공격 `8,400회`의 탐지는 `8,250 → 8,249`(`spike` 5분 연속 20% `1회` 미탐), **두 엔진이 모두 잡은 회차 중 `74회`가 늦어졌고(중앙값 `10.5분`, 최대 `46분`) 빨라진 회차는 없었으며**, 두 채널 15분 연속 5% 손실의 `drift` 판정이 보류에서 악화로 바뀌었다(평균 지연 증가 `2.00 → 2.77분`). 무손실 1,000일의 남은 오경보 20건(`switch` 15, `virtual_pt` 5; `#183` 기준, 하루 0.020건, 푸아송 상한 0.029 / 경보 회차 15/500 = 3.0%, 이항 상한 4.6%) 중 `switch`는 우연한 오차 겹침으로 판단해 임계값 4.6을 유지하였다.
   - **이전 엔진 수치와의 구분**: `#174` 수정 후 60일(3건, 하루 0.05건, 상한 0.13) 및 배치 계산 1,000일(97건, 하루 0.097건, 상한 0.115; 경보 독립 가정)은 5.6절에, `#183` 새 시드 1,000일(20건)과 B-09 무손실 60회(0건, 상한 0.22건/일)는 5.7절에 분리 기록한다.
   - **후속 과제**: **실제 ESP32와 실물 냉장고 측정은 아직 없다.** ESP32 보안 전송 비용 실측(`#230`, 장비 `D7` 보류), Raspberry Pi 게이트웨이 부하 측정(C-06, `#231`), 실물 냉장고 검증(RQ4, EXP-D, `D1` 안 B 결정)은 후속 연구 범위로 남겨 둔다.

---

## 6. 논의 및 한계 (Discussion & Limitations)

5.10절이 각 실험의 절차적·통계적 한계를 정리했다면, 본 장에서는 그 결과와 위협 모델([`threat-model.md`](threat-model.md)), 인터페이스 규약([`docs/interfaces.md`](../interfaces.md) v1.7), 그리고 탐지 엔진 동작(`detection/README.md`, PR `#183` `d9a3471`·PR `#193` `1e5d1c3`)이 실제 병원 혈액 냉장고 운영 환경에 주는 의미와 확장 방향을 논의한다.

### 6.1 계측 채널 분리의 실제 적용

현재 테스트베드 MVP는 동일 격리망 브로커 위에서 `pwr`·`env`·`det`·`dashboard`마다 독립된 MQTT 계정, 기본 거부 정책의 Dynamic Security ACL, 고정 `clientid` 바인딩, 그리고 노드별 독립 32바이트 HMAC-SHA256 키를 적용해 논리적 분리를 구현한다([`docs/interfaces.md`](../interfaces.md) 1~2장, [`threat-model.md`](threat-model.md) 2장·5.1절). 기본 구성에서는 평문 포트 `1883`을 게이트웨이 호스트 내부(`127.0.0.1`)에만 열고 격리망 노출은 TLS 포트 `8883`으로 제한하며, CA 개인키는 일회성 초기화 뒤 오프라인 분리가 가능하도록 분리한다. 이러한 논리적 분리가 보장하는 것은 **제어망 계정이나 `env` 노드의 키($K_{\text{env}}$)만 탈취한 공격자가 브로커를 거쳐 `pwr` 토픽에 거짓 전력을 발행하거나, 자기 토픽에 `pwr` ID를 사칭하거나(`id_mismatch`), 타 노드의 연결 ID를 빼앗아 세션을 끊는 행위를 막는 범위**까지이다. 아울러 `det`의 `gt/#` 구독 차단과 `dashboard`의 구독 전용 최소 권한처럼 내부 구성요소 간 역할 경계 침범도 방지한다.

그러나 같은 네트워크와 브로커를 공유하는 논리적 분리만으로는 본 연구의 핵심 가정 A1("계측 채널은 공격자가 접근할 수 없다", [`threat-model.md`](threat-model.md) 3장·6.1절)을 실운영에서 보장할 수 없다. 첫째, `pwr`과 `env`가 동일한 무선 AP나 스위치를 쓰면 공유 AP 장악·무선 재밍·대역 포화만으로 `pwr` 메시지가 차단되어 물리 교차 검증의 가용성이 함께 무너진다. 둘째, 브로커 ACL과 HMAC 서명은 **메시지가 생성되기 전의 물리적 우회**를 막지 못한다. 설비에 물리적으로 접근한 공격자가 AC 전원선의 비접촉 CT·`PZEM-004T` 계측부를 탈거·우회하거나 계측 지점 하류에 외부 더미 부하를 병렬 연결하면, 정상 서명이 붙은 왜곡 전력이 그대로 수신된다. 셋째, `pwr` 노드 자체의 펌웨어나 키($K_{\text{pwr}}$)가 유출되면 열모델 입력 오염을 막기 위해 `pwr` 쪽으로 옮겨 둔 외기 온도(`Ta`)까지 함께 조작되어 전력·증발기 온도·표시 온도의 3중 검증이 동시에 무력화된다. 넷째, 게이트웨이 호스트·브로커·`chrony` NTP 서버 자체가 침해되는 상황(가정 A2 위반, [`threat-model.md`](threat-model.md) 6.2절)에서는 논리적 경계가 통째로 사라진다.

따라서 실제 운영 환경에서는 MVP의 논리적 분리에서 **물리적·이종 매체 망분리**로 이행해야 한다([`docs/interfaces.md`](../interfaces.md) 1장, [`threat-model.md`](threat-model.md) 2장). 구체적으로는 `pwr` 노드의 통신 경로를 제어망(`env`·원격 제어기)과 물리적으로 분리된 전용 유선 이더넷, 격리된 AP, 또는 별도 저전력 무선 링크(예: LPWAN)로 구성하고, AC 전원선 계측부·`Ta` 센서 배선도 제어망 케이블과 떨어뜨려야 한다. 별도 VLAN은 스위치를 함께 쓰므로 물리적 분리가 아니며 스위치가 장악되면 함께 무너지는 더 약한 대안이다. 여기에 분전반·CT 클램프·노드 외함의 시건 및 봉인으로 물리 우회와 더미 부하 연결을 어렵게 하고, 노드별 펌웨어·키 관리와 로컬 시간 동기화의 신뢰 경로(예: NTS 등 인증 NTP 확장, [`threat-model.md`](threat-model.md) 5.1절)를 보강해야 A1과 A2의 현실적 강도를 높일 수 있다. 다만 이러한 물리적 분리는 기존 시설의 배선·운영 비용을 수반하며, 본 테스트베드에서는 실물 물리 망분리의 구축 비용과 운영 부담을 재지 않았다.

물리적 분리를 갖추더라도 정전·단선·노드 고장·재시작에 따른 일시적 공백은 피할 수 없으므로, **무결성을 확인할 수 없는 상태를 정상 상태로 오인하지 않는 관제 절차**가 뒤따라야 한다. 규약 `v1.6`의 `power_lost`·`env_lost` 경보는 감시 근거가 약해지거나 사라진 구간을 위변조 경보와 구분해 노출한다([`docs/interfaces.md`](../interfaces.md) 4장). 또한 `det` 프로세스가 꺼져 있던 재시작 공백 동안 종료된 경보의 `end` 이벤트는 발행되지 않고 재시작 직후 `det/est`의 `alarm=false`로만 확인되며(`detection/README.md`), 공격이 끝난 뒤에도 `switch`처럼 다음 상태 전환 시점까지 점수가 남아 경보가 자동 해제되지 않을 수 있다(4.5절, `detection/README.md`). 따라서 운영 현장에서는 2026년 EFS 보도 사례([[19](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)])처럼 경보 수신 즉시 보관품 확인·긴급 이송과 설비 점검으로 이어지는 인적 대응 절차, 그리고 확인 후 경보를 수동 초기화하는 절차를 함께 설계해야 한다.

### 6.2 보안과 실시간성의 주고받기

암호화·서명 오버헤드와 연결 유지 전략의 관계는 5.2절 측정 결과에서 비교적 분명하게 드러난다. Apple M1 루프백(Mosquitto 2.0.11, QoS 1) 기준에서 HMAC-SHA256 서명은 페이로드를 `111 B`에서 `216 B`로 늘리고 전송 지연을 약 `0.02~0.03 ms` 늘렸으며, TLS는 새 연결 수립 시간을 약 `1.2 ms` 늘리는 데 그쳤다(5.2절 표 5·6). 지속 연결이 유지되는 환경이라면 `10초` 발행 주기와 `1분` 집계 주기에 비해 무시할 만한 비용이므로, 이 측정 범위에서는 기밀성과 종단 간 무결성을 함께 확보하는 `서명+TLS`를 기본값으로 택하는 것을 막을 만큼 비용이 크지 않았다. 다만 이 수치는 단일 데스크톱 루프백 결과이므로, 실제 임베디드 노드(ESP32)의 연산·전력 비용(`D7`)과 무선망의 TLS 레코드 크기 오버헤드는 재지 않았으며 기본값 선택은 ESP32 실측 뒤에 확정한다. 저전력·불안정 무선 환경에서 재연결이 잦아지면 핸드셰이크와 재전송 비용이 누적되어 실시간성과 가용성을 모두 떨어뜨릴 수 있으므로, 실제 배치에서는 지속 연결 유지와 오프라인 버퍼링 설계가 암호 알고리즘 선택만큼 중요하다고 추정된다.

보안과 실시간성의 충돌은 암호 연산보다 **신선도 창과 구간 마감 대기 설계**에서 훨씬 크게 나타난다. 규약 `v1.5`는 재전송 공격 차단을 위해 `det/*`에는 `30 s` 신선도 한도를 유지하면서, `tele`에는 펌웨어 보관 한도(10초 표본 360개 = 1시간)와 맞춘 `3,600 s` 한도를 두고 `30~3,600 s` 지연분을 `late`로 수용한다(이후 규약 `v1.7`에서 `det/alarm`은 `24시간`까지 `late`로 받고 `det/est`만 `30 s` 한도를 유지한다; [`docs/interfaces.md`](../interfaces.md) 6장). 5.4절(표 8, `#174` 수정 전 엔진)에서 확인되듯 `v1.4`처럼 `30 s`가 넘은 `late` 표본을 실시간에서 버리면 `35±2초` 지연(실제 중앙값 `52.3초`)에서 탐지가 `0/60`으로 멈추지만, 최대 `90 s` 대기를 허용한 `v1.5`에서는 `60/60`을 모두 탐지하고 평균 알림 지연 증가를 `0.9분`으로 묶었다(새 엔진 `#183` 재채점에서도 `35초` 조건 평균 `+0.84분`, 5.7절). 반대로 `90 s` 대기는 공짜가 아니다. `detection/README.md`("늦은 표본 기다리기")가 지적하듯 **한 채널이 완전히 끊기면 그동안의 모든 1분 구간이 90 s를 끝까지 기다리므로 다른 위변조 경보도 이전(15 s)보다 75 s 늦어지고**, 구간 종료 후 `15 s`를 넘겨 발행되는 `det/*`는 `ts`가 발행 시각으로 바뀌어 수신 측이 `bin_ts`를 기준으로 삼지 않으면 시각 해석이 어긋난다. B-06 수신 기록 재처리에서 분 종료 후 닫을 때까지 최대 시간은 `35±2초` 지연에서 `74초`(중앙값 `53초`)였으나(`detection/README.md`), `90 s`는 실험 지연 분포에 맞춘 값이므로 실제 현장 망에서의 최적 대기 시간은 재지 않았다.

두절 경보(`power_lost`, `env_lost`)는 보안 검사가 사실상 멈춘 구간을 숨기지 않기 위한 안전장치이지만 그 자체로 탐지나 복원을 대체하지는 못한다. 두 경보는 연속 `5분` 이상 또는 최근 `30분` 중 `15분` 이상 결측 시 `start`를 발행하고, 복구 시 `5분` 연속 들어왔고 최근 `30분` 중 없는 분이 `5분` 이하일 때 `end`를 발행한다(규약 `v1.6`; `end` 뒤에도 최근 `30분` 기록을 지우지 않아 기본값 기준 한 번 `6분` 이상 끊기면 복구 `25분`째에, `5분`이면 `5분`째에 끝나며 짧게 끊고 통과시키기를 되풀이하는 동안 경보가 켜졌다 꺼지기를 반복하지 않게 한다, `docs/interfaces.md` 4장, `detection/README.md`). 에뮬레이터 실험(시드 5)에서 `power_lost`는 `10·30·60·120분` 전력 차단 모두 `5분째`에 시작을 알렸으며, 통신 손실만 준 조건(1~20%, 시드 60개)에서는 `2분` 이하 연속 결측에 `env_lost`가 한 번도 울리지 않았다(`detection/README.md`). 그러나 `env_lost`가 유지되는 동안에는 비교할 보고 온도가 없어 위변조 검사가 멈추며, **`#174`·`#183`을 넣기 전 엔진(`#157`)**의 `90분` 완전 차단 실험(시드 16개, 정식 모델)에서 `60~90분` 복원 오차 중앙값은 공격이 없을 때 `0.07 °C`(최대 `0.19 °C`)였으나 `compoff_replay`에서는 `0.41 °C`(최대 `0.94 °C`), `defrost_replay`에서는 `1.29 °C`(최대 `1.52 °C`, 실제 변화 `9.4 °C`)였다(`detection/README.md`). 고친 엔진(`#174`·`#183`)으로는 다시 재지 않았다. 현장에서는 두절 경보를 "정상 유지 중"이 아니라 "공격 여부를 확인할 수 없는 점검 대상 상태"로 취급해야 하며, 장기간 운영 시의 두절 경보 빈도와 경보 피로도는 재지 않았다.

가장 까다로운 주고받기는 **전력 채널을 골라 막는 표적 공격**과 결측 중 오경보 억제 규칙 사이에서 나타난다(`detection/README.md`, "전력이 빠진 동안의 위변조 검사"). `#183` 기준 공격 시작과 함께 전력을 완전히 차단하면 `T`·`P` 동시 위조 재생 공격 2종의 탐지가 각각 `20/20`에서 `11/20`으로 크게 떨어지지만(`#173` 전 `5/20`), `5분째`에 `power_lost`가 울려 완전 은폐는 막힌다. 반대로 `power_lost`를 피하려고 `10분마다 4분씩` 막으면 `offset`·`drift`·재생 2종이 모두 `20/20` 탐지되는 대신 지연 중앙값이 재생 공격 `0~4분 → 7.5분`, `drift` `37분 → 42.5분`으로 늘어난다(`5분마다 4분씩` 막아도 네 종류 모두 `20/20` 탐지되나 재생 `9분`, `drift` `46.5분`으로 늦어지며 이때는 `power_lost`가 함께 울린다). 더 정교한 공격자가 **압축기가 켜지고 꺼지는 순간만 골라 `4분씩` 막으면** `power_lost`를 울리지 않으면서도 `drift` 지연 중앙값이 `36.5분 → 50.5분`으로 늦어지고(`#173` 전 `35.5 → 39분`; `0.6 °C` 위조와 재생 2종 지연은 변화 없음, 5.7절), 같은 순간에 온도·압력을 `1분만` 막아도 `virtual`과 `virtual_pt`가 그 분을 포함해 `6분` 동안 판단을 멈춘다(이 방법만 단독으로 쓴 공격의 지연은 재지 않았다). **두절 중 제상 오경보를 줄인 `#190` 수정(표 16~17, 가상 냉장고 한 대)은 이 주고받기를 더욱 분명히 보여 준다.** 제상과 겹친 두절 오경보를 `113/136`에서 `2/136`으로(같은 시드 34개 재사용), 무작위 시각 오경보를 `33/240`에서 `3/240`으로(시드 60개 재사용) 줄인 대가로, 전력을 완전히 막은 공격(시드 40개)의 지연이 `drift` `44.0 → 51.0분`, `0.6 °C` 낮춤 `11.0 → 14.0분`, 제상 30분 전 `0.6 °C` 낮춤 `4.0 → 18.0분`으로 늘었다. **재생 공격 두 종류의 탐지도 각각 `20/40`에서 `15/40`으로 낮아졌다.** 전력 완전 차단 시 두 재생 공격은 탐지기가 받는 값이 시드 40개 모두에서 같아 독립된 확인이 아니며, 줄어든 5회 중 4회는 옛 오경보로 우연히 잡던 것이고 1회는 공격 1분째의 어긋남을 숨은 제상으로 넘겨 실제로 잃은 탐지다(공통 탐지 15회 중 1회는 `1 → 39분` 지연, 중앙값 `1분` 유지; [PR #196](https://github.com/Jakpae/blood-fridge-testbed/pull/196)). 부분 차단(`10분마다 4분`, `5분마다 4분`, 전환 시점 `4분`, 시드 40개)에서는 `drift`, `compoff_replay`, `0.6 °C` 낮춤을 모두 `40/40` 탐지하고 지연이 `0~3분`만 늘었지만, `120분` 전력 두절에서는 여전히 `virtual` 오경보가 남는다(무작위 시각 `3/60`, 제상 겹침 `2/34`). B-09 `#190` 재측정(표 18~20, `#183` → `#190`, 가상 냉장고 1대, 같은 시드 60개 재사용)에서도 같은 교환 관계가 나타났다. 두 채널 손실 정상 오경보 회차가 `19 → 2 / 1,200회`로 줄어든 대신, 두 채널 손실 공격 `8,400회`의 탐지가 `8,250 → 8,249`(`spike` `1회` 미탐, 5분 연속 20% `52 → 51 / 60`)가 되었고, 두 엔진이 모두 잡은 회차 중 `74회`가 늦어졌으며(중앙값 `10.5분`, 최대 `46분`) 빨라진 회차는 없었다. 또한 두 채널 15분 연속 5% 손실의 `drift`가 보류에서 악화로 바뀌었고(평균 지연 증가 `2.00 → 2.77분`), 30분 연속 20% 평균 지연도 `drift` `44.18 → 46.18분`, `multi` `4.87 → 6.25분`, `offset` `4.57 → 5.80분`으로 늘었다. 이는 두절 중 오경보를 줄이려고 보류 규칙을 보수적으로 둘수록(예: 압축기 전환 시각 불명까지 허용 시 개발용 시드에서 `drift` 지연 `49 → 57분`) 경계 시점을 노린 회피 공격에 더 많은 시간을 내주게 되는 구조적 한계를 뜻하므로, 두절 판정 기준을 단순히 더 짧게 조이기보다 6.1절의 물리적 분리와 반복적 전환 시점 결측 감시를 병행하는 방향이 타당하다.

### 6.3 모델의 한계와 확장

현재 열모델과 가상 센서가 의존하는 가장 큰 물리적 사각지대는 **전력으로 관측되지 않는 열 유입(문 열림)**과 **과냉 방향 은폐**이다([`threat-model.md`](threat-model.md) 6.2절 3·6항). 냉장고 문을 강제로 열어두거나 틈을 고정해 고내 온도를 올리면서 표시 온도를 조작하면 소비 전력 파형에는 뚜렷한 외부 열 유입 근거가 남지 않는데, 표시 온도만 속이면 증발기 온도로 추정한 값과 어긋나 `virtual`이 잡을 가능성이 있으나(재지 않았다) 온도와 증발기 온도를 함께 속이면 전력으로 드러나지 않아 놓칠 수 있다. 또한 일상적인 문 열림에 따른 오경보를 피하기 위해 한 방향(`보고값 < 예측`, 과열 은폐)만 누적하는 것은 `thermal`·`thermal_P`뿐이며(`simulation/detect.py:78`), `virtual`, `virtual_pt`, `switch`, `cusum_T` 등은 양방향으로 검사한다. 따라서 실제 온도가 보관 하한 `1 °C` 아래로 떨어져 동결 위험이 생기는 상황을 정상(`4 °C`)으로 속이는 **과냉 방향 공격**에서도 온도만 속이면 `virtual`이 잡을 가능성이 있지만(재지 않았다), 온도와 증발기 온도를 함께 속이면 열모델 검사가 이 방향을 보지 않아 놓칠 수 있고 `switch`로 잡히는지도 재지 않았다. 실제 배포형 모델로 확장하려면 신뢰 채널(`pwr` 측)에 비접촉 도어 리드 스위치를 붙여 문 열림 구간을 명시적 외란으로 분리하고, 문이 닫힌 정상 구간에 한해 열모델 검사를 과열·과냉 양측으로 넓히는 방안이 자연스럽다. 다만 리드 스위치 결합 시 문 열림 오경보 억제와 과냉 공격 탐지 성능이 얼마나 개선되는지는 재지 않았다.

두 번째 실운영 과제는 **기계적 고장과 사이버 공격의 구분**이다([`threat-model.md`](threat-model.md) 6.2절 4항). 냉매 누설, 도어 개스킷 파손, 응축기 막힘, 압축기 효율 저하 같은 비악의적 설비 고장도 열모델 잔차와 증발기 포화온도($T_e$) 거동을 정상에서 벗어나게 하므로, 현재 탐지기는 이를 위변조 공격과 자동 분리하지 못한다. 혈액 보관 현장에서 경보가 발생할 때마다 보안 침해와 설비 고장을 구분하지 못하면 불필요한 혼선이나 대응 지연이 생길 수 있다. 향후에는 단기 잔차 크기뿐 아니라 이상이 진행되는 시간 척도(갑작스러운 위조·재생 대 수일~수주에 걸친 냉각 효율 저하), 외기 온도(`Ta`) 변화 대비 압축기 가동률 추세, 그리고 전력과 `Te`의 장기 상관 변화를 함께 관찰해 고장 후보와 공격 후보를 나누는 확장이 필요하다. 다만 실물 고장 시계열이 없으므로 이러한 분류 가능성과 정확도는 재지 않았다.

세 번째 한계는 **인버터(가변속) 압축기 및 비압축기 설비로의 일반화**이다([`threat-model.md`](threat-model.md) 3장·6.2절 5항). 현재 `PowerState`의 3-성분 GMM과 `PlantThermal`·`PlantVirtual`의 이진 제어 변수($u_k, d_k \in \{0, 1\}$)는 대기·냉각·제상 상태가 유효전력 수준으로 뚜렷이 갈리는 정속형 냉장고 가정(A4)에 묶여 있다(4.2~4.3절). 반면 인버터 냉장고는 부하에 따라 소비 전력이 연속적으로 변해 운전 상태가 중첩되므로([[9](https://doi.org/10.3390/en15010341)]), 이산 상태 분류를 그대로 쓰기 어렵다(증발기 배관 구조가 없는 펠티어 방식도 동일하게 제외된다; 시험하지 않았다). 인버터 냉장고에 적용하려면 3-상태 GMM을 걷어내고 **연속 유효전력 $W$를 직접 열역학 입력으로 받아 냉각 출력을 추정하는 연속 회귀형 열모델**로 구조를 다시 설계해야 하며, 이 확장 모델이 분포 밖 과열 구간에서도 현재 물리-ML 하이브리드와 같은 외삽 안전성을 유지할지는 재지 않았다.

네 번째 한계는 **가상 냉장고 기반 평가와 동일 시뮬레이션 학습·평가의 간극**이다(5.7절, 5.8절, 5.10절 2항). 5.3~5.7절의 수치는 가상 냉장고 한 대(`fr01`)의 값이고, 5.8절만 가상 냉장고 8대(`fr01`~`fr08`)를 시험했다. 다만 8대도 단열·냉각 능력·히터·전력만 다르고 물리식의 형태가 같으며, 모든 절에서 학습과 평가가 같은 시뮬레이션으로 생성되었다. 실제 냉장고에서는 센서 부착 위치에 따른 열 지연, 서리 누적에 따른 냉각 효율 변동, 증발기 배관 표면 온도(`Te`)와 실제 냉매 포화압력 사이의 열저항, 그리고 `HIDDEN_CYCLE_MIN = 5분`보다 짧은 압축기 주기처럼 시뮬레이터가 단순화한 현상이 드러날 수 있다(`detection/README.md`). 또한 `def_floor`와 검벨 기반 임계값(`MODEL_VERSION = 2`), 그리고 `#190`에서 정상 자료로부터 배우는 제상 주기·길이(`art["defrost"]`)도 설비별 정상 특성에 의존하므로, 제상 간격이 크게 바뀌는 실물 냉장고에서는 숨은 제상 허용 조건을 다시 확인해야 하고 본 논문의 수치를 실물 냉장고의 보증 성능으로 해석해서는 안 된다(`detection/README.md`, [PR #193](https://github.com/Jakpae/blood-fridge-testbed/pull/193)). 후속 실물 확장(EXP-D)에서는 복수 기종의 실측 데이터로 보정·검증 절차를 처음부터 다시 수행해야 한다.

마지막으로 PR `#183` 엔진 개선은 전체 오경보를 크게 낮추면서도 **손실에 민감해진 `drift`와 남은 `switch` 오경보**라는 구체적 조정 과제를 남겼다(5.7절). 압력이 빠진 뒤 판단을 보류하는 규칙 탓에 `drift`는 `2분` 연속 `20%` 손실에서 탐지가 늦어졌고(B-09 `#174`+`#183` 합친 효과: 두 채널 `40.0 → 44.8분`, 온도만 `38.7 → 41.2분`, 악화 판정 `7 → 15`; 9000번대 시드 `#183` 효과: 두 채널 `39.7 → 42.2분`, 온도만 `37.7 → 39.1분`), 보류 규칙을 느슨하게 하는 두 대안은 개발 시드에서 `drift` 이득이 `1~2분`에 불과한 반면 `5분` 손실에서 오경보가 늘어 버려졌다. 이어 `#190` B-09 재측정(`#183` → `#190`, 표 18·20)에서도 두 채널 15분 연속 5% 손실의 `drift` 판정이 보류에서 악화로 바뀌었고(평균 지연 증가 `2.00 → 2.77분`), 30분 연속 20% 평균 지연이 `44.18 → 46.18분`으로 더 늘었다. 또한 무손실 `1,000일`에 남은 오경보 `20건` 중 `switch` `15건`(`virtual_pt` `5건`)은 주변 온도 의존성(`1 °C당 0.003 °C`)과 주기 간 지속성(자기상관 `0.04` 이하)이 모두 기각된 우연한 오차 겹침(꺼짐 온도 어긋남 표준편차 `1.14` > 여유값 `1`)으로 판단했다(5.7절 표 15). 개발 시드에서 `switch` 임계값을 `4.6`에서 `7.0`으로 올리면 오경보는 `16건 → 10건`으로 줄지만 `drift` 평균 지연이 `35.9분 → 37.8분`으로 늘어나 `4.6`을 유지했으나, 실제 현장에서는 허용 오경보율에 맞춰 임계값을 상향하거나 다수 모듈 교차 확인 뒤 경보를 격상하는 운영 정책을 선택할 수 있다(다수 모듈 교차 확인의 효과는 재지 않았다).

---

## 7. 결론 및 향후 연구 (Conclusion & Future Work)

본 논문은 대역 외 전력·외기 온도 계측 채널, 앞뒤 두 분의 운전 상태를 반영한 열물리-기계학습 하이브리드 실시간 탐지·복원 엔진, 그리고 HMAC-SHA256 서명 봉투·TLS·ACL 기반 경량 보안 MQTT 파이프라인을 결합한 혈액 냉장고 위변조 대응 테스트베드를 설계하고 에뮬레이터 및 PC 환경에서 평가하였다. 현재까지 얻은 결과로 1차 연구 질문(RQ1~RQ3)에 답하면 다음과 같으며, **실제 ESP32와 실물 냉장고 측정은 아직 없다.**

- **RQ1 (전송 무결성 및 네트워크 공격 차단)**: 결정적 무결성 검증 함수 `verify()`를 테스트용 Mosquitto 브로커 경유로 시험한 EXP-A(5.1절)에서 거부 대상 12종(공격 10종 + 시계 이상 노드 2종)을 각각 100/100 기대 실패 코드로 거부하고, 지연 대조군(`late_control`) 100/100을 `late`로, 정상 대조군 2,207/2,207을 `ok`로 수용하였다. 이는 결정적 검증 로직이 시험한 경로에서 일관되게 동작함을 확인한 것이며 확률적 차단율이 아니다. 순서가 뒤바뀐 늦은 표본, 중간자 변조(`A-09`), 브로커 ACL 차단, `clientid` 바인딩, TLS 경로, 수집기 재시작 직후 재전송은 본 반복 실험에서 제외되어 별도 검증이 필요하다.
- **RQ2 (통신 손실·지연과 실시간 물리 탐지·복원 강건성)**: `#190` 엔진과 가상 냉장고 1대(`fr01`)의 B-09 오프라인 순수 드롭 재측정(5.7절 표 18~20, 시드 2026~2085)에서 가설 H2a 범위(손실 1·5%, 독립 및 2분 이하 연속) 56개 비교는 충족 53·보류 3·악화 0으로 **대부분 유지됐지만 전체가 확인된 것은 아니다**(전체 280개 비교는 148/82/50). 두 채널 손실 정상 회차 오경보는 2/1,200회였고(표 19), 두절 중 제상 오경보 수정으로 제상 겹침 두절은 113/136 → 2/136, 무작위 시각 두절은 33/240 → 3/240으로 줄었으나(표 16), 전력을 완전히 막은 공격에서는 재생 공격 탐지 감소(20/40 → 15/40)와 `drift` 지연 증가(중앙값 44.0 → 51.0분)가 뒤따랐다(표 17). 가상 냉장고 8대 탐색적 시험(5.8절 표 21, `#190` 엔진, 같은 시드 재사용으로 합계는 독립 시행이 아님)에서는 공격 7종 × 시드 30회에서 손실 없을 때 8대 모두 207/210(평균 지연 9.3~11.1분, 경보 중 평균 복원 오차 0.11~0.15 °C), 2분씩 20% 끊길 때 8대 모두 206/210(평균 지연 11.7~13.8분), 30분씩 20% 끊길 때 7대 202/210·가장 나쁜 `fr02` 200/210(평균 지연 15.4~20.6분)을 탐지했고, 정상 960일 위변조 오경보는 6건(냉장고별 0~2건, 합계 0.006건/일, 독립 가정 단측 95% 상한 0.012건/일)이었다. 다만 5.3~5.7절은 1대, 5.8절은 8대이지만 모두 물리식의 형태가 같고 학습과 평가가 같은 시뮬레이션에서 나왔다.
- **RQ3 (보안 전송 모드별 자원 오버헤드 및 처리 부하)**: 현재까지 PC·M1 수준에서만 측정하였다. Apple M1 루프백(EXP-C, 5.2절)에서 HMAC-SHA256 서명은 페이로드를 111 B에서 216 B로 늘리고 전송 지연 중앙값을 약 0.02~0.03 ms 늘렸으며, TLS는 새 연결 수립 시간을 약 1.2 ms 늘렸다. PC(`Ryzen 5 7500F`) 게이트웨이 탐지 부하 측정(C-06, 5.9절, `#190` 엔진)에서는 동시 탐지기 1·4·8대에서 1대당 1분 처리 시간 중앙값이 15.2·16.7·22.1 ms(최대 66.1 ms)였고 메모리는 대당 약 155 MB였다. 60초 주기에 비해 PC CPU 부담은 작지만 대수가 늘면 메모리를 먼저 살펴야 한다. **ESP32의 암호 연산 시간, 무선 전송 지연, 소비 전력·에너지는 아직 재지 않았으며 남은 일이다.**

**향후 연구.** 남은 핵심 과제는 네 가지다. 첫째, 준비된 측정 펌웨어(`firmware/bench/`)와 시험 브로커·분석 도구를 이용해 **실제 ESP32 노드에서 보안 전송 비용을 실측(`#230`)**하고 pcap 기반 와이어 바이트를 확보한다. 둘째, `D8` 안전 범위(`env` 센서 위조 + 릴레이 압축기 차단까지 실물 수행, 히터 강제 가동은 에뮬레이터 전용 또는 온도 컷오프 안전장치 필수) 아래에서 **실물 소형 냉장고 보정과 위변조 탐지·복원 실험(RQ4, EXP-D)**을 수행해 시뮬레이션과 실물 사이의 간극을 확인한다. 셋째, **Raspberry Pi에서 C-06 게이트웨이 탐지 부하를 측정(`#231`)**하고 MQTT 브로커·InfluxDB·대시보드 부하까지 함께 본다. 넷째, 대기·냉각·제상이 명확히 갈리는 정속형 가정(A4)을 넘어, **인버터(가변속) 냉장고용 연속 유효전력 기반 열모델**과 고장-공격 구분, 도어 리드 스위치를 이용한 문 열림·과냉 은폐 대응으로 확장한다.

---

## 참고문헌 (`literature.md` 항목 1:1 매핑)

1. (`literature.md` 1.1) Y. Liu, P. Ning, and M. K. Reiter, "False data injection attacks against state estimation in electric power grids," *ACM Transactions on Information and System Security*, vol. 14, no. 1, pp. 1–33, 2011. DOI: [https://doi.org/10.1145/1952982.1952995](https://doi.org/10.1145/1952982.1952995)
2. (`literature.md` 1.2) A. A. Cárdenas, S. Amin, Z.-S. Lin, Y.-L. Huang, C.-Y. Huang, and S. Sastry, "Attacks against process control systems," in *Proc. 6th ACM Symp. Information, Computer and Communications Security (ASIACCS)*, 2011, pp. 355–366. DOI: [https://doi.org/10.1145/1966913.1966959](https://doi.org/10.1145/1966913.1966959)
3. (`literature.md` 1.3) D. I. Urbina et al., "Limiting the Impact of Stealthy Attacks on Industrial Control Systems," in *Proc. ACM SIGSAC Conf. Computer and Communications Security (CCS)*, 2016, pp. 1092–1105. DOI: [https://doi.org/10.1145/2976749.2978388](https://doi.org/10.1145/2976749.2978388)
4. (`literature.md` 1.4) J. Giraldo et al., "A Survey of Physics-Based Attack Detection in Cyber-Physical Systems," *ACM Computing Surveys*, vol. 51, no. 4, pp. 1–36, 2018. DOI: [https://doi.org/10.1145/3203245](https://doi.org/10.1145/3203245)
5. (`literature.md` 1.5) Y. Mo and B. Sinopoli, "Secure control against replay attacks," in *Proc. 47th Annual Allerton Conf. Communication, Control, and Computing*, 2009, pp. 911–918. DOI: [https://doi.org/10.1109/ALLERTON.2009.5394956](https://doi.org/10.1109/ALLERTON.2009.5394956)
6. (`literature.md` 1.6) E. S. Page, "Continuous Inspection Schemes," *Biometrika*, vol. 41, no. 1–2, pp. 100–115, 1954. DOI: [https://doi.org/10.1093/biomet/41.1-2.100](https://doi.org/10.1093/biomet/41.1-2.100)
7. (`literature.md` 2.1) G. W. Hart, "Nonintrusive appliance load monitoring," *Proceedings of the IEEE*, vol. 80, no. 12, pp. 1870–1891, 1992. DOI: [https://doi.org/10.1109/5.192069](https://doi.org/10.1109/5.192069)
8. (`literature.md` 2.2) J. Kelly and W. Knottenbelt, "Neural NILM," in *Proc. 2nd ACM Int. Conf. Embedded Systems for Energy-Efficient Built Environments (BuildSys)*, 2015, pp. 55–64. DOI: [https://doi.org/10.1145/2821650.2821672](https://doi.org/10.1145/2821650.2821672)
9. (`literature.md` 2.3) A. Rafati, H. R. Shaker, and S. Ghahghahzadeh, "Fault Detection and Efficiency Assessment for HVAC Systems Using Non-Intrusive Load Monitoring: A Review," *Energies*, vol. 15, no. 1, p. 341, 2022. DOI: [https://doi.org/10.3390/en15010341](https://doi.org/10.3390/en15010341)
10. (`literature.md` 2.4) S. S. Clark et al., "WattsUpDoc: Power Side Channels to Nonintrusively Discover Untargeted Malware on Embedded Medical Devices," in *Proc. USENIX Workshop on Health Information Technologies (HealthTech '13)*, 2013. URL: [https://www.usenix.org/conference/healthtech13/workshop-program/presentation/Clark](https://www.usenix.org/conference/healthtech13/workshop-program/presentation/Clark)
11. (`literature.md` 2.5) Y.-J. Xiao, W.-Y. Xu, Z.-H. Jia, Z.-R. Ma, and D.-L. Qi, "NIPAD: a non-invasive power-based anomaly detection scheme for programmable logic controllers," *Frontiers of Information Technology & Electronic Engineering*, vol. 18, no. 4, pp. 519–534, 2017. DOI: [https://doi.org/10.1631/FITEE.1601540](https://doi.org/10.1631/FITEE.1601540)
12. (`literature.md` 2.6) S. Li et al., "PowerGuard: Using Power Side-Channel Signals to Secure Motion Controllers in ICS," *IEEE Transactions on Information Forensics and Security*, vol. 19, pp. 8275–8290, 2024. DOI: [https://doi.org/10.1109/TIFS.2024.3451362](https://doi.org/10.1109/TIFS.2024.3451362)
13. (`literature.md` 3.1) A. Abarca, M. de la Fuente, J. M. Abril, A. García, and F. Pérez-Ocón, "Intelligent sensor for tracking and monitoring of blood temperature and hemoderivatives used for transfusions," *Sensors and Actuators A: Physical*, vol. 152, no. 2, pp. 241–247, 2009. DOI: [https://doi.org/10.1016/j.sna.2009.03.018](https://doi.org/10.1016/j.sna.2009.03.018)
14. (`literature.md` 3.2) L. W. Dusseljee-Peute, R. Van der Togt, B. Jansen, and M. W. Jaspers, "The Value of Radio Frequency Identification in Quality Management of the Blood Transfusion Chain in an Academic Hospital Setting," *JMIR Medical Informatics*, vol. 7, no. 3, p. e9510, 2019. DOI: [https://doi.org/10.2196/medinform.9510](https://doi.org/10.2196/medinform.9510)
15. (`literature.md` 3.3) S. Kim, J. Kim, and D. Kim, "Implementation of a Blood Cold Chain System Using Blockchain Technology," *Applied Sciences*, vol. 10, no. 9, p. 3330, 2020. DOI: [https://doi.org/10.3390/app10093330](https://doi.org/10.3390/app10093330)
16. (`literature.md` 3.4) R. Singh, A. D. Dwivedi, and G. Srivastava, "Internet of Things Based Blockchain for Temperature Monitoring and Counterfeit Pharmaceutical Prevention," *Sensors*, vol. 20, no. 14, p. 3951, 2020. DOI: [https://doi.org/10.3390/s20143951](https://doi.org/10.3390/s20143951)
17. (`literature.md` 3장 배경 출처 1) CERT-FR (ANSSI), `CERTFR-2026-ALE-012`, *"Incident de sécurité ciblant les contrôleurs à distance des installations de réfrigération,"* 2026-10-12 (최초 발행) – 2026-12-01 (종료). URL: [https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/](https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/)
18. (`literature.md` 3장 배경 출처 2) S. Gatlan, "Cyberattack shuts down refrigerators at French supermarkets," *BleepingComputer*, Oct. 12, 2026. URL: [https://www.bleepingcomputer.com/news/security/cyberattack-shuts-down-refrigerators-at-french-supermarkets/](https://www.bleepingcomputer.com/news/security/cyberattack-shuts-down-refrigerators-at-french-supermarkets/)
19. (`literature.md` 3장 배경 출처 3) L. Abrams, "Cyberattack disrupts blood storage refrigeration systems in France," *BleepingComputer*, Nov. 4, 2026. URL: [https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)
20. (`literature.md` 4.1) S. Katsikeas et al., "Lightweight & secure industrial IoT communications via the MQ telemetry transport protocol," in *Proc. IEEE Symp. Computers and Communications (ISCC)*, 2017, pp. 1193–1200. DOI: [https://doi.org/10.1109/ISCC.2017.8024687](https://doi.org/10.1109/ISCC.2017.8024687)
21. (`literature.md` 4.2) E. B. Sanjuan, I. A. Cardiel, J. A. Cerrada, and C. Cerrada, "Message Queuing Telemetry Transport (MQTT) Security: A Cryptographic Smart Card Approach," *IEEE Access*, vol. 8, pp. 115051–115062, 2020. DOI: [https://doi.org/10.1109/ACCESS.2020.3003998](https://doi.org/10.1109/ACCESS.2020.3003998)
22. (`literature.md` 4.3) J. Westphall, L. Loffi, C. M. Westphall, and J. E. Martina, "CoAP + DTLS: A Comprehensive Overview of Cryptographic Performance on an IOT Scenario," in *Proc. IEEE Sensors Applications Symp. (SAS)*, 2020, pp. 1–6. DOI: [https://doi.org/10.1109/SAS48726.2020.9220033](https://doi.org/10.1109/SAS48726.2020.9220033)
23. (`literature.md` 4.4) V. Seoane, C. Garcia-Rubio, F. Almenares, and C. Campo, "Performance evaluation of CoAP and MQTT with security support for IoT environments," *Computer Networks*, vol. 197, p. 108338, 2021. DOI: [https://doi.org/10.1016/j.comnet.2021.108338](https://doi.org/10.1016/j.comnet.2021.108338)
24. (`literature.md` 4.5) V. Dimov, E. Kirdan, and M.-O. Pahl, "Resource tradeoffs for TLS-secured MQTT-based IoT Management," in *Proc. IEEE/IFIP Network Operations and Management Symp. (NOMS)*, 2022, pp. 1–6. DOI: [https://doi.org/10.1109/NOMS54207.2022.9789806](https://doi.org/10.1109/NOMS54207.2022.9789806)
25. (`literature.md` 5.1) B. Sinopoli, L. Schenato, M. Franceschetti, K. Poolla, M. I. Jordan, and S. S. Sastry, "Kalman Filtering With Intermittent Observations," *IEEE Transactions on Automatic Control*, vol. 49, no. 9, pp. 1453–1464, 2004. DOI: [https://doi.org/10.1109/TAC.2004.834121](https://doi.org/10.1109/TAC.2004.834121)
26. (`literature.md` 5.2) D. Ding, Q.-L. Han, Y. Xiang, X. Ge, and X.-M. Zhang, "A survey on security control and attack detection for industrial cyber-physical systems," *Neurocomputing*, vol. 275, pp. 1674–1683, 2018. DOI: [https://doi.org/10.1016/j.neucom.2017.10.009](https://doi.org/10.1016/j.neucom.2017.10.009)
27. (`literature.md` 5.3) R. E. Abbadi and H. Jamouli, "Stabilization of Cyber Physical System with Data Packet Dropout and Replay Attack via Switching System Approach," in *Proc. 4th Conf. Control and Fault Tolerant Systems (SysTol)*, 2019, pp. 325–329. DOI: [https://doi.org/10.1109/SYSTOL.2019.8864787](https://doi.org/10.1109/SYSTOL.2019.8864787)
28. (`literature.md` 5.4) A. Sargolzaei, K. Yazdani, A. Abbaspour, C. D. Crane, and W. E. Dixon, "Detection and Mitigation of False Data Injection Attacks in Networked Control Systems," *IEEE Transactions on Industrial Informatics*, vol. 16, no. 6, pp. 4281–4292, 2020. DOI: [https://doi.org/10.1109/TII.2019.2952067](https://doi.org/10.1109/TII.2019.2952067)
29. (`literature.md` 3장 배경 공식 규정) U.S. FDA, `21 CFR § 640.11(a)`, *Additional Standards for Human Blood and Blood Products — Red Blood Cells: Storage* (1–6 °C). URL: [https://www.law.cornell.edu/cfr/text/21/640.11](https://www.law.cornell.edu/cfr/text/21/640.11)
30. (`threat-model.md` 인용) NIST, *Guide to Operational Technology (OT) Security*, NIST Special Publication 800-82 Rev. 3. DOI: [https://doi.org/10.6028/NIST.SP.800-82r3](https://doi.org/10.6028/NIST.SP.800-82r3) *(저자 목록·발행월 등 서지 세부 항목은 `(미확인)`, DOI는 `threat-model.md` 인용 기준)*
31. (`literature.md` 1.7) D. Chen, Q. Z. Sun, and Y. Qiao, "Defending against cyber-attacks in building HVAC systems through energy performance evaluation using a physics-informed dynamic Bayesian network (PIDBN)," *Energy*, vol. 322, 135369, 2025. DOI: [https://doi.org/10.1016/j.energy.2025.135369](https://doi.org/10.1016/j.energy.2025.135369)
