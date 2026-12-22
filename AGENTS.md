# AGENTS.md: 모든 AI 에이전트 공통 작업 규칙

이 저장소에서는 여러 AI 에이전트(Claude, GPT, Gemini)가 나눠서 일한다. 일은 리드(Claude)가 ORCA 오케스트레이션으로 넘긴다(7장). 결정과 결과는 **이 파일과 GitHub 이슈·PR에 남긴다.** 작업을 시작하기 전에 반드시 끝까지 읽는다.

## 1. 프로젝트 한 줄 요약

혈액 냉장고 표시 온도가 조작돼도, **분리된 채널로 계측한 전력**과 열모델로 실제 온도를 역산해서 위변조를 탐지하고 복원한다. 아이디어톤 시뮬레이션(`simulation/`)을 **실물 테스트베드와 네트워크 연구**로 확장하는 것이 이 저장소의 목표다. 자세한 내용은 `README.md`를 본다.

## 2. 반드시 지킬 것

1. **인터페이스 규약 `docs/interfaces.md`가 최우선이다.** 토픽, 메시지 형식, 단위, 서명 방식을 임의로 바꾸지 않는다. 바꿔야 한다면 코드는 고치지 말고, `interface-change` 라벨을 단 별도 PR이나 이슈 댓글로 제안한다.
2. **자기 담당 폴더만 수정한다** (3장 표). 다른 폴더를 고쳐야 하면 이슈에 댓글로 요청한다. 예외는 자기 이슈에 꼭 필요한 문서(`docs/` 아래 자기 주제 파일)뿐이다.
3. **이슈 하나에 브랜치 하나, PR 하나.**
   - 브랜치 이름: `<agent>/<이슈번호>-<짧은-설명>` (예: `gpt/4-esp32-power-node`, `gemini/2-bom`, `claude/6-stream-detector`)
   - PR 본문에 `Closes #<번호>`를 쓴다.
   - **`main`에 직접 push하지 않는다. merge는 사람이 한다.**
4. **비밀정보를 커밋하지 않는다.** HMAC 키, Wi-Fi 비밀번호, 인증서 개인키는 `secrets.h` 또는 `.env`에 두고, `secrets.example.h`나 `.env.example`만 커밋한다.
5. **`simulation/`은 기준선이다. 수정하지 않는다.** 가져다 쓸 때는 `detection/`이나 다른 폴더로 복사·포팅하고, 원본 파일 위치를 주석에 남긴다.
6. **안전**
   - 실제 혈액 보관 장비에 연결하는 코드나 설정을 만들지 않는다.
   - 공격 도구(`network/attacks/`)는 기본 대상을 `localhost` 또는 격리망 주소(`10.42.0.0/24`)로 두고, 그 밖의 대상은 거부하는 안전장치를 넣는다.
   - AC 220V 배선은 문서로만 다룬다. 회로 제작은 사람이 직접 한다.
7. **사실 확인**
   - 논문, 표준, 데이터시트, 가격을 인용할 때는 반드시 링크(DOI나 URL)를 함께 적는다. 확인하지 못한 내용은 `(미확인)`으로 표시한다.
   - 없는 논문이나 부품 번호를 만들어내지 않는다.

## 3. 담당 폴더

| 폴더 | 담당 | 비고 |
|---|---|---|
| `docs/interfaces.md`, `AGENTS.md`, `.github/` | **Claude** (리드) | 변경은 사람의 승인을 받는다 |
| `emulator/` | **Claude** | 가상 노드 |
| `detection/` | **Claude** | 실시간 탐지 엔진 |
| `firmware/` | **GPT** | ESP32 (PlatformIO). 코드 작성만 맡는다 |
| `gateway/` | **GPT** | 브로커, 수집기, DB, NTP, docker-compose. 코드 작성만 맡는다 |
| `network/` | **Claude** | 공격·손상 주입, 성능 측정, 실험 실행기. 실험을 돌리고 채점하는 일도 맡는다 (2026-12-22에 GPT에서 넘겨받음) |
| `hardware/` | **Gemini** | BOM, 핀맵, 배선도, 안전 수칙 |
| `dashboard/` | **Gemini** | 대시보드와 알림 |
| `docs/research/` | **Gemini** | 선행연구, 실험 설계, 논문 초안 |
| `data/` | 사람 | 실측 데이터 (원본은 git 밖에 둔다) |
| `simulation/` | 아무도 수정하지 않음 | 기준선 |

담당 배정과 작업 순서는 `docs/agent-assignments.md`에 있다.

## 4. 코드 규칙

- **언어**
  - 문서, 주석, 커밋 메시지는 한국어로 쓴다.
  - 식별자(변수, 함수, 파일 이름)는 영어로 쓴다.
