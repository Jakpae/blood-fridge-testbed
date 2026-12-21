# CI 안내

`.github/workflows/ci.yml`은 PR과 `main` push마다 돌아간다. 바뀐 폴더에 해당하는 작업만 실행한다.

- **PR:** 새 커밋을 올리면 앞 실행을 취소한다.
- **`main`:** 커밋마다 끝까지 돌리고 취소하지 않는다. 연달아 merge해도 합쳐진 상태가 빠짐없이 검사된다(#104).
- **수동 전체 실행:** Actions → CI → Run workflow, 또는 `gh workflow run ci.yml --ref main`. 바뀐 폴더와 관계없이 모든 작업을 돌린다.

| 작업 | 언제 | 내용 |
|---|---|---|
| `python (폴더)` | `simulation/`, `emulator/`, `detection/`, `gateway/`, `network/`, `dashboard/`가 바뀌었을 때 | 폴더마다 `requirements.txt`를 설치하고 `ruff`(문법 오류와 정의되지 않은 이름만)와 `pytest <폴더>/tests`를 돌린다. Mosquitto를 설치해서 통합 테스트도 돌린다 (`MOSQUITTO_BIN`). `requirements.txt`나 `tests/`가 없는 폴더는 건너뛴다 |
| `firmware` | `firmware/`가 바뀌었을 때 | 호스트 테스트(`firmware/tests/host.cpp`, mbedTLS로 빌드해 실행)와 `firmware/*/platformio.ini`마다 정의된 모든 `[env:*]`의 `pio run`(tls, sht31 등 선택 빌드 포함). `secrets.h`가 없으면 `secrets.example.h`를 복사해서 빌드한다 |
| `compose` | `gateway/`가 바뀌었을 때 | `docker compose config -q`. `.env.example`의 빈 값은 임시 값으로 채운다. `compose.yaml` + `compose.tls.yaml` 조합은 브로커가 8883만 여는지도 확인한다 |
| `secrets` | 항상 | gitleaks로 커밋 이력 전체에서 비밀정보를 찾는다 |
| `agents-rules` | PR | 브랜치 접두사(`claude/`, `gpt/`, `gemini/`)와 수정한 폴더가 `AGENTS.md` 3장과 맞지 않으면 **경고**를 남긴다. `docs/interfaces.md`나 `AGENTS.md`를 바꾸면서 `interface-change` 라벨이 없으면 **실패**한다 |

## CODEOWNERS를 쓰지 않는 이유

이 저장소는 모든 에이전트가 같은 GitHub 계정(`Jakpae`)으로 PR을 연다. GitHub에서는 자기 PR을 스스로 승인할 수 없으므로, CODEOWNERS 승인을 필수로 걸면 **모든 PR이 merge될 수 없게 된다**.
그래서 규약 파일 보호는 `agents-rules` 작업의 라벨 검사로 대신한다. 라벨은 레포 소유자가 확인하고 붙인다.

## 브랜치 보호 설정 (레포 소유자가 직접)

GitHub → Settings → Branches → Add branch ruleset에서 `main`을 대상으로:

- [x] Require a pull request before merging. **Required approvals는 0**으로 둔다 (위 이유)
- [x] Require status checks to pass → `secrets`, `agents-rules`를 필수로 지정한다
  - `python`, `firmware`, `compose`는 바뀐 폴더에 따라 건너뛰기도 하므로 필수로 지정하지 않는다
  - 그 대신 merge하기 전에 결과를 직접 확인한다
- [x] Block force pushes

> 비공개(Private) 저장소는 GitHub Actions 무료 사용 시간이 월 2,000분이다. 작업마다 분 단위로 올림해 더해진다. `main`도 커밋마다 돌리므로 여러 PR을 연달아 merge하면 그만큼 더 쓴다. 사용량은 Settings → Billing에서 확인한다.
