# 논문 초안 1~2장: 서론 및 관련 연구 (`paper-draft.md`)

- **국문 가제**: 대역 외 전력 계측과 경량 인증 MQTT 기반 혈액 냉장고 센서 위변조 실시간 탐지·복원 테스트베드 설계 및 네트워크 성능 평가
- **영문 가제**: *Out-of-Band Power-Assisted Real-Time Detection and Temperature Reconstruction of Stealthy Sensor Tampering in Blood Cold-Chain Refrigerators: Testbed Design and Network Evaluation*
- **작성 범위**: 1장(서론), 2장(관련 연구) 본문 초안 — [`paper-outline.md`](paper-outline.md) 목차, [`experiment-design.md`](experiment-design.md) 연구 질문(1차 논문 RQ1~RQ3; RQ4는 D1 안 B 결정에 따라 후속 확장), [`literature.md`](literature.md) 검증 문헌(학술 논문 25편 + 보관 규정 1건 + 2026년 공식 경보 1건·보도 2건) 기준
- **집필 원칙**: 실험 결과 수치(탐지 지연, 복원 오차, 차단율, 처리 시간 등)는 본 실험(#8 및 실물 데이터 수집) 완료 후 3~5장 집필 단계에서 반영하며, 본 초안에는 포함하지 않는다.

---

## 1. 서론 (Introduction)

### 1.1 연구 배경 및 동기

수혈용 적혈구 제제를 비롯한 혈액제제는 채혈·보관·불출 전 과정에서 규정된 냉장 온도 범위(미국 FDA 기준 1~6 °C [[29](https://www.law.cornell.edu/cfr/text/21/640.11)], 유럽·네덜란드 기준 2~6 °C [[14](https://doi.org/10.2196/medinform.9510)])를 엄격히 유지해야 하는 생명안전 자산이다. 보관 온도가 상한을 초과하면 세균 증식 위험이 커져 규정 이탈 제제(예: 유럽 기준 10 °C 초과 적혈구 제제)는 다시 보관(재출고)할 수 없고, 24시간 안에 수혈하지 않으면 폐기해야 하며 [[14](https://doi.org/10.2196/medinform.9510)], 온도 이탈 사실을 인지하지 못한 채 수혈이 이루어질 경우 환자 안전에 심각한 위협이 된다. *(참고: [13]은 유료 학술지 원문 미열람으로 본문 온도 범위의 직접 근거에서 제외하고, 아래 2.3절에서 온도 추적 센서 개발 사례로만 인용한다.)* 이에 따라 병원 혈액은행과 혈액원은 자동 디지털 온도 로거와 네트워크 기반 중앙 감시·경보 체계를 도입하여 냉장 설비의 내부 온도를 상시 추적하고 있다 [[14](https://doi.org/10.2196/medinform.9510)].

그러나 최근 산업·상업용 냉장 설비의 원격 유지보수 인터페이스가 네트워크에 연결되면서, 콜드체인 운영기술(Operational Technology, OT) 설비 자체가 실제 사이버 공격의 표적이 되고 있다. 2026년 프랑스 국가사이버보안청 산하 침해대응센터(CERT-FR)는 인터넷에 노출된 냉장설비 원격 제어기(`Danfoss série AK-SC`, `Danfoss série AK-SM`, `Copeland xweb`, `Dixell xweb`)를 겨냥한 다수의 침해 사고에 대해 공식 보안 경보(`CERTFR-2026-ALE-012`, 2026-10-12 최초 발행, 2026-12-01 종료)를 발령하고, 공인 IP 노출 제거와 함께 설비 설정 전체—특히 제상 일정(*"Vérifier l’intégralité de la configuration, notamment les plages de dégivrage."*)—을 점검할 것을 권고하였다 [[17](https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/)]. 해당 공식 경보는 특정 피해 기관명을 명시하지 않은 제어기 침해 전반에 대한 기술 경보이나, 같은 시기 보도를 통해 구체적인 피해 사례가 확인되었다. 2026년 10월에는 프랑스 내 다수 슈퍼마켓 체인(현지 매체 인용 250~350개 매장)에서 냉장 제어기가 야간에 원격 조작되어 자동 제상 기능이 강제 가동되면서 대량의 냉장·냉동 식품 손실이 발생하였다 [[18](https://www.bleepingcomputer.com/news/security/cyberattack-shuts-down-refrigerators-at-french-supermarkets/)]. 이어 2026년 11월 2일에는 프랑스 혈액원(Établissement français du sang, EFS)의 3개 보관 시설이 냉장설비 공급업체를 겨냥한 사이버 공격(원격 관리 경로를 통한 침해로 추정)의 여파로 고내 온도와 제상 임계값이 비정상적으로 높게 변경되는 사고를 겪었다 [[19](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)].

EFS 보도 사례 [[19](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)]가 혈액 콜드체인 보안 연구에 시사하는 바는 매우 크다. 해당 사건에서는 공격자가 냉장 제어 설정만 변경하고 온도 감시 데이터 자체는 위장하지 않았기 때문에, EFS의 기존 온도 모니터링·경보 시스템이 온도 상승을 즉시 감지하여 현장 인력이 혈액·혈장 제제를 다른 냉장 시설로 긴급 이송함으로써 혈액 손실 없이 대응할 수 있었다 [[19](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)]. 반대로 공격자가 동일한 설비 제어 또는 공급업체 관리 경로를 장악한 상태에서 제상 히터를 강제 가동하거나 압축기를 정지시키는 동시에, 모니터링 채널로 보고되는 온도 센서 값까지 정상 보관 범위로 조작하거나 전날의 정상 운전 기록을 그대로 재생(replay)한다면 기존 임계값 기반 경보 체계는 완전히 무력화된다.

### 1.2 문제 정의

혈액 냉장고 환경에서 이러한 사이버-물리 복합 위장(stealthy cyber-physical) 공격을 방어하고 보관 혈액의 안전을 보장하기 위해서는 기존 접근법이 해결하지 못한 세 가지 근본 문제를 동시에 다루어야 한다.

첫째, **암호학적 전송 보호만으로는 센서·제어기 단의 거짓 데이터 생성을 막을 수 없다.** 전송 계층 보안(TLS)이나 메시지 인증 코드(HMAC), 나아가 수집된 데이터를 블록체인 분산 원장에 기록하는 기법 [[15](https://doi.org/10.3390/app10093330), [16](https://doi.org/10.3390/s20143951)]은 네트워크 전송 구간의 제3자 패킷 변조와 사후 로그 조작을 차단하는 데는 유효하다. 그러나 센서 노드나 설비 제어기 자체가 침해되어 처음부터 거짓 온도 값을 유효한 암호 키로 서명해 발행하는 경우('오라클 문제')에는 모든 암호학적 무결성 검사를 정상 통과하게 된다.

둘째, **동일 제어망 내부의 신호만으로는 다중 센서 일관 위조와 재생 공격을 비침습적으로 식별하고 실제 온도를 복원하기 어렵다.** 공격자가 시스템의 물리적 상관관계를 파악해 표시 온도와 냉매 압력(또는 증발기 배관 온도)을 열역학적으로 모순 없이 함께 조작하거나 [[1](https://doi.org/10.1145/1952982.1952995)], 과거 정상 구간의 다변수 시계열을 통째로 재생하면 [[5](https://doi.org/10.1109/ALLERTON.2009.5394956)] 단일 도메인 내 잔차 검사는 이를 정상 운전과 구분하지 못한다. 제어 입력에 임의의 인증 교란을 주입하는 능동적 물리 워터마킹 [[5](https://doi.org/10.1109/ALLERTON.2009.5394956)] 역시 인허가와 온도 안정성이 엄격히 요구되는 의료·혈액 냉장 설비의 본체 제어기를 개조해야 하므로 현장 적용이 어렵다. 더욱이 혈액 보관 현장에서는 단순히 "이상이 발생했다"는 이진 경보를 내는 것만으로는 충분하지 않으며, 보고 온도가 오염된 동안 **실제 고내 온도가 상한(6 °C)에 얼마나 근접했는지 실시간으로 역산·복원**해 주어야 혈액 이송과 폐기 여부를 적시에 결정할 수 있다.

셋째, **경량 보안 통신 프로토콜과 실제 네트워크 손상(패킷 손실·지연)이 실시간 물리 기반 탐지·복원 성능에 미치는 종단 간(end-to-end) 상호작용이 규명되어 있지 않다.** 자원 제약 마이크로컨트롤러(ESP32 등) 기반 현장 노드에서 TLS와 애플리케이션 계층 서명 봉투를 적용할 때 발생하는 바이트·지연·재연결·전력 비용 [[20](https://doi.org/10.1109/ISCC.2017.8024687), [23](https://doi.org/10.1016/j.comnet.2021.108338), [24](https://doi.org/10.1109/NOMS54207.2022.9789806)]과, 무선·격리망의 패킷 손실 및 전송 지연이 수신 측 시각 신선도 검사(`stale` 차단)·구간 집계 대기 시간(`grace`)·누적합(CUSUM) 탐지 지연·개루프 열모델 온도 복원 오차로 어떻게 전파되는지를 하나의 실시간 파이프라인에서 통합 검증해야 실용적인 보안 설계 기준을 도출할 수 있다.

### 1.3 연구 질문 (Research Questions)

본 연구는 제어망과 분리된 대역 외(out-of-band) 전력·외기 온도 계측 채널을 물리적 신뢰 앵커(root of trust)로 삼고, 경량 인증 MQTT 프로토콜과 열물리-기계학습 하이브리드 실시간 스트리밍 탐지·복원 엔진을 결합한 테스트베드를 설계하여 1차 논문에서 다음 세 가지 연구 질문(RQ1~RQ3, [`experiment-design.md`](experiment-design.md) 1장)에 답하고자 한다.

- **RQ1 (전송 무결성 및 네트워크 공격 차단)**: 역할 분리 MQTT 브로커 접근 제어(ACL), TLS 암호화, 노드별 사전 공유 키 기반 HMAC-SHA256 서명 봉투, 영속 단조 카운터(`(boot, seq)`), 그리고 시각 신선도(`ts`) 검사를 결합한 전송 보안 계층은 제어망 네트워크 공격(미서명·위조 서명·노드 ID 사칭·단순 재전송·부팅 카운터 되감기·지연 재전송 등)을 정상 트래픽 오차단 없이 규약된 실패 코드로 정확히 차단할 수 있는가?
- **RQ2 (통신 손실·지연과 실시간 물리 탐지·복원 강건성)**: 네트워크 패킷 손실, 전송 지연 및 지터가 10초 주기 발행·1분 구간 집계 기반의 실시간 스트리밍 탐지 엔진의 탐지율, 탐지 지연, 실제 온도 복원 오차 및 오경보율에 어떤 영향을 미치며, 전력 계측 채널을 손상 없는 독립 경로로 분리하는 구조는 양 채널 동시 손상 대비 어느 정도의 강건성 이점을 제공하는가?
- **RQ3 (보안 전송 모드별 자원 오버헤드 트레이드오프)**: 네 가지 보안 전송 모드(`평문`, `HMAC`, `TLS`, `HMAC+TLS`)와 연결 유지 패턴(지속 연결 대비 재연결) 간 메시지당 전송 바이트, 종단 간 지연, 연결 수립 시간 및 임베디드 노드(ESP32) 연산·전력 비용*(측정 장비 `D7` 확정 후 측정)*의 정량적 트레이드오프는 어떠한가?

> **후속 연구 질문 (RQ4 — 1차 논문 범위 밖, `D1` 안 B 확정)**: 실물 소형 컴프레서 냉장고에 분리형 변류기(CT)와 증발기 배관 표면 온도(`Te`) 센서를 부착해 보정·공격 재현(EXP-D)을 수행하는 RQ4(비침습 실물 테스트베드 타당성)는 1차 논문의 연구 질문과 평가 범위에서 제외하고, 후속 연구에서 `D8` 안전 범위(`env` 센서 위조 + 릴레이 압축기 차단까지 실물 수행, 히터 강제 가동은 에뮬레이터 전용 또는 온도 컷오프 안전장치 필수) 아래 검증한다.

### 1.4 주요 기여 및 논문 구성

본 논문의 주요 기여는 다음과 같다.

1. **이종 채널 분리 기반 2계층 심층 방어 아키텍처 및 공개 인터페이스 규약 정립**: 제어망 환경 노드(`env`)와 분리된 대역 외 전력·외기 계측 노드(`pwr`)를 도입하여, 제1 방어선(TLS·ACL·HMAC-SHA256·영속 `(boot, seq)`·`ts` 신선도 검사)이 네트워크 전송 공격을 차단하고 제2 방어선(전력 기반 물리 교차 검증)이 정상 서명된 센서 위장 공격까지 포착하는 책임 분리형 보안 구조와 재현 가능한 공통 인터페이스 규약(`v1.2`, [PR #57](https://github.com/Jakpae/blood-fridge-testbed/pull/57) merge됨)을 제시한다 (RQ1).
2. **비침습 실시간 스트리밍 위변조 탐지·원인 분리·온도 복원 파이프라인 구현**: 비인과적 미래 참조를 제거한 비지도 전력 상태 분류(GMM), 학습 분포 밖 과열 구간에서의 외삽 실패 위험을 완화하도록 설계한 1차 열물리-기계학습 하이브리드 열모델, 증발기 배관 표면 온도 기반 가상 온도 센서 설계, 문 열림 외란과 결측을 견디는 강건 CUSUM 및 조작 원인 센서 판별(`T` 단독 대 `T+P` 동시 위조)을 1분 단위 실시간 스트리밍 엔진으로 통합하고 상황별 실제 온도 복원 메커니즘을 구축한다 *(실물 냉장고 보정·공격 검증은 후속 확장, D1)* (RQ2).
3. **4종 보안 전송 모드의 공격 차단성 및 임베디드 오버헤드 실측 평가 체계**: `평문`, `HMAC`, `TLS`, `HMAC+TLS` 4개 보안 조건에서 다종의 네트워크 주입·재전송·중간자 공격 차단율을 검증함과 동시에, 지속 연결과 재연결 환경에서의 와이어 바이트·종단 간 지연·핸드셰이크 시간·ESP32 리소스 비용을 정량 비교하여 의료·콜드체인 IoT 배포를 위한 실증적 설계 근거를 제공한다 *(※ 편집 주석: 순수 `평문(plain)` 모드는 현행 시스템에 없으므로 실험용 구성이 별도로 필요하며, 구체 수치는 실험 결과에 따라 확정한다)* (RQ1, RQ3).
4. **네트워크 손상과 물리 기반 이상 탐지 간의 종단 간 결합 영향 규명**: 격리망 트래픽 제어(`tc netem`)와 오프라인 재생(`B-09`)을 병행하여 패킷 손실·극한 지연(`B-06`)·시각 신선도 및 `late` 저장 정책(규약 v1.2, [PR #57](https://github.com/Jakpae/blood-fridge-testbed/pull/57) merge됨)이 실시간 CUSUM 탐지 지연, 안전 상한(6 °C) 도달 전 경보 여유, 그리고 결측·공격 구간 온도 복원 정확도에 미치는 연쇄 영향과 계측 채널 분리(`env_only` 대 `both`)의 보호 효과를 정량적으로 규명한다 *(※ 편집 주석: 실험 결과에 따라 확정)* (RQ2).

본 논문의 나머지 구성은 다음과 같다. 2장에서는 선행연구를 다섯 분야로 나누어 검토하고 기존 문헌의 공백과 본 연구의 차별성을 도출한다. 3장에서는 테스트베드 아키텍처, 통신 무결성 규약 및 위협 모델을 정의하고, 4장에서는 전력 기반 실시간 위변조 탐지 및 온도 복원 엔진의 설계를 기술한다. 5장에서는 실험 환경과 연구 질문별 평가 결과를 제시하며, 6장에서 운영·물리 모델 상의 한계와 확장 방안을 논의한 뒤 7장에서 결론을 맺는다.

---

## 2. 관련 연구 (Related Work)

본 연구는 ① 산업 제어시스템(ICS/CPS) 물리 기반 공격 탐지, ② 전력 사이드채널 및 비침습 부하 모니터링(NILM), ③ 혈액·의약품 콜드체인 모니터링 보안, ④ IoT 경량 메시징 프로토콜 보안 오버헤드, ⑤ 통신 손실·지연 환경에서의 상태 추정 및 공격 탐지의 다섯 연구 영역이 교차하는 지점에 위치한다. 이하에서는 각 분야의 핵심 선행연구를 검토하고 본 연구와의 차이를 비교한다.

### 2.1 제어시스템 거짓 데이터 주입(FDI) 및 물리 모델 기반 이상 탐지

센서 측정값의 통계적 정상성만으로 공격을 가려낼 수 없다는 사실은 Liu 등 [[1](https://doi.org/10.1145/1952982.1952995)]이 전력망 상태 추정기를 대상으로 정식화한 거짓 데이터 주입(False Data Injection, FDI) 공격을 통해 널리 알려졌다. 공격자가 물리 시스템의 구조(관측 행렬)를 알면 잔차(residual)를 증가시키지 않고도 상태 추정값을 원하는 방향으로 왜곡하는 공격 벡터를 구성할 수 있으며, 이를 막기 위해서는 공격자가 접근할 수 없는 핵심 계측 지점을 선별 보호해야 한다 [[1](https://doi.org/10.1145/1952982.1952995)]. 동적 공정 제어 영역에서는 Cárdenas 등 [[2](https://doi.org/10.1145/1966913.1966959)]이 물리 동역학 모델의 예측 잔차에 Page [[6](https://doi.org/10.1093/biomet/41.1-2.100)]의 누적합(CUSUM) 변화점 탐지기를 결합하여 점진적 센서 조작을 탐지하고, 공격 인지 후 모델 예측값으로 제어 루프를 유지하는 안전 여유 관점을 제시하였다. 이어 Urbina 등 [[3](https://doi.org/10.1145/2976749.2978388)]은 수처리 테스트베드 분석을 통해 단일 시점 무상태(stateless) 탐지기보다 CUSUM과 같은 상태 기반(stateful) 탐지기가 허용 오경보율 제약 아래에서 스텔스 공격의 최대 물리적 피해량을 효과적으로 제한함을 입증하였다.

한편 Mo와 Sinopoli [[5](https://doi.org/10.1109/ALLERTON.2009.5394956)]는 공격자가 설비를 파괴하면서 과거 정상 구간의 센서 출력을 그대로 재전송하는 재생 공격 앞에서는 수동적 잔차 탐지기가 무력해짐을 증명하고, 제어 명령에 비밀 확률 신호를 중첩하는 물리 워터마킹을 제안하였다. 그러나 능동적 워터마킹은 본체 제어 루프를 직접 변조해야 하므로 인증된 의료·혈액 냉장고에는 적용하기 어렵고 압축기 수명과 온도 안정성을 저해할 우려가 있다. 또한 Giraldo 등 [[4](https://doi.org/10.1145/3203245)]은 CPS 물리 기반 공격 탐지 서베이에서 순수 블랙박스 기계학습 예측기가 학습 데이터 분포를 벗어난 극단적 공격 상황에서 외삽(extrapolation)에 실패할 위험과, 시뮬레이션에 편중된 연구들을 실제 네트워크·센서 제약이 존재하는 실물 테스트베드로 확장할 필요성을 핵심 과제로 지목하였다. 본 연구는 설비 제어기를 전혀 개조하지 않는 수동·비침습 구조를 유지하면서, 제어망과 분리된 전력 계측 채널로 재생 공격(`defrost_replay`, `compoff_replay`)과 다중 센서 위조(`multi`)의 물리적 모순을 포착하고, 1차 열물리 방정식 골격 위에 도메인 제한 기계학습 보정층을 얹어 분포 외 과열 구간에서의 외삽 실패 위험을 완화하도록 설계하였다.

### 2.2 전력 사이드채널 및 비침습 부하 모니터링(NILM) 기반 상태 추정·보안

전원선에서 계측한 전력 신호만으로 기기의 내부 운전 상태를 파악하는 비침습 부하 모니터링(Non-Intrusive Load Monitoring, NILM)은 Hart [[7](https://doi.org/10.1109/5.192069)]에 의해 체계화되었다. Hart는 냉장고와 같이 압축기·히터를 가진 열 기기가 뚜렷한 유효전력 단차와 상태 전이 특성을 지닌다는 점을 보였으며, 이후 Kelly와 Knottenbelt [[8](https://doi.org/10.1145/2821650.2821672)]는 심층 신경망을 이용해 가전별 부하 분해 정확도를 높였다. 최근 Rafati 등 [[9](https://doi.org/10.3390/en15010341)]은 냉난방공조(HVAC)·냉동 설비에서 NILM을 활용한 비침습 고장 탐지·진단 연구들을 종합하면서, 빌딩 제어망 개조 없이 압축기·제상 이상을 식별할 수 있는 장점을 정리하는 동시에 가변속 인버터 압축기에서의 상태 중첩 한계를 지적하였다. 그러나 전통적 NILM 및 고장 진단 연구들은 에너지 분해나 우발적 기계 결함을 다룰 뿐, 공격자가 센서 보고값을 조작해 이상을 은폐하는 적대적 위협이나 내부 물리량(고내 온도) 역산을 목적으로 하지 않는다.

보안 분야에서는 제어망과 물리적으로 분리된 전력선을 대역 외 신뢰 채널로 활용하려는 시도가 이어졌다. Clark 등 [[10](https://www.usenix.org/conference/healthtech13/workshop-program/presentation/Clark)]의 WattsUpDoc은 소프트웨어 수정이 규제상 불가능한 임베디드 의료기기의 외부 전원선에서 소비 전력 파형을 수집해 악성코드 감염을 비침습적으로 탐지하였으며, 의료 설비 보안에서 '본체 비개조 전원선 감시'가 갖는 높은 실용성을 입증하였다. 산업 제어 영역에서도 Xiao 등 [[11](https://doi.org/10.1631/FITEE.1601540)]의 NIPAD가 PLC의 미세 전력 파형으로 제어 로직 변조를 탐지하였고, Li 등 [[12](https://doi.org/10.1109/TIFS.2024.3451362)]의 PowerGuard는 모션 컨트롤러의 모터 구동 전력을 물리적 신뢰 앵커로 삼아 제어망 로그 위조를 검출하였다. 그러나 이들 전력 사이드채널 보안 연구는 주로 고주파 파형 분석을 통한 악성 실행의 이진 판정이나 고속 기계 운동 검증에 초점을 두고 있다. 본 연구는 별도 수동 라벨링이 필요한 지도형 딥러닝 [[8](https://doi.org/10.1145/2821650.2821672)]이나 고가 오실로스코프 대신 저가 분리형 CT 전력 모듈의 저속(1 Hz 샘플링 → 10초 발행 → 1분 집계) 유효전력에 비지도 가우시안 혼합 모델(GMM)을 적용해 대기·냉각·제상 상태를 식별하고, 이를 동적 열역학 모델에 결합하여 긴 열 시정수를 갖는 냉장고의 실제 내부 온도를 연속 복원하고 조작된 센서 원인까지 분리한다는 점에서 차별화된다.

### 2.3 혈액·의약품 콜드체인 모니터링 및 데이터 무결성

혈액 및 온도 민감 의약품의 콜드체인 품질 관리를 위해 Abarca 등 [[13](https://doi.org/10.1016/j.sna.2009.03.018)]은 수혈용 혈액제제의 온도 이력을 연속 추적하는 지능형 센서를 개발하였고, Dusseljee-Peute 등 [[14](https://doi.org/10.2196/medinform.9510)]은 대학병원 수혈 체인 현장에서 능동 RFID 온도 태그를 실증하여 병원 내 보관·이송 과정의 실시간 가시성과 문 여닫기 등 일상 운영 요인의 영향을 분석하였다. 그러나 이러한 전통적 모니터링 시스템은 온도 센서와 네트워크가 항상 정직한 값을 보고한다고 전제하므로, 2026년 냉장설비 원격 제어기 침해 경보 [[17](https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/)] 및 슈퍼마켓·EFS 피해 보도 [[18](https://www.bleepingcomputer.com/news/security/cyberattack-shuts-down-refrigerators-at-french-supermarkets/), [19](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)]에서 확인된 적대적 제어 조작과 센서 위장 결합 위협에 대응할 수 없다.

콜드체인 데이터의 위변조를 막기 위한 최근 연구들은 주로 블록체인에 주목하였다. Kim 등 [[15](https://doi.org/10.3390/app10093330)]은 Hyperledger Fabric 기반 혈액 콜드체인 시스템을 구축해 다기관 간 혈액 이력과 온도 기록의 사후 불변성을 확보하였고, Singh 등 [[16](https://doi.org/10.3390/s20143951)]은 IoT 온도 센서와 스마트 컨트랙트를 결합한 의약품 콜드체인 감시 구조를 제안하였다. 하지만 블록체인은 데이터가 원장에 기록된 **이후**의 사후 조작만 방지할 뿐, 원장 입력 이전 단계에서 침해된 센서나 제어기가 정상 범위의 거짓 온도를 서명해 올리는 물리 계층 위조에는 스마트 컨트랙트 역시 정상으로 오판한다. 본 연구는 무거운 합의 오버헤드를 수반하는 블록체인 대신 경량 MQTT 보안 계층으로 전송 무결성을 보장하고, 계측 채널(`pwr`)을 공격자가 건드릴 수 없다는 가정(A1, [`threat-model.md`](threat-model.md)) 아래에서 센서 단 거짓 서명 문제를 전력·증발기 배관 온도·표시 온도의 3중 물리 교차 검증으로 탐지하도록 설계하였다.

### 2.4 IoT 경량 메시징(MQTT·CoAP) 보안 및 암호 오버헤드

산업·의료 IoT 테스트베드에서 널리 쓰이는 MQTT 프로토콜은 기본 명세에 페이로드 종단 간 서명이나 재전송 방지 카운터가 포함되어 있지 않아 별도의 보안 설계가 요구된다. Katsikeas 등 [[20](https://doi.org/10.1109/ISCC.2017.8024687)]은 산업용 IoT 환경에서 MQTT에 경량 페이로드 암호·인증을 적용했을 때의 지연과 임베디드 리소스 사용량을 평가하였고, Sanjuan 등 [[21](https://doi.org/10.1109/ACCESS.2020.3003998)]은 저성능 노드의 TLS 인증서 부담과 키 유출 위험을 줄이기 위해 암호화 스마트카드 기반 MQTT 보안 구조를 실측하였다. 또한 Westphall 등 [[22](https://doi.org/10.1109/SAS48726.2020.9220033)]은 CoAP/DTLS 환경에서 비대칭 핸드셰이크 비용이 전체 지연과 연산 부하를 지배하며 전송 주기에 따라 상각 양상이 달라짐을 정량화하였다.

프로토콜 및 연결 관리 차원의 비교 연구로서 Seoane 등 [[23](https://doi.org/10.1016/j.comnet.2021.108338)]은 패킷 손실·지연이 주입된 에뮬레이션 망에서 보안이 적용된 MQTT(TLS)와 CoAP(DTLS)의 대역폭·CPU·전달 지연을 체계적으로 대조하였으며, Dimov 등 [[24](https://doi.org/10.1109/NOMS54207.2022.9789806)]은 TLS 적용 MQTT에서 지속 연결(persistent) 대비 주기적 재연결(reconnect) 및 QoS 수준에 따라 자원 소비가 급증함을 실측하였다. 그러나 기존 IoT 보안 성능 연구들은 전송 계층의 트래픽·지연·전력 지표 측정에서 평가가 종료되며, 브로커나 전송 계층과 독립적으로 종단 간 메시지 무결성·단조 순서(`boot`, `seq`)·시각 신선도(`ts`)를 검증하는 애플리케이션 계층 HMAC 봉투와 TLS의 조합 비용, 그리고 그 보안 처리가 상위 CPS 이상 탐지 엔진에 미치는 영향까지는 다루지 않았다. 본 연구는 이들 연구의 실험 방법론(지속 연결 대 재연결 분리 측정, 네트워크 손상 주입)을 계승하여 `평문`, `HMAC`, `TLS`, `HMAC+TLS` 4개 모드의 오버헤드와 공격 차단율을 ESP32 및 게이트웨이에서 일관되게 평가할 계획이다 *(순수 `평문(plain)` 모드는 별도 실험용 구성이 필요하며, 결과 수치는 5장에서 확정)*.

### 2.5 통신 패킷 손실·지연 환경에서의 상태 추정 및 공격 탐지

네트워크를 통해 계측값이 전달되는 제어·감시 시스템에서 통신 품질 열화는 상태 추정 정확도를 직접 제약한다. Sinopoli 등 [[25](https://doi.org/10.1109/TAC.2004.834121)]은 간헐적 패킷 손실이 존재하는 칼만 필터에서 손실률이 임계치를 넘으면 추정 오차 공분산이 발산함을 이론적으로 규명하였다. 보안 관점에서 Ding 등 [[26](https://doi.org/10.1016/j.neucom.2017.10.009)]은 네트워크 유도 지연과 패킷 드롭아웃이 상태 추정 잔차를 증가시켜 자연적인 통신 열화와 악의적 공격의 구분을 어렵게 만드는 복합 환경의 난제를 정리하였다. 또한 Abbadi와 Jamouli [[27](https://doi.org/10.1109/SYSTOL.2019.8864787)]는 패킷 드롭아웃과 재생 공격이 공존하는 CPS를 스위칭 시스템으로 모델링해 안정화 조건을 도출하였고, Sargolzaei 등 [[28](https://doi.org/10.1109/TII.2019.2952067)]은 통신 지연이 있는 네트워크 제어시스템에서 관측기와 신경망을 결합해 FDI 공격 신호를 실시간 추정·완화하는 기법을 제시하였다.

그러나 기존 제어 이론 중심의 연구들은 주로 이상화된 베르누이 드롭 모델이나 단일 공유 네트워크 상의 수치 시뮬레이션에 머물러 있으며, 실제 TCP 재전송 위에서 동작하는 MQTT QoS 1 스트림, 재전송 공격 방지를 위한 수신 측 시각 신선도 차단(`stale`), 늦게 도착한 표본을 기다리는 1분 구간 집계 대기 시간(`grace-ms`), 그리고 센서 결측 구간에서의 전력 열모델 개루프 복원(`gap_thermal`)이 맞물릴 때 나타나는 실제 탐지 지연과 복원 오차 특성을 규명하지 못하였다.

### 2.6 연구 공백 및 본 연구의 차별성

표 1은 앞서 검토한 다섯 분야 선행연구와 본 연구의 보장 범위를 핵심 요구사항별로 비교한 결과이다.

**Table 1. 선행연구 5개 분야와 본 연구의 기능 및 검증 범위 비교**

| 연구 분류 및 대표 문헌 | 대역 외 신뢰 채널 분리 | 센서 단 위장·재생 공격 탐지 | 실제 물리량(온도) 실시간 복원 및 원인 분리 | 경량 보안 프로토콜(HMAC/TLS) 오버헤드 실측 | 통신 손실·지연의 탐지·복원 종단 간 영향 분석 | 본체 비개조 콜드체인 실물 테스트베드 |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. CPS/ICS 물리 기반 공격 탐지**<br>[[1](https://doi.org/10.1145/1952982.1952995)–[6](https://doi.org/10.1093/biomet/41.1-2.100)] | △<br>*(일부 계측기 보호 가정)* | ● | △<br>*(제어 유지 위주, 다채널 원인 분리 제한)* | ○ | ○ | ○<br>*(전력망·화학·수처리 중심)* |
| **2. NILM 및 전력 사이드채널 보안**<br>[[7](https://doi.org/10.1109/5.192069)–[12](https://doi.org/10.1109/TIFS.2024.3451362)] | ●<br>*(전원선 분리 계측)* | ●<br>*([[10](https://www.usenix.org/conference/healthtech13/workshop-program/presentation/Clark)–[12](https://doi.org/10.1109/TIFS.2024.3451362)])* | ○<br>*(이진 이상 판정 또는 기계 모션 위주)* | ○ | ○ | △<br>*(의료 CPU·PLC·모션 제어기)* |
| **3. 혈액·의약품 콜드체인 모니터링**<br>[[13](https://doi.org/10.1016/j.sna.2009.03.018)–[16](https://doi.org/10.3390/s20143951)] | ○ | ○<br>*(사후 원장 불변성만 보장, 오라클 한계)* | ○ | △<br>*(블록체인·기본 암호 위주)* | ○ | ●<br>*([[13](https://doi.org/10.1016/j.sna.2009.03.018), [14](https://doi.org/10.2196/medinform.9510)] 비적대적 환경)* |
| **4. IoT MQTT/CoAP 보안 성능 평가**<br>[[20](https://doi.org/10.1109/ISCC.2017.8024687)–[24](https://doi.org/10.1109/NOMS54207.2022.9789806)] | ○ | ○<br>*(전송 구간 보호 한정)* | ○ | ● | △<br>*(전송 지연·대역폭 지표 한정)* | ○ |
| **5. 손실·지연 하 상태 추정·공격 탐지**<br>[[25](https://doi.org/10.1109/TAC.2004.834121)–[28](https://doi.org/10.1109/TII.2019.2952067)] | ○ | ●<br>*([[26](https://doi.org/10.1016/j.neucom.2017.10.009)–[28](https://doi.org/10.1109/TII.2019.2952067)])* | △<br>*(공유 망 관측기 보상)* | ○ | △<br>*(이론·수치 모델 위주, 프로토콜 신선도 미결합)* | ○ |
| **본 연구 (제안 시스템)** | **●**<br>*(제어망 `env` ↔ 전력 `pwr` 분리)* | **●**<br>*(전송 차단 + 물리 위장·재생 탐지)* | **●**<br>*(전력 열모델·가상센서 복원 및 `T`/`T+P` 분리)* | **◐**<br>*(계획, 5장에서 검증; 순수 평문 `plain`은 별도 실험용 구성 필요)* | **◐**<br>*(계획, 5장에서 검증; 손실·지연·`stale`/`late`·채널 분리)* | **○→◐**<br>*(후속 확장, D1: 1차 논문은 에뮬레이터+ESP32 실측 중심; 실물 냉장고 EXP-D는 후속 연구)* |

*(범례: ● 충족 / 직접 다룸, ◐ 계획(5장에서 검증 예정), △ 부분 충족 / 제한적 다룸, ○ 다루지 않음)*

이상의 비교를 통해 확인되는 기존 연구의 네 가지 핵심 공백과 본 연구의 차별점은 다음과 같이 요약된다.

1. **콜드체인 오라클 문제의 물리적 해결**: 사후 기록 불변성에 머무는 블록체인 기반 콜드체인 연구 [[15](https://doi.org/10.3390/app10093330), [16](https://doi.org/10.3390/s20143951)]와 달리, 계측 채널(`pwr`)을 공격자가 건드릴 수 없다는 가정(A1, [`threat-model.md`](threat-model.md)) 아래에서 설비 제어기와 온도·압력 센서가 동시에 장악되어 유효한 서명으로 거짓 온도를 보고하더라도 대역 외 전력 채널과의 열역학적 불일치를 통해 실시간으로 위변조를 검출하도록 설계하였다.
2. **저속 전력 계측 기반의 정량적 온도 복원 및 원인 분리**: 고주파 파형 기반 이진 악성코드·로직 탐지에 집중한 기존 전력 사이드채널 연구 [[10](https://www.usenix.org/conference/healthtech13/workshop-program/presentation/Clark), [11](https://doi.org/10.1631/FITEE.1601540), [12](https://doi.org/10.1109/TIFS.2024.3451362)]를 확장하여, 10초 주기 저속 전력 데이터와 비침습 증발기 배관 표면 온도(`Te`)의 교차 검증만으로 공격 구간과 통신 결측 구간 모두에서 실제 고내 온도를 연속 복원하고 조작 범위(`T` 단독 위조 대 `T+P` 동시 위조)를 식별한다.
3. **보안 프로토콜·네트워크 손상·물리 탐지 엔진의 종단 간 통합 검증**: 이상적 통신을 가정한 CPS 탐지 연구 [[2](https://doi.org/10.1145/1966913.1966959), [3](https://doi.org/10.1145/2976749.2978388)]와 전송 지표에서 멈춘 IoT 보안 연구 [[20](https://doi.org/10.1109/ISCC.2017.8024687), [23](https://doi.org/10.1016/j.comnet.2021.108338), [24](https://doi.org/10.1109/NOMS54207.2022.9789806)]를 하나의 실시간 MQTT 파이프라인으로 연결하여, 보안 모드별 오버헤드와 패킷 손실·지연·시각 신선도 정책이 최종 물리 탐지 지연과 온도 복원 오차에 미치는 영향을 종단 간으로 평가할 계획이다 *(5장에서 검증 예정)*.
4. **비개조 실물 배치 가능성과 명시적 신뢰 경계 설계**: 냉매 배관 천공이나 본체 제어기 개조 없이 외장 분리형 CT와 배관 표면 온도 센서만으로 구성 가능한 하드웨어·펌웨어·게이트웨이 아키텍처를 설계하고, 계측 채널 격리 가정이 성립하는 범위와 한계를 위협 모델 차원에서 투명하게 정식화한다 *(실물 냉장고 검증은 후속 확장, D1)*.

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