- **Python**
  - 3.12 이상을 쓴다.
  - 폴더마다 `requirements.txt`를 둔다.
  - 테스트는 `pytest`로 작성하고 `tests/`에 둔다.
- **펌웨어:** PlatformIO(Arduino framework, ESP32)를 쓴다. `pio run`으로 빌드되어야 한다.
- **설정:** 하드코딩하지 않고 설정 파일이나 환경변수로 받는다. 기본값은 `docs/interfaces.md` 8장을 따른다.
- **README:** 폴더마다 `README.md`를 두고 무엇인지, 어떻게 실행하는지, 어떻게 테스트하는지를 적는다.
- **하드웨어가 없어도 실행할 수 있어야 한다.** 에뮬레이터(`emulator/`)나 mock으로 테스트할 수 있게 만든다.

## 5. PR 체크리스트

- [ ] `docs/interfaces.md`를 어기지 않았다 (어겼다면 이유와 함께 별도로 제안했다)
- [ ] 담당 폴더만 수정했다
- [ ] 테스트나 빌드가 로컬에서 통과한다 (어떤 명령을 돌렸는지 PR에 적는다)
- [ ] 비밀정보가 없다
- [ ] 폴더 README를 갱신했다
- [ ] 하지 못한 일과 알려진 한계를 PR 본문에 적었다

## 6. 막혔을 때

추측해서 진행하지 않는다. ORCA 작업자는 리드에게 질문하고(7장), 그 밖에는 해당 이슈에 **질문 댓글**을 남긴다. 그리고 확실한 부분까지만 PR로 올린다(Draft PR도 괜찮다).

## 7. 오케스트레이션 (ORCA)

리드(Claude)는 GPT·Gemini에게 일을 넘길 때 ORCA 오케스트레이션 CLI를 쓴다. 사람이 직접 전달하지 않는다. (레포 소유자 결정, 2026-12-22)

### 넘기는 순서 (리드)
1. `orca orchestration run-create --objective "<목표>"`
2. `orca orchestration task-create --task-title "<제목>" --spec "<명세>"`
   - 명세에는 목표, 고쳐도 되는 파일, 완료 조건, 돌릴 테스트 명령, 관련 이슈·PR 번호를 적는다.
3. `orca orchestration worker-start --task <taskId> --worktree new-child --agent <codex|antigravity> --model <모델 ID> --effort <수준>`
   - Gemini는 `--model gemini-helium --effort high`나 `medium`으로 띄운다. (레포 소유자 요청, 2026-12-22)
   - 이미 있는 PR 브랜치에서 이어 가려면 `--base-branch origin/<브랜치>`를 더한다.
4. 작업자를 띄운 뒤 턴을 끝낸다. 작업자가 보고하거나 질문하면 ORCA가 리드를 깨운다. 필요하면 `orca orchestration check --run <runId>`로 확인한다.
5. 추가 지시는 `orca orchestration send --to dispatch:<dispatchId> --type handoff --subject "<주제>" --body "<내용>"`로 보낸다. 기본값인 `status`는 작업자를 깨우지 않는다. 작업자의 질문에는 `orca orchestration reply --id <messageId> --body "<답>"`으로 답한다.
6. 끝난 작업자는 `worker-read --dispatch <dispatchId>`로 결과를 읽은 뒤 `worker-release --dispatch <dispatchId>`한다.

### 작업자 규칙 (GPT·Gemini)
- 명세에 없는 파일은 고치지 않는다. 범위가 애매하면 추측하지 말고 리드에게 질문한다.
- 끝나면 `worker_done`에 `--outcome succeeded|failed`와 한두 줄 요약, PR 번호를 남긴다.
- 실행 중인 실험 컨테이너(`bft-claude-*`)와 Docker는 건드리지 않는다.
- `main`에 직접 push하지 않고 merge하지 않는다.

### 교차 리뷰
- Claude의 PR은 Gemini(`antigravity`)가, GPT·Gemini의 PR은 Claude가 리뷰한다. GPT에게는 리뷰를 맡기지 않는다.

### GPT 사용량 아끼기
- `codex` 작업자에게는 코드 작성만 맡기고, 명세를 구체적으로 써서 왕복을 줄인다.
- 빌드 확인과 반복 테스트는 Claude가 직접 돌린다. GPT가 돌려야 하면 가벼운 모델(`--model <Luna 모델 ID>`)로 띄운다.
- 무거운 모델도 `--model <모델 ID> --effort low`로 시작하고, 막힐 때만 올린다. `--effort`는 `--model`과 함께 써야 한다.
- 로그는 전부 넘기지 않고 실패한 부분만 요약해서 넘긴다.
