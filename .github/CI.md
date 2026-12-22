# CI 안내

`.github/workflows/ci.yml`은 PR과 `main`에서 돌아간다. PR에서는 필요한 시험만 돌린다(#10).

- **PR:** 새 커밋을 올리면 앞 실행을 취소한다. 바뀐 폴더와 그 폴더의 코드를 쓰는 폴더만 시험한다. 문서(`*.md`)만 바뀌면 `check`만 돈다. 범위는 `.github/scripts/ci_scope.py`가 정한다. 폴더 사이에 새 의존이 생기면 그 파일의 표에 더한다.
- **`main`:** merge하면 모든 폴더를 시험한다. 여러 PR이 합쳐진 상태를 여기서 확인한다(#104). 연달아 merge하면 GitHub가 대기 중인 중간 실행을 건너뛰고 마지막 상태를 시험한다.
- **수동 전체 실행:** Actions → CI → Run workflow, 또는 `gh workflow run ci.yml --ref main`. 바뀐 폴더와 관계없이 모든 작업을 돌린다. `ci.yml`이나 `ci_scope.py`를 바꾼 PR도 자동으로는 시험이 돌지 않으므로, 필요하면 그 브랜치로 수동 실행한다.
- `network/experiments/tests`는 CI에서 돌지 않는다. 고친 사람이 로컬에서 돌린다.

| 작업 | 언제 | 내용 |
|---|---|---|
| `python (폴더)` | 그 폴더나, 그 폴더가 가져다 쓰는 코드가 바뀌었을 때 | 폴더마다 `requirements.txt`를 설치하고 `ruff`(문법 오류와 정의되지 않은 이름만)와 `pytest <폴더>/tests`를 돌린다. Mosquitto를 설치해서 통합 테스트도 돌린다 (`MOSQUITTO_BIN`). `requirements.txt`나 `tests/`가 없는 폴더는 건너뛴다 |
| `firmware` | `firmware/`가 바뀌었을 때 | 호스트 테스트(`firmware/tests/host.cpp`, mbedTLS로 빌드해 실행)와 `firmware/*/platformio.ini`마다 정의된 모든 `[env:*]`의 `pio run`(tls, sht31 등 선택 빌드 포함). `secrets.h`가 없으면 `secrets.example.h`를 복사해서 빌드한다 |
| `compose` | `gateway/`가 바뀌었을 때 | `docker compose config -q`. `.env.example`의 빈 값은 임시 값으로 채운다. `compose.yaml` + `compose.tls.yaml` 조합은 브로커가 8883만 여는지도 확인한다 |
| `check` | 항상 (`AGENTS.md` 규칙 검사는 PR만) | 돌릴 범위를 정하고, gitleaks로 비밀정보를 찾고, `AGENTS.md` 규칙을 검사한다. 브랜치 접두사(`claude/`, `gpt/`, `gemini/`)와 수정한 폴더가 `AGENTS.md` 3장과 맞지 않으면 **경고**를 남긴다. `docs/interfaces.md`나 `AGENTS.md`를 바꾸면서 `interface-change` 라벨이 없으면 **실패**한다. 라벨을 나중에 붙였으면 실패한 작업만 다시 실행한다. `check`가 실패하면 나머지 시험은 돌지 않는다 |

## CODEOWNERS를 쓰지 않는 이유

이 저장소는 모든 에이전트가 같은 GitHub 계정(`Jakpae`)으로 PR을 연다. GitHub에서는 자기 PR을 스스로 승인할 수 없으므로, CODEOWNERS 승인을 필수로 걸면 **모든 PR이 merge될 수 없게 된다**.
그래서 규약 파일 보호는 `check` 작업의 라벨 검사로 대신한다. 라벨은 레포 소유자가 확인하고 붙인다.

## 브랜치 보호 설정 (레포 소유자가 직접)

GitHub → Settings → Branches → Add branch ruleset에서 `main`을 대상으로:

- [x] Require a pull request before merging. **Required approvals는 0**으로 둔다 (위 이유)
- [x] Require status checks to pass → `check`를 필수로 지정한다
  - `python`, `firmware`, `compose`는 바뀐 폴더에 따라 건너뛰기도 하므로 필수로 지정하지 않는다
  - 그 대신 merge하기 전에 결과를 직접 확인한다
- [x] Block force pushes

> 이 저장소는 2026-12-22부터 공개(Public)라 표준 러너의 GitHub Actions 사용 시간이 무료다. 비공개로 되돌리면 월 한도가 다시 생기고, 작업마다 분 단위로 올림해 더해진다.
