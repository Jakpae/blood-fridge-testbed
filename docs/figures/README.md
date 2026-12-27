# 혈액 냉장고 테스트베드 시스템 구성도

논문 2단 전체 폭 **175 mm**에 맞춘 그림이다. 인쇄에는 벡터 PDF를, 웹에는 SVG를 쓴다.
아래 PNG는 모두 300 dpi다. 회색조에서도 실선과 파선, 화살촉 모양으로 경로를 구분할 수 있다.

| 언어 | 벡터 | 컬러 | 흑백 인쇄 확인 |
| --- | --- | --- | --- |
| 한국어 | [PDF](system-architecture-ko.pdf) · [SVG](system-architecture-ko.svg) | [PNG](system-architecture-ko.png) | [회색조 PNG](system-architecture-ko-gray.png) |
| English | [PDF](system-architecture-en.pdf) · [SVG](system-architecture-en.svg) | [PNG](system-architecture-en.png) | [회색조 PNG](system-architecture-en-gray.png) |

## README용 개요 그림

루트 README 맨 위에 쓴다. 논문용 그림과 따로 만든 SVG이며 아래 생성기로 다시 만들지 않는다.

- 넓은 화면: [system-overview-en.svg](system-overview-en.svg)
- 좁은 화면: [system-overview-mobile-en.svg](system-overview-mobile-en.svg)

## README용 공격 예시 그래프

[attack-example-en.png](attack-example-en.png)는 가상 냉장고에 `compoff_replay` 공격을 한 번 넣고(시드 1)
`detection/`의 탐지 엔진으로 1분씩 처리한 결과다. 실물 측정값이 아니다. 저장소 루트에서 다시 만든다.
글자는 영어이고 Matplotlib 기본 글꼴을 쓰므로 글꼴을 따로 설치하지 않아도 된다.

```sh
python -m pip install -r detection/requirements.txt
python -m detection calibrate --sim 0 --out detection/artifacts/fr01.joblib
python docs/figures/src/attack-example.py --artifact detection/artifacts/fr01.joblib
```

## 편집과 재생성

[원본](src/system-architecture.py)의 `LABELS`에서 한국어와 영어 순서로 문구를 고친다.
두 판은 `Figure.draw`의 좌표를 공유한다. 구성 변경 시 [인터페이스](../interfaces.md),
[신뢰 구역](../research/threat-model.md#2-시스템-경계-및-신뢰-구역-trust-boundaries),
[게이트웨이 구성](../../gateway/compose.yaml)과 대조한다.

저장소 루트에서 Python 3.12 이상과 [Noto Sans KR](https://fonts.google.com/noto/specimen/Noto+Sans+KR)
가변 TTF를 사용한다. 생성에 사용한 글꼴은 2.04 버전이며 굵기는 450과 720이다.
기본 경로는 `C:/Windows/Fonts/NotoSansKR-VF.ttf`다. 경로가 다르면 생성 명령 끝에
`--font "/path/to/NotoSansKR-VF.ttf"`를 붙인다. PDF는 사용한 글리프를 포함하고
SVG는 글자를 경로로 변환하므로 열람할 때 글꼴을 설치할 필요가 없다.

```sh
python -m pip install -r docs/figures/requirements.txt
python docs/figures/src/system-architecture.py
python -m pytest docs/figures/tests -q
```

생성기는 각 문구를 상자 너비에 맞춘 뒤 실제 최소 글자 크기를 출력한다.
두 판 모두 `8.10 × 175 / 496.063 = 2.8575 mm`로 8 pt 기준(2.82 mm)을 넘는다.
폭을 85 mm로 축소하면 이 기준을 충족하지 못한다. 테스트는 PDF의 글꼴 포함 여부와 글자 크기,
SVG의 경로 변환, PNG의 해상도와 회색조를 검사한다. Poppler로도 두 글꼴의 `emb`가 `yes`인지 확인할 수 있다.

```sh
pdffonts docs/figures/system-architecture-ko.pdf
pdffonts docs/figures/system-architecture-en.pdf
```

## 한국어 캡션 초안

혈액 냉장고의 제어망, 대역 외 전력 계측 채널, 게이트웨이의 신뢰 경계와 데이터 흐름.
공격자는 제어망 통신(계층 1) 또는 제어기와 센서(계층 2)를 장악할 수 있지만,
변류기(CT)로 전력을 측정하는 채널에는 접근할 수 없다고 가정한다(A1).
테스트베드에서는 노드별 계정과 키로 채널을 논리적으로 분리한다.
게이트웨이의 신뢰 컴퓨팅 기반(TCB)에서 브로커는 접근 제어 목록(ACL)을 적용한다.
탐지기는 가우시안 혼합 모형(GMM)으로 전력 상태를 분류하고 열모델과 누적합(CUSUM)으로
온도 이상을 탐지한다. 채운 화살촉의 실선과 파선은 각각 서명한 메시지와 서명하지 않은 메시지이며,
열린 화살촉은 물리적 영향 또는 저장·조회 경로다.

## English caption

Trust boundaries and data flows in the blood refrigerator testbed. An adversary may control
network traffic (Layer 1) or the controller and sensors (Layer 2). Assumption A1 excludes access
to the out-of-band power channel measured with a current transformer (CT). Per-node accounts
and keys provide logical separation in the testbed. Within the gateway's trusted computing
base (TCB), the broker enforces access control lists (ACLs). The detector classifies power
states with a Gaussian mixture model (GMM) and uses a thermal model and a cumulative sum
(CUSUM) statistic to detect temperature anomalies. Solid and dashed lines with filled arrowheads
denote signed and unsigned messages, respectively. Open arrowheads indicate physical effects,
storage or queries.

[dashboard.png](dashboard.png)는 README의 빠른 시작 경로 2로 `offset` 공격(300분째부터 1.5 °C 낮게)을 재생하고
Grafana 화면의 위쪽을 잘라 낸 것이다(2026-12-28).
