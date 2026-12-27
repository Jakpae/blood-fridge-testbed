# 위협 모델 (`threat-model.md`)

본 문서는 혈액 냉장고 센서 위변조 탐지·복원 테스트베드의 보안 경계, 신뢰 가정, 공격자 능력, 공격 표면, 그리고 **범위 밖(Out of Scope) 항목**을 정의한다.
아키텍처와 프로토콜 세부 규격은 [`docs/interfaces.md`](../interfaces.md)(v1.7), 실시간 탐지 동작은 `detection/README.md`, 브로커 접근 제어는 `gateway/broker/policy.py`, 인증서 관리는 `gateway/certs/README.md`, OT 보안 일반 분류는 NIST SP 800-82 Rev. 3([https://doi.org/10.6028/NIST.SP.800-82r3](https://doi.org/10.6028/NIST.SP.800-82r3))을 따른다.

---

## 1. 보호 자산과 보안 목표

### 보호 자산 (Assets)
1. **혈액제제(적혈구) 보관 안전성**: 보관 온도 1~6°C 유지 여부(실제 고내 온도 $T_{\text{true}}$가 6°C 상한을 넘는지 적시에 인지해야 함; [Dusseljee-Peute et al., 2019](https://doi.org/10.2196/medinform.9510)).
2. **센서 측정 데이터 무결성 및 진위성**: 표시 온도(`T`), 증발기 배관 온도/냉매 압력(`Te`/`P`), 전력(`W`) 및 외기 온도(`Ta`) 시계열.
3. **탐지·복원 결과 신뢰성**: 실시간 추정값(`det/est`: `T_est`, `state`, `scores`)과 경보 이벤트(`det/alarm`: `event`, `sensors`, `onset_ts`).
4. **인증 비밀정보**: 노드별 32바이트 HMAC-SHA256 키(`BFT_KEY_*`), MQTT 계정 비밀번호, TLS CA/서버 개인키.

### 보안 목표 (Security Goals)
- **전송 무결성 및 재전송 방지**: 네트워크 구간의 위조·변조·재전송·기한 만료 주입 메시지 등 거부 대상을 수신 측 8단계 검증으로 차단(`verdict` 기록)하고, 30~3,600 s 지연된 `tele`와 30 s~24시간 지연된 `det/alarm`(v1.7)은 `late`로 구분 수용한다.
- **스텔스 센서 위조 탐지**: 제어망과 온도·압력 센서가 장악되어 정상 서명된 거짓 값이 유입되더라도, 대역 외 전력 계측과 열물리 모델로 위변조를 탐지.
- **실제 온도 복원 및 원인 판별**: 위조 구간에서 조작된 센서(`T` vs `T+P`)와 조작 시작 시각(`onset_ts`)을 추정하고, 실제 고내 온도를 복원하여 운영자의 긴급 혈액 이송 판단을 지원.

---

## 2. 시스템 경계 및 신뢰 구역 (Trust Boundaries)

```mermaid
flowchart LR
    subgraph UNTRUSTED["비신뢰 영역: 제어망 (공격자 장악 가능)"]
        CTRL["냉장고 제어기<br/>(압축기 · 제상 히터)"]
        ENV["환경 노드 (env)<br/>T, Te(P) 측정 · HMAC 서명"]
        NET_CTRL["제어망 링크<br/>(Wi-Fi / Ethernet, 1883/8883)"]
        CTRL -. 물리 열 영향 .-> ENV
        ENV --> NET_CTRL
    end

    subgraph OOB["신뢰 영역 1: 대역 외 계측 채널 (공격자 접근 불가 가정)"]
        PWR_LINE["AC 전원선 (비접촉 CT / PZEM-004T)"]
        PWR["전력 노드 (pwr)<br/>W, V, I, PF, Wh, Ta 측정 · HMAC 서명"]
        NET_PWR["분리된 계측 채널<br/>(MVP: 브로커 계정 분리 / 실운영: 물리·망 분리)"]
        CTRL == 실제 소비 전력 ==> PWR_LINE
        PWR_LINE --> PWR --> NET_PWR
    end

    subgraph TCB["신뢰 영역 2: 게이트웨이 (TCB)"]
        NTP["Chrony NTP 서버<br/>(UDP 123)"]
        BROKER["Mosquitto 브로커<br/>(Dynamic Security ACL · 고정 clientid · TLS 8883)"]
        COLL["수집기 (collector)<br/>8단계 검증 · (boot,seq) 디스크 영속화<br/>SQLite verdict + InfluxDB (tele/gt)"]
        DET["실시간 탐지 엔진 (det)<br/>1분 집계(최대 90 s 대기) · GMM · 열모델 · CUSUM<br/>power_lost / env_lost · (boot,seq) 디스크 저장"]
        DASH["대시보드 · 경보<br/>(구독 전용 계정: status, det/alarm)"]
        NET_CTRL --> BROKER
        NET_PWR --> BROKER
        BROKER --> COLL
        BROKER --> DET
        DET --> BROKER
        DET --> DASH
    end
```

> **MVP와 실운영 환경의 분리 수준 차이 (`docs/interfaces.md` 1~2장)**
> 실운영 환경에서는 `pwr` 채널을 제어망과 물리적·네트워크 계층(별도 유선/VLAN/격리 AP 또는 LPWAN)으로 완전히 분리해야 한다. 본 테스트베드 MVP에서는 동일 격리망 브로커를 쓰되 **노드별 독립 MQTT 계정(Mosquitto Dynamic Security ACL, 고정 `clientid`)과 독립 32바이트 HMAC 키**로 논리적 경계를 먼저 검증한다. 기본 구성에서 평문 포트 `1883`은 게이트웨이 호스트 내부(`127.0.0.1`)에만 열리며, 격리망 노출은 `8883`(TLS)이 기본이다(`1883` 격리망 개방은 EXP-C 평문 비교 실험 시 별도 구성으로만 수행). TLS CA 개인키는 `gateway/certs/private/ca.key`로 분리 보관한다(`gateway/certs/README.md`).

---

## 3. 핵심 신뢰 가정 (Trust Assumptions)

본 연구의 보안 보장은 아래 네 가지 핵심 가정 위에 성립한다.

| ID | 가정 | 근거 및 구현 반영 |
| --- | --- | --- |
| **A1 (핵심)** | **계측 채널(전력)은 공격자가 접근할 수 없다.** | `pwr` 노드 하드웨어·펌웨어, AC 전원선 계측부(CT/PZEM-004T), `pwr` 노드에 연결된 외기 온도 센서(`Ta`), `pwr` 전송 경로 및 `BFT_KEY_*_PWR` 키는 제어망과 분리되어 공격자가 읽기·변조·차단·위조할 수 없다. (`Ta`를 `pwr`에 배치한 이유는 `docs/interfaces.md` 1장 참조: 열모델 입력 오염 방지.) |
| **A2** | **게이트웨이(TCB)는 침해되지 않았다.** | Mosquitto 브로커, 수집기(`collector`), 실시간 탐지 엔진(`det`), NTP 서버(`chrony`), 시계열 DB 및 `verdict` 로그 저장소는 신뢰 구역 내부에 격리되어 정상 동작한다. |
| **A3** | **보정(학습) 기간 데이터는 정상이다.** | `detection calibrate`에 사용되는 정상 운전 데이터(시뮬레이션 10~30일, 실측 4일 이상)에는 센서 위변조나 제어기 조작이 포함되지 않았다. |
| **A4** | **설비 운전 상태가 전력으로 구분된다.** | 대상 냉장고는 정속형 압축기와 제상 히터를 갖추어 대기·냉각·제상 상태가 유효전력 수준(예: 약 35 W / 300 W / 550 W 이상)으로 분리된다. |

---

## 4. 공격자 능력 모델 (Adversary Model)

2026년 냉장설비 원격 제어기(`Danfoss AK-SC/AK-SM`, `Copeland xweb`, `Dixell xweb`) 침해 전반에 대한 CERT-FR 공식 보안 경보([CERTFR-2026-ALE-012](https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/), 2026-10-12~2026-12-01 — 2026-12-21 HTTP 200 직접 확인), 피해 기관별 보도인 프랑스 슈퍼마켓 냉장설비 원격 제상 사건([BleepingComputer-1](https://www.bleepingcomputer.com/news/security/cyberattack-shuts-down-refrigerators-at-french-supermarkets/)) 및 프랑스 혈액원(EFS) 공급업체 침해 경유 온도·제상 설정 조작 사건([BleepingComputer-2](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/)) *(2026-12-21 자동 직접 열람 시 두 링크 모두 HTTP 403 차단 — 원문 본문 재확인 `(미확인)`, 웹 검색으로 실존 및 핵심 사실 교차 확인)*, 그리고 ICS 스텔스 공격 문헌([Liu et al., 2011](https://doi.org/10.1145/1952982.1952995); [Urbina et al., 2016](https://doi.org/10.1145/2976749.2978388); [Mo & Sinopoli, 2009](https://doi.org/10.1109/ALLERTON.2009.5394956))을 바탕으로 공격자를 두 계층으로 모델링한다. *(참고: CERT-FR 경보 원문은 특정 피해 기관명을 언급하지 않는 제어기 침해 전반 경보이며, 슈퍼마켓·EFS 피해 사례는 위 보도 출처에 근거한다.)*

### 4.1 계층 1: 제어망 네트워크 공격자 (Network Adversary)
- **능력**:
  - 제어망(Wi-Fi/Ethernet) 트래픽 도청(평문 1883 환경).
  - 임의 MQTT 메시지 주입(서명 누락, 위조 서명, 타 노드 ID 사칭).
  - 과거 캡처한 정상 서명 메시지의 단순 재전송, `boot` 카운터 되감기, 지연 후 재전송.
  - ARP 스푸핑 등 중간자(MITM) 공격을 통한 패킷 변조·드롭·지연 주입(격리망 실험 환경).
- **제약**: `pwr` 채널 및 게이트웨이 내부에는 접근 불가. 유효한 노드 HMAC 키와 TLS 서버 개인키를 모름.
- **방어 계층**: **제1 방어선(프로토콜·암호 무결성)** — TLS 8883 + Mosquitto Dynamic Security ACL(고정 `clientid` 바인딩) + `docs/interfaces.md` 6장의 **8단계 검증**(`malformed`, `unknown_node`, `id_mismatch`, `auth_fail`, `replay`, `stale`, `future`, 및 지연 `tele`의 `late` 수용; `gateway/collector/integrity.py`, `detection/integrity.py`).

### 4.2 계층 2: 제어망·설비 장악 공격자 (Compromised-Plant / Stealthy Cyber-Physical Adversary)
- **능력**:
  - **냉장설비 공급업체 침해를 통한 원격 관리 경로(벤더 원격관리·공급망 경로) 장악** 또는 제어망 내부 침투를 통한 냉장고 제어기 원격 조작: 제상 히터 강제 가동(`defrost`) 또는 압축기 강제 정지(`comp_off`)를 통해 실제 고내 온도를 6°C 상한 이상으로 상승시킴. CERT-FR은 냉장설비 원격 제어기 침해 경보에서 설정 전체, 특히 **제상 일정 확인(`"Vérifier l’intégralité de la configuration, notamment les plages de dégivrage."`, [CERTFR-2026-ALE-012](https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/))**을 핵심 점검 항목으로 권고하고 있다. 한편 2026년 11월 EFS 사건 보도([BleepingComputer-2](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/))에서는 냉장설비 공급업체 침해를 통해(원격 관리 경로로 추정) 온도·제상 설정만 변경되어 기존 온도 경보가 정상 작동했으나, 본 계층은 센서 위장까지 결합된 진화 위협을 가정한다.
  - `env` 노드 펌웨어·센서·키(`BFT_KEY_*_ENV`) 장악: 거짓 표시 온도(`T`) 또는 온도와 물리적으로 일관되게 조작한 증발기 온도/냉매 압력(`Te`/`P`)을 **유효한 HMAC 서명과 최신 `(boot, seq, ts)`**로 포장해 발행.
  - 공격 시나리오 7종(`simulation/attacks.py` 기준):
    - 단순 센서 조작(설비 조작 없음): `offset`(-1.5°C 고정 편향), `spike`(±4°C 순간 튐), `drift`(-0.01°C/분 점진 편향), `multi`(설비 조작 없이 `T`와 `P` 동시 -1.5°C 일관 변조).
    - 제어 조작 + 위장(스텔스) 공격: `defrost_freeze`(히터 강제 가동 + `T`,`P` 동결), `defrost_replay`(제상 일정·기능 악용 현실 위협인 `"notamment les plages de dégivrage"` 점검 권고[[CERTFR-2026-ALE-012](https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/)]에 대응하여, 제상 히터를 강제 가동하면서 `env` 채널에는 24시간 전 정상 기록을 재생), `compoff_replay`(압축기 정지 + 24시간 전 정상 기록 재생).
- **제약**: **가정 A1에 따라 계측 채널(전력 `pwr`, 외기 온도 `Ta`)에는 접근할 수 없다.** 따라서 공격자가 제상 히터를 켜거나 압축기를 끄면, 그 물리적 전력 소비 변화는 `pwr` 채널에 그대로 노출된다.
- **방어 계층**: **제2 방어선(물리 모델 기반 탐지·복원)** — `pwr` 전력 GMM 상태 판별 → 1차 열모델 + ML 보정층(`ThermalModel`) → 압력/증발기 가상 온도 센서(`VirtualTemp`) → 30분 개루프 잔차 단측 CUSUM(`thermal`) 및 제어 전환점 정합성(`switch`) → 원인 판별(`T`, `T+P`) → 실제 온도 복원(`T_est`).

---

## 5. 공격 표면 및 방어 매핑

### 5.1 구성요소별 공격 표면

| 공격 표면 | 위협 / 공격 벡터 | 방어 기제 | 잔여 위험 / 비고 |
| --- | --- | --- | --- |
| **냉장고 본체 제어기** | 원격 제상 강제 가동, 압축기 정지, 설정 온도 변경 | `pwr` 전력 상태 판별(비정상 장시간 제상·냉각 부재 노출) + 열모델 잔차 CUSUM | 히터 공격 시 6°C 도달까지 약 15분으로 짧아, 시뮬레이션 기준 위장 공격 150회 중 12회는 6°C 초과 후 경보 발생 |
| **환경 노드 (`env`) 센서·펌웨어** | 거짓 `T`, `Te`/`P` 생성 후 정상 키로 서명(FDI, 동결, 전날 기록 재생) 또는 메시지 지연 유발 | 제2 방어선(전력 열모델 + 가상 온도 센서 + CUSUM + 원인 판별) + **`env_lost`(시작 v1.5: 연속 5분 또는 최근 30분 중 15분 이상 `T` 미수신·마감 초과 지연; 끝 v1.6: 5분 연속 수신·최근 30분 결측 5분 이하)** | 극소 편향(여유값 $k$ 이내 미세 드리프트)은 탐지 지연이 커짐. `env_lost` 동안에는 비교할 보고값이 없어 위변조 검사가 멈춤 |
| **제어망 링크 (Wi-Fi/Ethernet)** | 평문(1883, 기본 `127.0.0.1` 한정) 도청, MITM 변조, 패킷 주입·재전송·지연, 패킷 손실 유발 | TLS(8883) 암호화 + HMAC-SHA256 + `(boot, seq)` 디스크 영속 카운터 + `ts` 신선도 검사 + QoS 1 + 최대 `90 s` 구간 마감 대기 | `tele` `late`(30~3,600 s) 중 마감 전 도착분만 실시간 투입, 초과분은 사후 분석용 저장(`env_lost` 가능). `>3,600 s`는 `stale` 거부(규약 v1.5) |
| **MQTT 브로커 (Mosquitto)** | 무단 토픽 발행/구독, `det`의 `gt/#` 접근, 타 노드 토픽·`clientid` 사칭 | Dynamic Security ACL(기본 거부 정책, PBKDF2-HMAC-SHA512 100,000회), **계정별 고정 `clientid` 바인딩**(`gateway/broker/policy.py`, `gateway/collector/topology.py`), 토픽-`id` 일치 검사(`id_mismatch`) | 브로커 자체 침해는 TCB 가정(A2)에 따라 범위 밖. `dashboard` 계정은 `pwr`/`env`/`det` `status`와 `det/alarm`만 구독 허용(`gt/status` 제외) |
| **시간 동기화 (SNTP/chrony)** | 시각 조작으로 `ts` 신선도 검사 우회 또는 지연 재전송 허용 | 게이트웨이 로컬 chrony 서버(격리망), 미동기화 시 발행 차단(`status.sync=false`) | NTP 스푸핑은 격리망 방화벽 및 향후 NTS/인증 확장 과제 |
| **계측 채널 (`pwr`)** | 전력·외기 온도 변조, 단기·간헐·장기 전력 차단 | **가정 A1(접근 불가)** + 독립 계정/HMAC 키 + 전력 결측 이중 경계 검사(`HIDDEN_CYCLE_MIN = 5분`, `detection/engine.py`) + 두절 중 숨은 제상 제한 인정(`#190`: `art["defrost"]` 주기의 90% 경과·한 주기에 한 번·제상 길이+5분, 보고 온도가 범위 하한보다 낮을 때만 의심, 두절 인접 짧은 제상 유지) + **`power_lost`(시작 v1.3/v1.4: 연속 5분 또는 최근 30분 중 15분 이상 결측; 끝 v1.6: 5분 연속 수신·최근 30분 결측 5분 이하)** | 가정 A1이 깨지는 경우(동시 침해·장기 마비)는 6.1장 범위 밖. 전력 완전 차단 시 `T`·`P` 동시 위조 재생 공격 탐지력 저하(`#190` 기준 `20/40 → 15/40`, 두 재생 공격은 시드 40개 모두에서 입력이 같아 독립 확인이 아니며 줄어든 5회 중 4회는 옛 제상 오경보, 1회는 숨은 제상 인정으로 실제로 잃은 탐지; 공통 탐지 15회 중 1회 `1 → 39분` 지연, 중앙값 `1분` 유지; [PR #196](https://github.com/Jakpae/blood-fridge-testbed/pull/196)) 및 지연 증가(`detection/README.md`) |
| **수집기·탐지기·DB** | 재시작 직후 재전송 공격, 재시작 직후 30분 예열 공백, 늦은 발행으로 인한 `det/est` `stale` | **`collector`와 `det` 모두 마지막 `(boot, seq)`를 디스크에 영속화**(`det`: `--state-dir/last_{site}_{fridge}.json`, 1분마다 저장; `detection/service.py:125, 236-245, 376`). `det`은 `STATE_VERSION=2` 엔진 상태를 저장해 최대 30분 공백 이내 재시작 시 이어 씀. `>15 s` 지연 발행 `det/*`는 발행 시각을 `ts`로 기록(`BACKDATE_MAX_MS`, 규약 v1.5) | 프로세스 급사 시 직전 저장(기본 최대 1분 전) 이후 분은 빈 구간으로 재처리. `det` 재시작 공백 중 종료된 경보의 `end` 이벤트는 미발행 |

### 5.2 수신 측 무결성 검증 실패 코드와 공격 매핑 (`docs/interfaces.md` 6장)

| 공격 유형 (#8 실험 대상) | 예상 실패 코드 (`verdict`) | 설명 |
| --- | --- | --- |
| 비정형 JSON, `NaN`/`Infinity`, 필수 필드 누락, `tag` 필드 삭제 (`no_tag`, `bad_json`) | `malformed` | JSON 구문 또는 `body`/`tag`/`id`/`boot`/`seq`/`ts`/`v` 스키마 위반(`parse_constant` 포함) |
| 등록되지 않은 노드 ID로 메시지 주입 (`unknown_node`) | `unknown_node` | 게이트웨이 키 저장소에 존재하지 않는 `id` |
| `env` 계정·토픽으로 `pwr` 등 타 노드 ID 사칭 (`id_spoof`) | `id_mismatch` | 자기 토픽에 다른 `body.id`를 넣은 메시지는 `body.id`와 MQTT 토픽의 `{site}/{fridge}/{node}` 불일치로 `id_mismatch`가 차단. 다른 노드의 토픽에 쓰는 것은 브로커 ACL이 막는다. *(고정 `clientid` 바인딩은 연결 ID 도용을 막는 별도 대책이다.)* |
| 빈 서명, 위조 서명, 비ASCII 태그 주입 (`no_signature`, `forged_signature`, `non_ascii_tag`) | `auth_fail` | `tag.isascii()` 검사 및 상수 시간 HMAC-SHA256 검증 실패 |
| 캡처 메시지 재전송, `boot` 또는 `seq` 되감기 (`replay`, `boot_rewind`) | `replay` | `(boot, seq)`가 디스크에 저장된 마지막 수신값 이하(`collector`·`det` 모두 `ok`와 `late`에서 갱신) |
| 30초~3,600초 지연 `tele`(v1.2·v1.5; 대조군 `late_control`) / 30초~24시간 지연 `det/alarm`(v1.7) | `late` (수락·저장) | `tele`: `30 s < now - ts <= 3,600 s`, `det/alarm`: `30 s < now - ts <= 86,400 s`. 거부가 아니라 지연 수용으로 InfluxDB에 `late=true` 필드와 함께 저장. **규약 v1.5**: `tele`는 자기 1분 구간이 닫히기 전(양 노드 완료 시 즉시 / 최대 90 s 대기)에 도착하면 실시간 탐지 모델에도 `ok`와 동일하게 투입하고, 마감 이후 도착분만 실시간에서 제외(사후 분석용) |
| 만료 시각 주입·지연 재전송 (`stale_replay`, `past_stale`; `tele` 3,600초 초과 / `det/alarm` 24시간 초과 / `det/est` 30초 초과) | `stale` | `tele`: `now - ts > 3,600 s`, `det/alarm`: `now - ts > 86,400 s`(24시간, v1.7), `det/est`: `now - ts > 30 s` *(단, 15 s 초과 지연 발행된 `det/*`는 발행 시각을 `ts`로 기록해 `det/est` `stale` 회피; `bin_ts`로 구간 식별)* |
| 미래 시각을 넣어 신선도 우회 시도 (`future_ts`) | `future` | `ts - now > 5 s` |
| **`env` 노드 장악 후 정상 서명된 거짓 온도 발행** | **`ok` (통과 → 탐지기 `det`에서 포착)** | 암호학적 검증은 통과하나 제2 방어선(물리 모델 CUSUM)이 탐지 |

> **`det/alarm` `late` 수용의 새 위험 (v1.7)**: 공격자가 가로채 전달하지 않은 경보를 24시간 안에 처음 전달하면 받아들인다. `late=true` 필드와 원래 `ts`로 늦게 온 경보임을 구별할 수 있고, 이미 받은 경보의 재전송은 `replay`로 거부된다.

---

## 6. 범위 밖 항목 (Out of Scope)

아래 시나리오는 본 연구의 방어 범위 밖으로 명시하며, 일부는 향후 연구 과제로 분류한다.

### 6.1 핵심 가정 A1("계측 채널(전력)은 공격자가 접근할 수 없다")이 깨지는 경우
본 시스템의 물리 기반 탐지와 온도 복원은 **공격자가 전력 계측 채널(`pwr`)을 조작할 수 없다**는 가정 A1에 결정적으로 의존한다. 따라서 다음처럼 A1이 깨지는 상황은 본 연구의 방어 범위 밖이다.

1. **`pwr` 노드·키·통신 경로 침해 (동시 위조 공격)**:
   공격자가 `pwr` 노드의 펌웨어나 `BFT_KEY_*_PWR` 키를 탈취하거나 계측 채널 통신에 침입하여, 냉장고 제어기를 조작(예: 히터 강제 가동)함과 동시에 `pwr/tele`의 전력(`W`)과 외기 온도(`Ta`)까지 정상 냉각 패턴처럼 거짓 서명해 전송하는 경우. 이 경우 전력·압력·온도 세 채널이 모두 공격자 시나리오에 맞춰 일치하므로 물리 모델 기반 탐지기는 공격을 탐지할 수 없다.
2. **전원선 물리 변조 및 더미 부하(Dummy Load) 주입**:
   공격자가 냉장고에 물리적으로 접근해 AC 전원선의 비접촉 CT/전력 계측 모듈(PZEM-004T)을 탈거·우회하거나, 계측 지점 하류에 외부 가변 부하를 병렬 연결해 실제 압축기·히터 소비 전력 파형을 은폐·위장하는 경우.
3. **계측 채널의 장기 완전 차단 (지속적 DoS / 물리 단선)**:
   공격자가 제어기·`env` 조작과 동시에 `pwr` 채널을 장시간(수십 분 이상) 물리적으로 단선하거나 무선 재밍으로 완전 마비시키는 경우. 단기·간헐 결측은 `detection/engine.py`의 이중 경계 검사(`HIDDEN_CYCLE_MIN = 5분`), 두절 중 숨은 제상 제한 인정(`#190`: 주기 90%·한 주기에 한 번·제상 길이+5분, 보고 온도가 범위 하한보다 낮을 때만 의심), 그리고 `power_lost` 경보(연속 5분 또는 최근 30분 중 15분 이상 결측 시작 v1.3/v1.4; 5분 연속 수신 및 최근 30분 결측 5분 이하 종료 v1.6)로 완화·감지하지만, 공격 전 구간에 걸친 `pwr` 완전 두절은 물리 역산 근거 자체가 사라지므로 탐지 자체가 제한된다(`env` 측 `>90 s` 장기 지연·두절 역시 `env_lost` 경보로 별도 알림, 시작 v1.5·끝 v1.6).
4. **MVP 논리 분리 환경에서의 공유 링크/AP 침해**:
   물리 망분리가 아직 적용되지 않은 MVP 구성에서 제어망과 `pwr` 노드가 동일 무선 AP를 공유하는 동안, 공격자가 AP 자체를 장악하거나 무선 대역 전체를 마비시켜 `pwr` 가용성을 훼손하는 경우. (실운영 배치에서는 `pwr` 채널의 물리적·이종 매체 분리가 필수 전제다.)

### 6.2 기타 범위 밖 항목
1. **게이트웨이(TCB) 및 브로커·NTP 서버 장악 (A2 위반)**:
   공격자가 게이트웨이 호스트, Mosquitto 브로커, 수집기, 탐지 엔진, 또는 chrony NTP 서버의 루트 권한을 획득해 `verdict` 로그나 탐지 경보를 직접 삭제·변조하는 경우.
2. **학습·보정 기간 데이터 오염 (A3 위반)**:
   초기 보정 구간(`calibrate`) 동안 공격자가 이미 설비나 센서를 조작해 잘못된 열모델 계수($a, b, h$)와 비정상적으로 큰 탐지 임계값(`thr`)을 학습시키는 포이즈닝 공격.
3. **전력으로 관측 불가능한 물리적 열 유입 및 외부 물리 방해**:
   - 냉장고 문을 물리적으로 강제 개방하거나 틈을 고정해 고내 온도를 올리면서 `env` 온도를 조작하는 공격(문 열림으로 유입되는 열은 소비 전력 변화로 나타나지 않는다; `README.md` 한계 참조).
   - 외부 열풍기·히터 등으로 냉장고 외벽이나 내부를 직접 가열하는 물리 공격.
4. **기계적 고장(Fault)과 사이버 공격(Attack)의 정밀 구분**:
   냉매 누설, 도어 개스킷 파손, 응축기 막힘, 압축기 효율 저하 등 비악의적 설비 고장은 열모델 잔차를 유발할 수 있으나, 현재 시스템은 이를 위변조 공격과 자동 분리하지 않는다.
5. **인버터(가변속) 압축기 및 펠티어 방식 냉장고 (A4 위반)**:
   연속 가변 출력으로 동작하는 인버터 냉장고는 현 3-상태 GMM(대기/냉각/제상)과 이진 제어 변수($u_k \in \{0,1\}$) 모델에 직접 맞지 않으며(`detection/README.md`, PR #16 리뷰), 펠티어 방식은 압축기·증발기 압력/배관 온도 구조가 없어 제외한다.
6. **과냉(1°C 미만 동결) 은폐 공격**:
   현재 열모델 CUSUM(`ONE_SIDED_LOW`)은 문 열림 오경보를 피하기 위해 `보고값 < 예측`(과열 은폐) 방향만 단측 누적한다(`simulation/detect.py`). 따라서 실제 온도가 1°C 미만으로 떨어져 적혈구가 동결되는 상황을 4°C로 속이는 역방향 공격(`보고값 > 예측`)은 현재 범위 밖이며, 문 열림 접점(리드 스위치)을 신뢰 채널에 추가할 때 양측 검사로 확장할 수 있다.
7. **실제 의료기관 혈액 보관 장비 연결 및 의료기기 인허가**:
   `AGENTS.md` 2-6 안전 원칙에 따라 실제 병원 혈액 냉장고에는 일절 연결하지 않으며, 연구실 격리망(`localhost` 또는 `10.42.0.0/24`)과 실험용 소형 냉장고·에뮬레이터에서만 검증한다.

---

## 7. 요약: 방어 계층별 책임 분담

| 공격 시나리오 | 제1 방어선 (TLS + HMAC + ACL + `(boot,seq,ts)`) | 제2 방어선 (전력 열모델 + 가상 센서 + CUSUM) | 범위 내 여부 |
| --- | :---: | :---: | :---: |
| 네트워크 도청·MITM·위조 주입·재전송·지연 주입 | **차단 (`verdict`)** | 보조 | 범위 내 (#8 검증) |
| `env` 단독 센서 위조 (`offset`, `spike`, `drift`) | 통과 (`ok`) | **탐지 + 원인 `T` + 가상 센서 복원(`virtual`)** | 범위 내 |
| 설비 조작 없는 `T`·`P` 일관 위조 (`multi`) | 통과 (`ok`) | **탐지 + 원인 `T+P` + 전력 열모델 복원(`thermal`)** | 범위 내 |
| 제어기 조작 + `T`,`P` 일관 위장 (`defrost_replay`, `compoff_replay`, `defrost_freeze`) | 통과 (`ok`) | **탐지 + 원인 `T+P` + 전력 열모델 복원(`thermal`)** | 범위 내 |
| 제어망 패킷 손실·지연(0~20%) 중 공격 발생 | `tele` 30~3,600 s·`det/alarm` 30 s~24시간(v1.7) 지연 시 `late` 수락·저장, 초과 시 `stale` 거부(`det/est`는 `>30 s` `stale`, `>15 s` 지연 발행 시 발행 시각 `ts`) | **마감 전 `late` 사용(최대 90 s 대기) + 결측 내성 CUSUM(이중 경계) + `power_lost`/`env_lost` 별도 경보** | 범위 내 (#8 검증) |
| `pwr` 계측 채널 동시 침해 / 전원선 더미 부하 / `pwr` 장기 차단 (A1 위반) | — | 우회·무력화 가능 | **범위 밖 (6.1장)** |
| 문 강제 개방, 냉매 누설, 인버터 냉장고, 1°C 미만 과냉 은폐 | — | 미대응 / 한계 | **범위 밖 (6.2장)** |
