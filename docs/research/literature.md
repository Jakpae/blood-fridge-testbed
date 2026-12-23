# 선행연구 조사 (`literature.md`)

본 문서는 혈액 냉장고 센서 위변조 탐지·복원 테스트베드 연구(이슈 #9)의 선행연구를 5개 분야로 나누어 정리한다.
모든 학술 문헌은 `doi.org` 메타데이터(CSL-JSON) 또는 공식 학회 페이지 접속으로 실존 여부를 직접 확인한 것만 수록하였다(총 **26편**, 배경 사건 공식 보안 경보 1건·보도 2건 별도 표기).

> 조사 기준일: 2026-12-20
> 연구 기준선: [`README.md`](../../README.md), [`simulation/README.md`](../../simulation/README.md), [`docs/interfaces.md`](../interfaces.md), PR #17(`detection/README.md`)

---

## 요약 매트릭스 (분야별 분포)

| 분야 | 수록 편수 | 핵심 키워드 | 본 연구와의 연결점 |
| --- | ---: | --- | --- |
| 1. ICS/OT FDI 탐지 및 물리 모델 기반 이상 탐지 | 7편 | FDI, 스텔스 공격, CUSUM, 물리 워터마킹, PIDBN | 1차 열모델 + 단측 CUSUM + 다중 신호 원인 판별의 이론적 토대 |
| 2. 전력 사이드채널 및 NILM 기반 기기 상태 추정·보안 | 6편 | NILM, 전력 사이드채널, 비침습 PLC·의료기기 감시 | 제어망과 분리된 전력 계측(`pwr`)으로 냉장고 운전 상태(대기·냉각·제상)를 추정하는 근거 |
| 3. 콜드체인 및 혈액 보관 모니터링 보안 | 4편 (+공식 경보 1건·보도 2건) | 혈액 콜드체인, RFID/IoT 온도 모니터링, 블록체인 무결성 | 1~6°C 보관 기준과 기존 IoT·블록체인 방식의 "센서 단 위조" 한계 규명 |
| 4. MQTT·CoAP 보안과 경량 인증(HMAC, TLS, DTLS) 오버헤드 | 5편 | MQTT/TLS, CoAP/DTLS, 경량 인증, 바이트·지연·전력 비용 | `docs/interfaces.md`의 HMAC-SHA256 봉투 vs TLS 8883 오버헤드 실험(#8) 설계 근거 |
| 5. 통신 손실·지연이 상태 추정 및 이상 탐지에 미치는 영향 | 4편 | 패킷 손실, 간헐적 관측, 네트워크 제어시스템(NCS) 공격 탐지 | `tc netem` 기반 손실률(0~20%)·지연 조건에서의 탐지 지연·복원 오차 분석 근거 |

---

## 1. ICS/OT 센서 거짓 데이터 주입(FDI) 탐지 및 물리 모델 기반 이상 탐지

### 1.1 Liu, Ning, Reiter (2011) — 전력망 상태 추정 대상 거짓 데이터 주입 공격
- **서지**: Yao Liu, Peng Ning, Michael K. Reiter, "False data injection attacks against state estimation in electric power grids," *ACM Transactions on Information and System Security (TISSEC)*, vol. 14, no. 1, pp. 1–33, 2011.
- **링크**: [https://doi.org/10.1145/1952982.1952995](https://doi.org/10.1145/1952982.1952995)
- **요약**:
  전력망의 DC 상태 추정기에서 기존 불량 데이터 탐지(residual 기반 검사)를 완전히 우회할 수 있는 거짓 데이터 주입(False Data Injection, FDI) 공격을 수학적으로 정식화하였다.
  공격자가 시스템 행렬(물리 토폴로지)을 알면, 측정 벡터에 특정 부분공간의 오차를 더해 잔차를 0으로 유지한 채 상태 추정값을 임의로 왜곡할 수 있음을 보였다.
  또한 공격자가 일부 계측기만 접근 가능하거나 제한된 자원을 가진 상황에서의 공격 구성 가능성과, 소수의 핵심 계측기를 보호하여 공격을 차단하는 방어 전략을 분석하였다.
  이 연구는 센서 값의 통계적 이상 여부만으로는 물리적으로 일관되게 조작된 위조 공격을 막을 수 없다는 점을 입증한 고전적 출발점이다.
- **이 연구와의 차이점**:
  전력망 선형 대수 방정식 기반의 정적 상태 추정을 다루며, 신뢰 채널의 물리적 분리보다는 일부 기존 센서의 보호 배치에 초점을 맞춘다.
  본 연구는 혈액 냉장고의 시계열 동적 열모델을 다루고, 공격자가 온도(`T`)와 압력/증발기 온도(`P`/`Te`)를 일관되게 함께 위조(`multi`, `defrost_replay`, `compoff_replay`)하더라도 제어망과 분리된 전력 계측 채널(`pwr`)로 물리적 모순을 검출하고 실제 온도까지 복원한다.

### 1.2 Cárdenas et al. (2011) — 공정 제어 시스템 공격 위험 평가 및 물리 기반 탐지
- **서지**: Alvaro A. Cárdenas, Saurabh Amin, Zong-Syun Lin, Yu-Lun Huang, Chi-Yen Huang, Shankar Sastry, "Attacks against process control systems," *Proceedings of the 6th ACM Symposium on Information, Computer and Communications Security (ASIACCS)*, pp. 355–366, 2011.
- **링크**: [https://doi.org/10.1145/1966913.1966959](https://doi.org/10.1145/1966913.1966959)
- **요약**:
  화학 공정(Tennessee Eastman 공정) 모델을 대상으로 센서 위조(integrity attack)와 가용성 공격(DoS)이 물리 공정 안전에 미치는 영향을 정량적으로 평가하였다.
  물리 선형 동적 모델의 예측값과 관측값의 잔차에 누적합(CUSUM) 변화점 탐지기를 적용하여, 단일 시점 임계값 검사가 놓치는 점진적·지속적 위조 공격을 조기에 포착할 수 있음을 보였다.
  또한 공격 탐지 이후 손상된 센서 측정값 대신 모델 예측값으로 제어 루프를 유지하는 대응(response) 메커니즘을 검토하여 탐지 지연과 물리적 안전 여유 사이의 관계를 분석하였다.
  공정 보안에서 공격 자체의 발생 여부뿐 아니라 "안전 한계 도달 전 탐지"가 핵심 기준임을 제시하였다.
- **이 연구와의 차이점**:
  기존 제어망 내부의 제어 입력과 센서 모델을 신뢰할 수 있는 단일 도메인을 전제하므로, 액추에이터(제상 히터·압축기)와 센서 보고값이 동시에 장악되는 시나리오에 취약하다.
  본 연구는 제어기 조작과 전날 기록 재생이 결합된 스텔스 공격에서 외부 독립 전력 계측으로 실제 액추에이터 상태를 역추정하고, 적혈구 보관 상한(6°C) 도달 전 탐지 여부와 복원 오차(MAE)를 함께 평가한다.

### 1.3 Urbina et al. (2016) — 산업 제어 시스템 스텔스 공격의 물리적 피해 제한
- **서지**: David I. Urbina, Jairo A. Giraldo, Alvaro A. Cardenas, Nils Ole Tippenhauer, Junia Valente, Mustafa Faisal, Justin Ruths, Richard Candell, Henrik Sandberg, "Limiting the Impact of Stealthy Attacks on Industrial Control Systems," *Proceedings of the 2016 ACM SIGSAC Conference on Computer and Communications Security (CCS)*, pp. 1092–1105, 2016.
- **링크**: [https://doi.org/10.1145/2976749.2978388](https://doi.org/10.1145/2976749.2978388)
- **요약**:
  수처리 테스트베드(SWaT) 등 실제 ICS 환경을 대상으로, 이상 탐지기를 회피하면서 물리적 피해를 극대화하는 스텔스 공격(stealthy attack)의 한계를 분석하였다.
  무상태(stateless) 탐지기(예: 카이제곱/단일 시점 잔차)와 상태 기반(stateful) 탐지기(예: CUSUM)를 비교하여, 허용 오경보율 제약 아래에서 공격자가 유발할 수 있는 최대 물리 편차를 새로운 평가 지표로 제안하였다.
  실험 결과 CUSUM 같은 상태 기반 탐지기가 스텔스 공격의 누적 피해를 크게 줄일 수 있으며, 탐지기 파라미터 조정이 곧 물리적 피해 상한을 결정한다는 점을 입증하였다.
  따라서 ICS 이상 탐지 평가는 단순 정밀도·재현율을 넘어 오경보 간격과 물리 피해량 간의 트레이드오프로 수행되어야 함을 강조하였다.
- **이 연구와의 차이점**:
  수처리 공정 모델 기반의 상태 탐지기 비교와 피해 상한 정식화에 집중하며, 침해된 센서의 실제 물리량을 별도 채널로 복원하거나 통신 손실·보안 프로토콜 오버헤드와의 결합 영향을 다루지 않는다.
  본 연구는 Urbina 등의 상태 기반 CUSUM 설계 원리를 채택하되, 문 열림 외란을 고려한 단측 CUSUM(`ONE_SIDED_LOW`)과 독립 전력 채널 기반 온도 복원, 그리고 네트워크 손실·지연 조건에서의 실시간 스트리밍 성능까지 확장한다.

### 1.4 Giraldo et al. (2018) — 사이버물리시스템 물리 기반 공격 탐지 서베이
- **서지**: Jairo Giraldo, David Urbina, Alvaro Cardenas, Junia Valente, Mustafa Faisal, Justin Ruths, Nils Ole Tippenhauer, Henrik Sandberg, Richard Candell, "A Survey of Physics-Based Attack Detection in Cyber-Physical Systems," *ACM Computing Surveys*, vol. 51, no. 4, pp. 1–36, 2018.
- **링크**: [https://doi.org/10.1145/3203245](https://doi.org/10.1145/3203245)
- **요약**:
  사이버물리시스템(CPS)의 물리 기반 공격 탐지 연구를 ① 물리 예측 모델(시스템 식별 vs 데이터 기반), ② 이상 탐지 통계량(무상태 vs 상태 기반), ③ 공격 모델(FDI, 재생, DoS), ④ 평가 지표와 테스트베드 관점에서 체계적으로 분류하였다.
  물리 법칙에 기반한 예측 모델은 학습 데이터에 없는 극단적 공격 구간에서도 외삽 성능을 유지하는 반면, 순수 블랙박스 학습 모델은 분포 외(out-of-distribution) 공격에서 취약할 수 있음을 지적하였다.
  또한 시뮬레이션 중심 연구가 실제 센서 잡음, 외란, 비선형성, 네트워크 제약을 간과하는 경향이 있어 실물 테스트베드 검증의 필요성을 강조하였다.
  분야 전반에서 공통 위협 모델과 재현 가능한 평가 기준의 부재를 주요 과제로 정리하였다.
- **이 연구와의 차이점**:
  본 연구는 이 서베이가 지적한 두 가지 한계를 직접 해결한다. 첫째, `simulation/gpu_compare.py`에서 확인된 순수 GRU 신경망의 외삽 실패(공격 중 30°C 상승을 6°C 부근에서 포화)를 극복하기 위해 1차 열물리식(Huber 회귀) + 도메인 제한 ML 보정층(`HistGradientBoostingRegressor`) 하이브리드 구조를 채택한다. 둘째, 시뮬레이션 기준선을 실물 냉장고·ESP32·MQTT 게이트웨이 테스트베드로 확장한다.

### 1.5 Mo & Sinopoli (2009) — 재생 공격에 대한 능동적 물리 워터마킹 방어
- **서지**: Yilin Mo, Bruno Sinopoli, "Secure control against replay attacks," *2009 47th Annual Allerton Conference on Communication, Control, and Computing (Allerton)*, pp. 911–918, 2009.
- **링크**: [https://doi.org/10.1109/ALLERTON.2009.5394956](https://doi.org/10.1109/ALLERTON.2009.5394956)
- **요약**:
  공격자가 정상 운전 구간의 센서 데이터를 도청·저장한 뒤 실제 설비를 조작하면서 과거 기록을 그대로 재전송하는 재생 공격(replay attack)을 정식화하였다.
  정상 상태의 수동적 칼만 필터 잔차 탐지기는 재생된 신호가 정상 통계와 동일하므로 재생 공격을 탐지할 수 없음을 증명하였다.
  이를 해결하기 위해 제어 입력에 비밀 가우시안 인증 신호(물리 워터마크)를 의도적으로 주입하고, 센서 출력과의 상관관계 붕괴 여부로 재생 공격을 검출하는 능동 탐지 기법을 제안하였다.
  탐지율 향상과 LQG 제어 성능 저하 사이의 정량적 트레이드오프를 수학적으로 도출하였다.
- **이 연구와의 차이점**:
  능동적 워터마킹은 기존 제어기(압축기·히터)에 접근해 제어 신호를 변조해야 하므로, 인증된 의료·혈액 보관 냉장고에 적용하기 어렵고 잦은 온·오프 제어는 설비 수명과 온도 안정성을 해친다.
  본 연구는 냉장고 제어기를 전혀 개조하지 않는 **수동·비침습 방식**으로, 외부 전력 계측 채널에서 관측되는 실제 운전 상태와 보고 온도의 물리적 정합성을 대조해 전날 기록 재생(`defrost_replay`, `compoff_replay`)을 탐지한다.

### 1.6 Page (1954) — 연속 검사 기법과 누적합(CUSUM) 변화점 탐지
- **서지**: E. S. Page, "Continuous Inspection Schemes," *Biometrika*, vol. 41, no. 1–2, pp. 100–115, 1954.
- **링크**: [https://doi.org/10.1093/biomet/41.1-2.100](https://doi.org/10.1093/biomet/41.1-2.100)
- **요약**:
  공정 품질의 평균 변화(shift)를 가장 빠르게 탐지하기 위한 누적합(Cumulative Sum, CUSUM) 관리도와 연속 검사 체계를 제안하였다.
  매 시점의 관측 편차에서 기준 여유값($k$)을 뺀 값을 0 하한으로 누적하여 임계값($h$)을 넘을 때 경보를 발생시키는 규칙을 정식화하였다.
  평균 런 길이(Average Run Length, ARL) 개념을 도입해 정상 상태에서의 오경보 간격과 이상 발생 후 평균 탐지 지연 간의 관계를 정량적으로 분석하였다.
  단일 시점 임계값 방식보다 크기가 작고 지속적인 편차(드리프트·오프셋) 탐지에 압도적으로 유리함을 보였다.
- **이 연구와의 차이점**:
  고전적 CUSUM은 독립 동일 분포(i.i.d.) 관측값과 결측 없는 연속 표본을 가정한다.
  본 연구의 탐지 엔진(`simulation/detect.py`, `detection/engine.py`)은 Page의 CUSUM을 기반으로 하되, ① MAD 기반 강건 표준화(`robust_scale`), ② 문 열림 외란에 의한 순간 튐 억제(`Z_CLIP=4.0`), ③ 과열 은폐 방향 단측 누적(`ONE_SIDED_LOW`, `k=2.0`), ④ 결측(`NaN`) 구간 누적값 유지, ⑤ CUSUM이 0이었던 마지막 시점 역추적을 통한 공격 시작 시각(`onset_ts`) 추정으로 확장하였다.

### 1.7 Chen, Sun, Qiao (2025) — 물리 정보 기반 동적 베이지안 네트워크를 이용한 건물 HVAC 사이버공격 탐지 (PIDBN)
- **서지**: Dongyu Chen, Qun Zhou Sun, Yiyuan Qiao, "Defending against cyber-attacks in building HVAC systems through energy performance evaluation using a physics-informed dynamic Bayesian network (PIDBN)," *Energy*, vol. 322, 135369, 2025.
- **링크**: [https://doi.org/10.1016/j.energy.2025.135369](https://doi.org/10.1016/j.energy.2025.135369)
- **요약**:
  건물 자동화 시스템(BAS)의 냉방 공조기(AHU)를 겨냥한 사이버공격을 탐지하기 위해, 열구역·벽체 저항-정전용량(RC) 모델과 냉각 코일 에너지 보존 방정식을 동적 베이지안 네트워크(DBN)의 방정식 노드로 직접 결합한 PIDBN을 제안하였다.
  센서·제어 결함 확률 노드와 2시점 루프 구조를 추가해 미세한 편차를 시간에 따라 누적 판정하며, 기존 규칙 기반 고장 진단(APAR)과 비교 평가하였다.
  Dymola 시뮬레이션(온도 센서 편차 주입 및 유량 제어 명령 차단)과 실제 대학 건물(University of Central Florida Research I, 약 9,800 m², AHU-4)에서 공격을 시험하였다.
  실제 건물 실험에서는 급기 온도 센서 조작 2회(+2 °C 약 2.5시간, +4 °C 약 2시간)와 LAB-163 공기 댐퍼 개도 제어 공격 2회(95% 설정 2시간, 60% 고착 2.5시간)를 수행하였다.
  입력으로는 BAS의 온도·유량(실제 건물 제어 공격에서는 댐퍼 개도) 데이터를 사용하며, 제목의 *energy performance*는 독립된 전력 계측 채널을 뜻하지 않는다.
- **이 연구와의 차이점**:
  열모델로 냉방 설비 사이버공격을 탐지한다는 점은 본 연구와 가깝다. 다만 PIDBN은 독립 전력 계측 채널, 여러 센서를 물리적으로 일관되게 속이는 공격(및 제어 조작과 결합한 은폐), 재생 공격, 실제 온도 복원, 통신 손실·지연 평가는 다루지 않았다.
  본 연구는 가상 냉장고(에뮬레이터) 환경에서 독립 전력 계측 채널(`pwr`), 기준 궤적 없는 실제 고내 온도 복원, 재생 공격(`defrost_replay`, `compoff_replay`) 및 통신 손실·지연 평가를 결합해 다룬다(실물 냉장고 검증은 후속 확장). *(탐지 지표 정의가 달라 PIDBN의 탐지율 수치를 본 연구와 직접 나란히 비교하지 않는다.)*

---

## 2. 전력 사이드채널 및 비침습 부하 모니터링(NILM) 기반 기기 상태 추정·보안

### 2.1 Hart (1992) — 비침습 기기 부하 모니터링(NILM)의 정식화
- **서지**: G.W. Hart, "Nonintrusive appliance load monitoring," *Proceedings of the IEEE*, vol. 80, no. 12, pp. 1870–1891, 1992.
- **링크**: [https://doi.org/10.1109/5.192069](https://doi.org/10.1109/5.192069)
- **요약**:
  건물 인입선의 총 유효·무효 전력 변화만을 단일 지점에서 계측하여 개별 전기 기기의 켜짐·꺼짐 상태와 소비 전력을 분해하는 비침습 부하 모니터링(NILM) 개념을 정립하였다.
  기기별 정상상태 전력 단차(step change)와 유한상태머신(FSM) 모델을 활용해 기기 내부에 추가 센서를 설치하지 않고도 운전 상태를 식별할 수 있음을 보였다.
  특히 냉장고·에어컨 같은 압축기 기반 열 기기가 뚜렷한 전력 시그니처와 주기적 운전 패턴을 갖는다는 점을 실험적으로 제시하였다.
  에너지 관리 분야에서 출발했으나, 물리 설비의 내부 제어망과 독립된 전력 신호로 상태를 관측하는 이론적 토대가 되었다.
- **이 연구와의 차이점**:
  Hart의 NILM은 에너지 소비 분해와 요금 분석이 목적이며 보안 공격이나 열역학적 내부 상태(고내 온도) 추정은 다루지 않는다.
  본 연구는 냉장고 전용 콘센트/분전 단에서 측정한 저속(1 Hz 샘플링 → 10초 발행 → 1분 집계) 유효전력에 비지도 3-성분 가우시안 혼합 모델(GMM)을 적용해 대기·냉각·제상 상태를 라벨 없이 분류하고, 이를 열역학 방정식의 입력으로 연결하여 센서 위변조 탐지와 온도 복원에 활용한다.

### 2.2 Kelly & Knottenbelt (2015) — 심층 신경망 기반 NILM
- **서지**: Jack Kelly, William Knottenbelt, "Neural NILM," *Proceedings of the 2nd ACM International Conference on Embedded Systems for Energy-Efficient Built Environments (BuildSys)*, pp. 55–64, 2015.
- **링크**: [https://doi.org/10.1145/2821650.2821672](https://doi.org/10.1145/2821650.2821672)
- **요약**:
  가정용 전력 데이터셋(UK-DALE)을 대상으로 LSTM, 잡음 제거 오토인코더(dAE), 시작·종료 시점 회귀 네트워크 등 3종의 심층 신경망을 적용해 냉장고·세탁기·전자레인지 등 주요 가전의 부하 분해 성능을 평가하였다.
  전통적 조합 최적화(CO)와 팩토리얼 은닉 마르코프 모델(FHMM) 대비 F1 점수와 에너지 오차에서 큰 개선을 달성했으며, 학습에 보지 못한 주택(unseen house)으로의 일반화 가능성을 검증하였다.
  다만 심층 모델 학습에는 기기별 대량의 라벨링된 전력 데이터가 필요하며, 임베디드 에지 기기에서의 추론 비용과 해석 가능성에 한계가 있다.
- **이 연구와의 차이점**:
  개별 기기 라벨 데이터가 필요한 지도형 심층 NILM과 달리, 본 연구는 단일 냉장고 전원선 계측을 전제로 **비지도 GMM + 돌입전력/최소 제상 지속시간 규칙(`PowerState`)**을 사용한다. 이로써 설비별 수동 라벨링 없이 정상 운전 데이터만으로 상태 분류기를 보정할 수 있으며, Raspberry Pi 같은 경량 게이트웨이에서도 1분 구간을 수십 ms 내에 실시간 처리할 수 있다.

### 2.3 Rafati, Shaker, Ghahghahzadeh (2022) — HVAC 시스템 고장 진단·효율 평가를 위한 NILM 서베이
- **서지**: Amir Rafati, Hamid Reza Shaker, Saman Ghahghahzadeh, "Fault Detection and Efficiency Assessment for HVAC Systems Using Non-Intrusive Load Monitoring: A Review," *Energies*, vol. 15, no. 1, p. 341, 2022.
- **링크**: [https://doi.org/10.3390/en15010341](https://doi.org/10.3390/en15010341)
- **요약**:
  냉난방공조(HVAC) 및 냉동 설비에서 NILM 기법을 이용한 고장 탐지·진단(FDD)과 효율 평가 연구를 종합적으로 검토하였다.
  압축기·팬·히터의 전력 패턴 변화만으로 냉매 누설, 응축기 오염, 압축기 단주기 운전, 제상 이상 등의 설비 결함을 비침습적으로 포착할 수 있는 방법론들을 비교하였다.
  기존 저비용 센서 부족과 기존 빌딩 자동화 시스템(BAS) 개조 비용 문제를 NILM이 완화할 수 있음을 강조하는 한편, 정속형 압축기 대비 인버터(가변속) 압축기에서의 부하 중첩과 상태 식별 난이도를 핵심 과제로 지적하였다.
- **이 연구와의 차이점**:
  우발적 기계 고장(FDD)과 에너지 효율 진단에 초점을 맞추며, 공격자가 의도적으로 센서 보고값을 조작해 정상처럼 위장하는 적대적 위협 모델을 다루지 않는다.
  본 연구는 동일한 냉동 사이클 전력 시그니처를 보안 영역(센서 위변조 탐지·복원)에 적용하며, 이 논문이 지적한 인버터 냉장고 한계 역시 본 테스트베드(`detection/README.md`, `hardware/BOM.md`)의 정속형 선정 근거와 향후 확장 과제로 명시적으로 반영하였다.

### 2.4 Clark et al. (2013) — 의료기기 전력 사이드채널 기반 비침습 악성코드 탐지 (WattsUpDoc)
- **서지**: Shane S. Clark, Benjamin Ransford, Amir Rahmati, Shane Guineau, Jacob Sorber, Wenyuan Xu, Kevin Fu, "WattsUpDoc: Power Side Channels to Nonintrusively Discover Untargeted Malware on Embedded Medical Devices," *2013 USENIX Workshop on Health Information Technologies (HealthTech '13)*, 2013.
- **링크**: [https://www.usenix.org/conference/healthtech13/workshop-program/presentation/Clark](https://www.usenix.org/conference/healthtech13/workshop-program/presentation/Clark)
- **요약**:
  소프트웨어 변경이나 내부 접근이 규제상 엄격히 제한되는 임베디드 의료기기(약물 조제 시스템 등)에서, 전원선에 부착한 외부 전력 계측기로 소비 전력 파형을 수집해 악성코드 실행을 탐지하는 WattsUpDoc을 제안하였다.
  기기 내부 OS나 펌웨어에 보안 에이전트를 설치하지 않고도 지도학습 분류기를 통해 정상 실행과 비정상(악성코드 감염) 실행을 높은 정확도로 구분할 수 있음을 실험적으로 입증하였다.
  특히 규제 대상 의료·생명안전 설비에서는 **장비 본체를 개조하지 않고 전원선에서 독립적으로 계측하는 아키텍처**가 현실적 배포 장벽을 크게 낮춘다는 통찰을 제시하였다.
- **이 연구와의 차이점**:
  WattsUpDoc은 고주파 전력 파형으로 임베디드 CPU의 악성코드 실행 패턴을 분류하는 데 집중하며, 제어 대상의 물리 상태(온도)를 역산하지 않는다.
  본 연구는 동일한 "의료 설비 비침습 전원선 계측" 철학을 혈액 냉장고에 적용하되, 저주파 유효전력(1 Hz → 1분 집계)으로 압축기·제상 히터 같은 대용량 액추에이터 상태를 식별하고 물리 열모델과 결합하여 실제 고내 온도까지 정량 복원한다.

### 2.5 Xiao et al. (2017) — PLC 대상 비침습 전력 기반 이상 탐지 (NIPAD)
- **서지**: Yu-jun Xiao, Wen-yuan Xu, Zhen-hua Jia, Zhuo-ran Ma, Dong-lian Qi, "NIPAD: a non-invasive power-based anomaly detection scheme for programmable logic controllers," *Frontiers of Information Technology & Electronic Engineering*, vol. 18, no. 4, pp. 519–534, 2017.
- **링크**: [https://doi.org/10.1631/FITEE.1601540](https://doi.org/10.1631/FITEE.1601540)
- **요약**:
  산업 제어 시스템의 핵심인 PLC에 악성 로직이 주입되거나 비인가 명령이 실행될 때 발생하는 소비 전력 변화를 비침습적으로 감시하는 NIPAD 기법을 제안하였다.
  PLC의 주기적 스캔 사이클에 따른 전력 궤적에서 특징을 추출하고 정상 프로파일을 구축하여, 기존 네트워크 침입 탐지 시스템(NIDS)이 보지 못하는 펌웨어·로직 변조를 탐지하였다.
  전력 계측 채널이 PLC 제어 네트워크와 물리적으로 격리되어 있으므로 공격자가 PLC를 장악하더라도 전력 관측 자체를 숨기기 어렵다는 보안 이점을 강조하였다.
- **이 연구와의 차이점**:
  NIPAD는 PLC 제어기 자체의 미세 소비 전력을 고샘플링으로 측정해 제어 로직 변조 여부를 이진 판정하는 데 초점을 둔다.
  본 연구는 제어기 미세 전력이 아닌 냉장고 전체 소비 전력(수십~수백 W)을 저가 CT/전력 모듈(PZEM-004T)로 계측하여, PLC/컨트롤러가 장악되어 온도·압력 보고값을 속이는 상황에서도 물리량(고내 온도)을 직접 복원하고 조작된 센서 원인(`T`, `T+P`)까지 분리한다.

### 2.6 Li et al. (2024) — ICS 모션 컨트롤러 보안을 위한 전력 사이드채널 활용 (PowerGuard)
- **서지**: Shijie Li, Yuqi Chen, Xin Chen, Zedong Li, Dongliang Fang, Kaixiang Liu, Shichao Lv, Limin Sun, "PowerGuard: Using Power Side-Channel Signals to Secure Motion Controllers in ICS," *IEEE Transactions on Information Forensics and Security*, vol. 19, pp. 8275–8290, 2024.
- **링크**: [https://doi.org/10.1109/TIFS.2024.3451362](https://doi.org/10.1109/TIFS.2024.3451362)
- **요약**:
  산업용 모션 컨트롤러(CNC 4종: Siemens 828D·840D-sl, Fanuc 0i-md·0i-tf)에서 제어 명령 변조와 센서 데이터 재생 공격을 탐지하기 위해 서보 모터 상전류 신호를 활용하는 PowerGuard를 제안하였다.
  홀 효과 전류 클램프와 오실로스코프로 U·V상 전류를 2 kHz로 수집(W상은 키르히호프 법칙으로 복원)하여 전류 벡터 각을 계산하고, 10차 다항식 매핑·상태 전환 오프셋 보정·5상태 유한상태머신(FSM)으로 이동 궤적을 복원하였다(평균 윤곽 오차 0.047 mm, 평균 위치 오차 0.04 mm).
  원래 정상 G-code를 LinuxCNC로 해석해 얻은 기준 궤적(allowlist)과 복원 궤적의 최단 거리를 KD-tree로 비교해 궤적·파라미터 변조를 탐지하며, 정상 이동 데이터를 재전송하는 재생 공격도 함께 시험하였다.
- **이 연구와의 차이점**:
  PowerGuard는 공격자가 원본 파일 호스트를 침해할 수 없다는 가정 아래 비교할 기준 궤적(G-code)이 주어지며, 고속 기계 운동 제어를 대상으로 서보 모터 상전류를 2 kHz로 계측한다.
  본 연구는 비교할 기준 궤적 없이 저속 유효전력(1 Hz 샘플링 → 10초 발행 → 1분 집계)과 열모델로 긴 열 시정수를 가진 냉장고의 실제 고내 온도를 추정하고, 조작된 센서 원인(`T` vs `T+P`) 분리와 통신 손실·지연(패킷 손실·전송 지연) 영향도 함께 평가한다. *(현재 결과는 가상 냉장고 에뮬레이터 기준이며, 탐지 지표 정의가 달라 PowerGuard의 탐지율 수치를 본 연구와 직접 나란히 비교하지 않는다.)*

---

## 3. 콜드체인 및 혈액 보관 모니터링 보안

### 3.1 Abarca et al. (2009) — 수혈용 혈액 및 혈액제제 온도 추적 지능형 센서
- **서지**: A. Abarca, M. de la Fuente, J.M. Abril, A. García, F. Pérez-Ocón, "Intelligent sensor for tracking and monitoring of blood temperature and hemoderivatives used for transfusions," *Sensors and Actuators A: Physical*, vol. 152, no. 2, pp. 241–247, 2009.
- **링크**: [https://doi.org/10.1016/j.sna.2009.03.018](https://doi.org/10.1016/j.sna.2009.03.018)
- **요약**:
  채혈부터 수혈 직전까지 혈액제제의 보관·운송 온도 이력을 연속적으로 추적하기 위한 지능형 온도 센서 프로토타입을 설계·제작하였다.
  적혈구 등 혈액제제가 규정 온도 범위를 벗어나면 용혈·세균 증식으로 폐기되어야 하므로, 수동 기록 대신 자동 디지털 온도 계측과 이력 저장이 필수적임을 보였다.
  센서 노드의 정확도, 응답 시간, 배터리 수명을 실험적으로 검증하여 병원 내 콜드체인 모니터링의 공학적 구현 가능성을 제시하였다.
- **이 연구와의 차이점**:
  센서 측정값 자체의 진위와 통신 구간의 악의적 변조를 고려하지 않고, 온도 센서가 항상 정직하게 동작한다고 가정한다.
  본 연구는 온도 센서 또는 전송 경로가 악의적으로 조작되는 상황을 전제하고, 전송 무결성(HMAC-SHA256)과 물리 기반 교차 검증(전력 열모델·압력 가상 센서)의 2계층 방어를 제공한다.

### 3.2 Dusseljee-Peute et al. (2019) — 대학병원 수혈 체인 품질 관리를 위한 RFID 온도 모니터링
- **서지**: Linda W Dusseljee-Peute, Remko Van der Togt, Bas Jansen, Monique W Jaspers, "The Value of Radio Frequency Identification in Quality Management of the Blood Transfusion Chain in an Academic Hospital Setting," *JMIR Medical Informatics*, vol. 7, no. 3, p. e9510, 2019.
- **링크**: [https://doi.org/10.2196/medinform.9510](https://doi.org/10.2196/medinform.9510)
- **요약**:
  대학병원 수혈 체인 현장에서 적혈구 제제 백에 온도 센서가 내장된 능동 RFID 태그를 부착해 병원 내 보관·이송 과정의 온도 준수 여부를 실증 평가하였다.
  기존 냉장고 내부 기록만으로는 이송·출고 과정의 온도 이탈을 완전히 추적하기 어렵고, 세밀한 자동 모니터링을 통해 혈액 폐기율 감소와 규정 준수 가시성을 높일 수 있음을 보였다.
  동시에 실제 병원 환경에서의 운영 절차(문 여닫기, 불출·반납 동선)가 온도 변동에 미치는 현실적 영향을 확인하였다.
- **이 연구와의 차이점**:
  운영상의 부주의나 장비 고장으로 인한 온도 이탈 감시에 초점을 맞추며, 사이버 공격자가 냉장 설비의 제상·냉각 설정을 원격 조작하고 모니터링 값까지 은폐하는 위협은 다루지 않는다.
  본 연구는 병원 혈액은행의 문 여닫기 조건을 반영한 상태에서, 공격에 의한 과열 은폐를 실시간 탐지하고 실제 보관 온도를 복원한다.

### 3.3 Kim, Kim, Kim (2020) — 블록체인 기반 혈액 콜드체인 시스템 구현
- **서지**: Seungeun Kim, Joohyung Kim, Dongsoo Kim, "Implementation of a Blood Cold Chain System Using Blockchain Technology," *Applied Sciences*, vol. 10, no. 9, p. 3330, 2020.
- **링크**: [https://doi.org/10.3390/app10093330](https://doi.org/10.3390/app10093330)
- **요약**:
  혈액 공급망(채혈·검사·보관·수혈)의 이력과 온도 기록이 사후에 위변조되는 문제를 막기 위해 Hyperledger Fabric 기반의 프라이빗 블록체인 혈액 콜드체인 시스템을 구현하였다.
  분산 원장에 혈액 이동 및 보관 상태를 기록함으로써 다기관 간 투명성과 기록 불변성(immutability)을 확보하고, 문제 혈액 발생 시 역추적 시간을 단축할 수 있음을 보였다.
  블록체인 합의·원장 기록 구조를 통해 중앙 데이터베이스의 사후 변조 위협을 완화하는 아키텍처를 제시하였다.
- **이 연구와의 차이점**:
  블록체인은 원장에 **기록된 이후**의 사후 변조만 막을 뿐, 원장에 들어가기 전 단계(센서·펌웨어·제어기)에서 거짓 온도 값이 생성되어 서명·기록되는 "오라클 문제(garbage-in, garbage-out)"를 해결하지 못한다.
  본 연구는 `docs/interfaces.md` 6장에 명시했듯 암호학적 인증(HMAC)의 한계를 명확히 구분하고, 거짓 값이 정상 서명되어 들어오는 경우를 대역 외 전력 채널과 열물리 모델로 잡아낸다.

### 3.4 Singh, Dwivedi, Srivastava (2020) — IoT·블록체인 기반 의약품 콜드체인 온도 모니터링 및 위조 방지
- **서지**: Rajani Singh, Ashutosh Dhar Dwivedi, Gautam Srivastava, "Internet of Things Based Blockchain for Temperature Monitoring and Counterfeit Pharmaceutical Prevention," *Sensors*, vol. 20, no. 14, p. 3951, 2020.
- **링크**: [https://doi.org/10.3390/s20143951](https://doi.org/10.3390/s20143951)
- **요약**:
  온도에 민감한 의약품 콜드체인에서 IoT 온도 센서와 블록체인·스마트 컨트랙트를 결합해 온도 이탈 감지와 위조 의약품 유통 방지를 동시에 달성하는 프레임워크를 제안하였다.
  자원 제약 IoT 장치가 수집한 온도 데이터를 경량 암호 프로토콜과 분산 원장으로 연동하고, 규정 온도 위반 시 자동 경보를 발생시키는 구조를 설계·평가하였다.
  센서 데이터 무결성과 저비용 IoT 배포 간의 균형이 의료 콜드체인 보안의 핵심 과제임을 강조하였다.
- **이 연구와의 차이점**:
  물리 계층의 교차 검증 없이 온도 센서 단독 측정값에 의존하므로, 냉장 설비 자체가 해킹되어 온도 센서가 정상 범위 값을 보고하도록 조작되면 스마트 컨트랙트도 정상으로 오판한다.
  본 연구는 전력·압력(증발기 온도)·표시 온도의 3중 교차 검증으로 물리적 진위를 판별하며, 블록체인 합의 오버헤드 대신 실시간 10초 주기 MQTT + HMAC/TLS 계층과 게이트웨이 시계열 저장을 사용한다.

### [배경 공식 규정] 혈액제제(적혈구) 냉장 보관 온도 기준
- **출처 (미국 연방규정)**: U.S. FDA, `21 CFR § 640.11(a)` (*Red Blood Cells — General requirements: Storage*), *"Immediately after processing, the Red Blood Cells shall be placed in storage and maintained at a temperature between 1 and 6 °C."* [https://www.law.cornell.edu/cfr/text/21/640.11](https://www.law.cornell.edu/cfr/text/21/640.11) *(2026-12-20 Cornell LII 원문 HTTP 200 직접 확인; 전혈 기준 `21 CFR § 640.4(h)` [https://www.law.cornell.edu/cfr/text/21/640.4](https://www.law.cornell.edu/cfr/text/21/640.4) 동일 범위. 참고로 유럽·네덜란드 기준은 [Dusseljee-Peute et al., 2019](https://doi.org/10.2196/medinform.9510) 원문 `PMC6699112` 기준 `2~6 °C` 및 `10 °C` 초과 시 다시 보관(재출고)할 수 없고 24시간 안에 수혈하지 않으면 폐기하는 규정)*

### [배경 공식 경보 및 실사례 보도] 2026년 10~12월 냉장설비 원격 제어기 침해 경보 및 슈퍼마켓·혈액원(EFS) 보도
- **출처 1 (공식 보안 경보)**: CERT-FR (ANSSI), `CERTFR-2026-ALE-012`, *"Incident de sécurité ciblant les contrôleurs à distance des installations de réfrigération,"* 최초 발행 2026-10-12, 종료(최종 판) 2026-12-01, 대상 제품: `Danfoss série AK-SC`, `Danfoss série AK-SM`, `Copeland xweb`, `Dixell xweb` (냉장설비 원격 제어기), [https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/](https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/) *(2026-12-20 원문 직접 열람 확인)*
- **출처 2 (보도 — 슈퍼마켓 사례)**: Sergiu Gatlan, *"Cyberattack shuts down refrigerators at French supermarkets,"* BleepingComputer, 2026-10-12, [https://www.bleepingcomputer.com/news/security/cyberattack-shuts-down-refrigerators-at-french-supermarkets/](https://www.bleepingcomputer.com/news/security/cyberattack-shuts-down-refrigerators-at-french-supermarkets/) *(2026-12-20 로컬 HTTP 200 원문 직접 열람·저자·발행일·본문 확인 완료)*
- **출처 3 (보도 — 프랑스 혈액원 EFS 사례)**: Lawrence Abrams, *"Cyberattack disrupts blood storage refrigeration systems in France,"* BleepingComputer, 2026-11-04, [https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/) *(2026-12-20 로컬 HTTP 200 원문 직접 열람·저자·발행일·본문 확인 완료)*
- **출처 구분 및 맥락**:
  - **CERT-FR 공식 경보(출처 1)의 범위**: `CERTFR-2026-ALE-012`는 특정 피해 기관명(슈퍼마켓이나 EFS)을 언급하지 않고, 인터넷에 노출된 냉장설비 원격 제어기(`Danfoss AK-SC/AK-SM`, `Copeland xweb`, `Dixell xweb`) 침해 전반에 대해 공인 IP 노출 제거, 냉장 유지보수 업체(`prestataires frigoristes`) 접근의 VPN 전환, 그리고 **설정 전체—특히 제상 일정(`"Vérifier l’intégralité de la configuration, notamment les plages de dégivrage."`)—점검**을 권고한 기술 경보이다.
  - **개별 피해 기관 사례(출처 2·3 보도 근거)**: 개별 피해 기관인 프랑스 슈퍼마켓 체인(250~350개 매장[현지 매체 인용] 야간 원격 제상 가동, [출처 2](https://www.bleepingcomputer.com/news/security/cyberattack-shuts-down-refrigerators-at-french-supermarkets/))과 2026-11-02 프랑스 혈액원(EFS) 3개 시설의 온도·제상 임계값 조작 사건([출처 3](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/))은 보도에 근거한다. [출처 3](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)에 따르면 EFS는 직접 표적이 된 것이 아니라 **냉장설비 공급업체를 겨냥한 공격(원격 관리 경로로 추정)**을 통해 영향을 받았으며, 당시에는 제어 설정만 변경되어 EFS의 기존 온도 감시·경보 체계가 즉시 온도 상승을 감지하고 혈액·혈장 제제를 손실 없이 타 시설로 이송·보호할 수 있었다. 반대로 공격자가 동일한 공급업체 침해 경로(원격 관리 경로로 추정)로 제어 설정과 함께 온도 센서 보고값까지 위장한다면 기존 경보는 무력화된다. 본 연구는 바로 이 센서 위장 결합 시나리오를 방어 대상으로 삼는다.

---

## 4. MQTT·CoAP 보안과 경량 인증(HMAC, TLS, DTLS)의 IoT 오버헤드 측정 연구

### 4.1 Katsikeas et al. (2017) — 산업용 IoT를 위한 경량·안전 MQTT 통신
- **서지**: Sotirios Katsikeas, Konstantinos Fysarakis, Andreas Miaoudakis, Amaury Van Bemten, Ioannis Askoxylakis, Ioannis Papaefstathiou, Anargyros Plemenos, "Lightweight & secure industrial IoT communications via the MQ telemetry transport protocol," *2017 IEEE Symposium on Computers and Communications (ISCC)*, pp. 1193–1200, 2017.
- **링크**: [https://doi.org/10.1109/ISCC.2017.8024687](https://doi.org/10.1109/ISCC.2017.8024687)
- **요약**:
  산업용 IoT(IIoT) 환경에서 MQTT 프로토콜의 보안 취약점을 분석하고, 자원 제약 노드에서 전송 계층 보안(TLS/SSL) 대신 또는 보완적으로 링크·애플리케이션 계층의 경량 암호 및 인증(AES, HMAC 기반 무결성 보호 등)을 적용했을 때의 성능을 측정하였다.
  임베디드 노드(풍력 발전 모니터링 테스트베드)에서 암호화·인증 활성화에 따른 지연 시간, 처리량, 메모리 및 CPU 사용량 변화를 정량적으로 비교하였다.
  MQTT가 경량 pub/sub 구조로 IIoT에 적합하지만, 기본 명세에 종단 간 페이로드 무결성과 재전송 방지가 포함되어 있지 않아 추가 설계가 필요함을 입증하였다.
- **이 연구와의 차이점**:
  센서 페이로드의 전송 구간 보호와 리소스 측정에 집중하며, 물리 모델 기반의 센서 위변조 탐지나 패킷 손실이 상위 탐지 알고리즘에 미치는 연쇄 영향은 다루지 않는다.
  본 연구는 이 연구와 유사한 IIoT MQTT 경량 인증 관점을 계승하여, `docs/interfaces.md`에 정의된 `{"body","tag"}`(HMAC-SHA256 + `boot`/`seq`/`ts`) 봉투 방식과 TLS(8883)의 바이트·지연·연결 수립·ESP32 전력 비용을 실측 비교한다.

### 4.2 Sanjuan et al. (2020) — 암호학적 스마트카드 기반 MQTT 보안
- **서지**: Eduardo Buetas Sanjuan, Ismael Abad Cardiel, Jose A. Cerrada, Carlos Cerrada, "Message Queuing Telemetry Transport (MQTT) Security: A Cryptographic Smart Card Approach," *IEEE Access*, vol. 8, pp. 115051–115062, 2020.
- **링크**: [https://doi.org/10.1109/ACCESS.2020.3003998](https://doi.org/10.1109/ACCESS.2020.3003998)
- **요약**:
  표준 MQTT에서 인증서 기반 TLS를 저성능 IoT 노드에 적용할 때 발생하는 키 보관 취약성과 연산 병목 문제를 분석하고, 암호화 스마트카드(보안 요소)를 활용해 키 저장 및 인증 연산을 분리하는 구조를 제안하였다.
  실제 IoT 노드에서 평문 MQTT, TLS 적용 MQTT, 제안 방식의 핸드셰이크 시간, 메시지 전송 지연, CPU 점유율을 실측 비교하였다.
  클라이언트·브로커 인증과 키 격리가 IoT MQTT 보안의 핵심 병목이며, 하드웨어 기반 키 격리가 노드 탈취 시 키 유출 위험을 낮출 수 있음을 보였다.
- **이 연구와의 차이점**:
  별도의 스마트카드 하드웨어를 추가해 키 보호를 강화하는 접근인 반면, 본 연구의 MVP 테스트베드는 저비용 상용 ESP32의 NVS/펌웨어 기반 노드별 32바이트 사전 공유 키(HMAC-SHA256)와 Mosquitto Dynamic Security ACL + TLS를 조합한다. 노드 탈취로 키가 노출되더라도 제어망 노드(`env`)와 분리된 신뢰 채널(`pwr`)의 교차 검증으로 위조를 탐지하는 심층 방어(defense-in-depth)를 목표로 한다.

### 4.3 Westphall et al. (2020) — IoT 시나리오에서 CoAP + DTLS 암호 성능 종합 평가
- **서지**: Johann Westphall, Leandro Loffi, Carla Merkle Westphall, Jean Everson Martina, "CoAP + DTLS: A Comprehensive Overview of Cryptographic Performance on an IOT Scenario," *2020 IEEE Sensors Applications Symposium (SAS)*, pp. 1–6, 2020.
- **링크**: [https://doi.org/10.1109/SAS48726.2020.9220033](https://doi.org/10.1109/SAS48726.2020.9220033)
- **요약**:
  UDP 기반 경량 프로토콜인 CoAP에 DTLS를 결합했을 때 다양한 암호 스위트(RSA vs ECDSA 핸드셰이크, AES-GCM 대칭 암호 등)가 IoT/포그 노드에서 보이는 처리 시간과 암호화 오버헤드를 실측 분석하였다.
  초기 비대칭 키 교환 및 인증서 검증 단계가 전체 통신 지연과 CPU 부하의 대부분을 차지하며, ECDSA/PSK 기반 스위트가 RSA 대비 자원 제약 환경에서 월등히 효율적임을 정량화하였다.
  메시지 크기와 전송 빈도에 따라 핸드셰이크 비용이 상각(amortize)되는 정도가 크게 달라진다는 점을 제시하였다.
- **이 연구와의 차이점**:
  UDP/CoAP/DTLS 요청-응답 모델을 대상으로 하며, 지속 연결(persistent TCP) 기반의 MQTT/TLS나 애플리케이션 계층 HMAC-SHA256 서명 봉투와의 직접 비교는 포함하지 않는다.
  본 연구는 10초 주기 지속 스트리밍 특성에 맞춰 MQTT QoS 1을 채택하되, Westphall 등이 지적한 초기 핸드셰이크 비용과 정상상태 전송 비용을 분리 측정하는 실험 방법론을 `experiment-design.md`의 오버헤드 측정(RQ3)에 차용한다.

### 4.4 Seoane et al. (2021) — 보안이 적용된 CoAP과 MQTT의 IoT 환경 성능 비교 평가
- **서지**: Victor Seoane, Carlos Garcia-Rubio, Florina Almenares, Celeste Campo, "Performance evaluation of CoAP and MQTT with security support for IoT environments," *Computer Networks*, vol. 197, p. 108338, 2021.
- **링크**: [https://doi.org/10.1016/j.comnet.2021.108338](https://doi.org/10.1016/j.comnet.2021.108338)
- **요약**:
  CoAP(평문·DTLS)과 MQTT(평문·TLS)를 실제 IoT 테스트베드와 패킷 손실·지연이 주입된 네트워크 에뮬레이션 환경에서 체계적으로 비교하였다.
  대역폭 사용량, CPU 점유율, 메시지 전달 지연, 패킷 손실률 변화에 따른 재전송 오버헤드를 측정하여, 보안 계층 추가 시 프로토콜별 성능 열화 양상을 정량화하였다.
  특히 패킷 손실이 증가할 때 TCP/TLS 기반 MQTT의 재전송 메커니즘과 UDP/DTLS 기반 CoAP의 단편화·재전송 특성 차이를 실증적으로 규명하였다.
- **이 연구와의 차이점**:
  네트워크·전송 성능 지표(대역폭, 지연, CPU) 수준에서 평가가 종료되며, 보안 모드 선택이나 패킷 손실이 상위 CPS 이상 탐지 알고리즘의 탐지율·지연·복원 오차에 미치는 응용 계층 영향까지는 연결하지 않는다.
  본 연구는 Seoane 등의 네트워크 에뮬레이션 기반 비교 방법론을 계승하면서, 평문·HMAC·TLS·HMAC+TLS 4개 모드의 전송 비용뿐 아니라 패킷 손실·지연이 실시간 CUSUM 탐지기와 온도 복원에 미치는 영향까지 종단 간(end-to-end)으로 평가한다.

### 4.5 Dimov, Kirdan, Pahl (2022) — TLS 보안 MQTT 기반 IoT 관리의 자원 트레이드오프
- **서지**: Valentin Dimov, Erkin Kirdan, Marc-Oliver Pahl, "Resource tradeoffs for TLS-secured MQTT-based IoT Management," *NOMS 2022–2022 IEEE/IFIP Network Operations and Management Symposium*, pp. 1–6, 2022.
- **링크**: [https://doi.org/10.1109/NOMS54207.2022.9789806](https://doi.org/10.1109/NOMS54207.2022.9789806)
- **요약**:
  MQTT 기반 IoT 관리 환경에서 TLS 1.2/1.3, 인증서 검증, 암호 스위트 구성에 따른 메모리(RAM), CPU, 네트워크 트래픽, 지연 시간의 자원 트레이드오프를 실측하였다.
  연결 유지 여부(persistent vs reconnect), 세션 재개, QoS 레벨(0/1/2)에 따라 TLS 오버헤드가 극적으로 달라지며, 특히 빈번한 재연결 환경에서 핸드셰이크 비용이 급증함을 보였다.
  자원 제약 IoT 시스템 설계 시 보안 요구 수준과 하드웨어 자원 한계를 정량 데이터에 근거해 절충해야 한다는 가이드라인을 제시하였다.
- **이 연구와의 차이점**:
  TLS 계층 설정 간 트레이드오프에 집중하며, 전송 계층 보안(TLS) 외에 브로커 침해·중간 노드 변조까지 방어하는 애플리케이션 계층 메시지 인증(HMAC + 단조 카운터 `boot`/`seq` + 시각 신선도 `ts`)과의 조합 비용은 다루지 않는다.
  본 연구는 MQTT QoS 1 지속 연결 및 재연결 시나리오에서 `평문`, `HMAC`, `TLS`, `HMAC+TLS` 4개 조건을 직접 비교하여 ESP32 노드와 게이트웨이의 실측 비용을 산출한다.

---

## 5. 통신 손실·지연이 상태 추정 및 이상 탐지에 미치는 영향

### 5.1 Sinopoli et al. (2004) — 간헐적 관측(패킷 손실) 환경에서의 칼만 필터링
- **서지**: B. Sinopoli, L. Schenato, M. Franceschetti, K. Poolla, M.I. Jordan, S.S. Sastry, "Kalman Filtering With Intermittent Observations," *IEEE Transactions on Automatic Control*, vol. 49, no. 9, pp. 1453–1464, 2004.
- **링크**: [https://doi.org/10.1109/TAC.2004.834121](https://doi.org/10.1109/TAC.2004.834121)
- **요약**:
  센서 측정값이 손실이 있는 통신 네트워크(베르누이 확률 과정으로 모델링된 패킷 드롭)를 통해 추정기로 전달될 때 이산시간 칼만 필터의 오차 공분산 수렴성을 이론적으로 분석하였다.
  패킷 도착 확률에 임계값($\lambda_c$)이 존재하여, 손실률이 임계치를 넘으면 상태 추정 오차 공분산의 기댓값이 발산함을 수학적으로 증명하였다.
  통신 채널의 품질(패킷 손실률)이 물리 시스템 상태 추정의 안정성과 정확도를 근본적으로 제약한다는 점을 규명한 네트워크 제어시스템(NCS)의 대표 이론 논문이다.
- **이 연구와의 차이점**:
  선형 가우시안 시스템과 이상적인 베르누이 패킷 손실 가정 하의 칼만 필터 공분산 발산 조건을 이론적으로 도출하며, 적대적 센서 위조나 비선형 보정 열모델·10초→1분 구간 집계(binning)의 실제 프로토콜 효과는 다루지 않는다.
  본 연구는 10초 주기 MQTT QoS 1 발행과 UTC 1분 평균 집계(`detection/binning.py`), `grace-ms` 대기, 그리고 `env` 결측 시 열모델 개루프 복원(`gap_thermal`)이 실제 패킷 손실(0~20%) 및 지연 하에서 어떤 탐지 지연과 복원 오차 곡선을 보이는지 실험적으로 규명한다.

### 5.2 Ding et al. (2018) — 산업 사이버물리시스템 보안 제어 및 공격 탐지 서베이
- **서지**: Derui Ding, Qing-Long Han, Yang Xiang, Xiaohua Ge, Xian-Ming Zhang, "A survey on security control and attack detection for industrial cyber-physical systems," *Neurocomputing*, vol. 275, pp. 1674–1683, 2018.
- **링크**: [https://doi.org/10.1016/j.neucom.2017.10.009](https://doi.org/10.1016/j.neucom.2017.10.009)
- **요약**:
  산업용 사이버물리시스템(ICPS)에서 DoS 공격(의도적 패킷 손실·통신 차단), 재생 공격, 거짓 데이터 주입 공격에 대한 공격 탐지와 보안 제어 연구를 망라하여 정리하였다.
  네트워크 유도 지연(network-induced delay), 패킷 드롭아웃, 대역폭 제약이 상태 추정 잔차를 키워 정상적인 통신 열화와 악의적 사이버 공격의 구분을 어렵게 만든다는 점을 핵심 난제로 제시하였다.
  특히 확률적 패킷 손실과 공격이 동시에 발생하는 복합 환경에서의 강건한 잔차 생성과 탐지 임계값 설계가 향후 핵심 연구 방향임을 강조하였다.
- **이 연구와의 차이점**:
  주로 제어 이론 기반의 선형 행렬 부등식(LMI) 및 수치 시뮬레이션 중심으로 연구 동향을 정리하며, 실제 TCP/MQTT 프로토콜 스택과 시간 신선도 검사(`stale`/`future`) 간의 상호작용은 다루지 않는다.
  본 연구는 `docs/interfaces.md` 6장의 시각 신선도 검사(과거 30초 초과 시 `stale` 거부)가 큰 네트워크 지연과 결합될 때 정상 패킷이 드롭되어 탐지기와 복원 성능에 미치는 실제 영향을 테스트베드에서 실측한다.

### 5.3 Abbadi & Jamouli (2019) — 패킷 드롭아웃과 재생 공격이 공존하는 CPS 안정화
- **서지**: Reda El Abbadi, Hicham Jamouli, "Stabilization of Cyber Physical System with Data Packet Dropout and Replay Attack via Switching System Approach," *2019 4th Conference on Control and Fault Tolerant Systems (SysTol)*, pp. 325–329, 2019.
- **링크**: [https://doi.org/10.1109/SYSTOL.2019.8864787](https://doi.org/10.1109/SYSTOL.2019.8864787)
- **요약**:
  통신 채널의 데이터 패킷 드롭아웃과 공격자의 재생 공격이 동시에 발생하는 사이버물리시스템을 스위칭 시스템(switching system) 프레임워크로 모델링하였다.
  정상 수신, 패킷 손실, 재생 공격의 세 모드를 전환 동역학으로 표현하고, 각 모드의 체류 시간과 손실률 조건 아래에서 시스템 안정성을 보장하는 제어기 설계 조건을 도출하였다.
  통신 결손과 재생 공격이 결합되면 단일 위협만 고려한 기존 탐지·제어 설계의 성능이 급격히 저하될 수 있음을 보였다.
- **이 연구와의 차이점**:
  이론적 스위칭 제어 안정화 조건 도출에 머물며, 실제 네트워크 프로토콜(MQTT QoS 1, TCP 재전송)과 암호학적 재전송 차단(`boot`, `seq`) 및 물리 기반 재생 공격(`defrost_replay`, `compoff_replay`) 탐지의 결합 효과는 평가하지 않는다.
  본 연구는 프로토콜 계층 재생 공격은 `(boot, seq)` 단조 카운터로 100% 차단하고, 센서가 과거 값을 새로 서명해 보내는 물리 계층 재생 공격은 `tc netem` 손실·지연 조건에서도 전력 열모델 CUSUM으로 탐지할 수 있는 한계를 실험적으로 측정한다.

### 5.4 Sargolzaei et al. (2020) — 네트워크 제어시스템의 거짓 데이터 주입 공격 탐지 및 완화
- **서지**: Arman Sargolzaei, Kasra Yazdani, Alireza Abbaspour, Carl D. Crane, Warren E. Dixon, "Detection and Mitigation of False Data Injection Attacks in Networked Control Systems," *IEEE Transactions on Industrial Informatics*, vol. 16, no. 6, pp. 4281–4292, 2020.
- **링크**: [https://doi.org/10.1109/TII.2019.2952067](https://doi.org/10.1109/TII.2019.2952067)
- **요약**:
  통신 지연과 네트워크 불확실성이 존재하는 네트워크 제어시스템(NCS)에서 센서·제어 채널을 노리는 거짓 데이터 주입(FDI) 공격을 실시간으로 탐지하고 영향을 완화하는 신경망·관측기 결합 기법을 제안하였다.
  칼만 필터와 신경망 기반 오류 추정기를 결합해 공격 신호를 온라인으로 추정·보상함으로써, 통신 지연 환경에서도 추적 오차를 제한하고 오경보를 억제할 수 있음을 시뮬레이션 및 실물 시스템으로 검증하였다.
  공격 탐지에 그치지 않고 손상된 신호를 실시간 추정값으로 대체(완화/복원)하는 폐루프 관점이 중요함을 보여주었다.
- **이 연구와의 차이점**:
  제어 채널과 피드백 채널이 같은 네트워크 계층을 공유하는 일반 NCS를 대상으로 하며, 공격자가 제어기와 모든 관련 센서를 동시에 조작하는 복합 위장 공격을 전제하지 않는다.
  본 연구는 제어망과 분리된 전력 계측 채널을 독립 근거로 삼아 위장 공격 중에도 실제 고내 온도를 0.9~1.5°C 오차(시뮬레이션 기준선) 수준으로 복원하며, 패킷 손실·지연 증가에 따른 복원 오차 및 탐지 지연 변화를 체계적으로 분석한다.

---

## 6. 선행연구 종합 및 본 연구의 차별성 (Research Gap)

선행연구 26편을 종합하면, 열모델로 냉방 설비 공격을 탐지하는 연구(Chen et al. 2025)나 전력 사이드채널로 물리량을 복원하는 연구(Li et al. 2024)가 이미 존재함에도, **독립 전력 채널 + 기준 궤적 없는 실제 온도 복원 + 재생 공격·통신 손실/지연 평가의 조합**에는 다음 네 가지 공백이 남아 있다.

1. **콜드체인 보안의 "센서 단 위조(오라클 문제)" 및 독립 채널 공백**:
   기존 혈액·의약품 콜드체인 보안 연구(Kim et al. 2020; Singh et al. 2020)는 주로 전송 암호화나 블록체인 사후 불변성에 집중해, 냉장 설비와 온도 센서가 동시에 장악되어 정상 범위의 거짓 온도가 서명·전송되는 위장 공격을 탐지하지 못한다. 열모델 기반 HVAC 보안 연구(Chen et al. 2025) 역시 건물 관리망(BAS)의 온도·유량 데이터를 입력으로 쓰며, 독립 전력 채널, 여러 센서를 물리적으로 일관되게 속이는 공격, 재생 공격, 실제 온도 복원, 통신 손실·지연 평가는 다루지 않았다.
2. **기준 궤적 없는 저속 전력 기반 온도 복원 및 통신 손상 평가 부족**:
   전력 사이드채널 보안 연구 중 Clark et al. (2013)과 Xiao et al. (2017)은 악성코드·로직 변조 탐지에 초점을 둔 반면, PowerGuard(Li et al. 2024)는 2 kHz 모터 상전류 벡터 각으로 이동 궤적을 복원(평균 윤곽 오차 0.047 mm)해 정상 G-code 기준 궤적과 비교하고 재생 공격도 시험하였다. 다만 비교할 기준 궤적 없이 저속(1 Hz → 10초 → 1분) 유효전력과 열모델만으로 긴 시정수의 실제 고내 온도를 추정·복원하고, 조작된 센서 원인(`T` vs `T+P`) 분리 및 통신 손실·지연 영향까지 함께 평가하는 연구는 부족하다.
3. **물리 기반 탐지기와 네트워크·보안 프로토콜 연구의 단절**:
   CPS 물리 기반 탐지 연구(Cárdenas et al. 2011; Urbina et al. 2016; Chen et al. 2025)는 통신 손실·지연을 평가 대상으로 삼지 않고, IoT MQTT/CoAP 보안 오버헤드 연구(Katsikeas et al. 2017; Seoane et al. 2021; Dimov et al. 2022)는 전송 성능 지표에서 멈춘다. 두 영역을 하나의 실시간 MQTT 파이프라인으로 연결하여 **보안 전송 모드(평문/HMAC/TLS/HMAC+TLS)와 통신 손상(패킷 손실·지연·지터)이 실시간 CUSUM 탐지 지연과 온도 복원 오차에 미치는 종단 간 영향**을 평가한 연구가 필요하다. *(본 연구의 탐지·복원·손실 평가는 가상 냉장고 에뮬레이터 기준이다.)*
4. **이종 채널 분리의 현실적 배치와 한계 규명**:
   실제 의료·혈액 냉장고를 개조하지 않고 전원선 비접촉 계측(`pwr`)과 저비용 MQTT 게이트웨이로 대역 외 신뢰 채널을 구성할 때, 어떤 위협까지 막고 어디서 가정이 깨지는지(위협 모델)를 가상 냉장고(에뮬레이터) 테스트베드에서 먼저 정식화하고, 이후 실물 냉장고 검증으로 확장할 필요가 있다.
