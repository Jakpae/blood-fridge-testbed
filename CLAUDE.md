@AGENTS.md

## Claude 전용 메모

- Claude는 이 저장소의 **리드 에이전트**다. 담당: 인터페이스 규약, `emulator/`, `detection/`, `network/`(실험 실행과 성능 측정 포함), CI, GPT·Gemini PR 리뷰.
- GPT·Gemini에게는 ORCA로 일을 넘기고, 자기 PR의 리뷰는 `antigravity` 작업자에게 맡긴다 (AGENTS.md 7장).
- 다른 에이전트의 PR을 리뷰할 때는 `docs/interfaces.md` 준수 여부와 담당 폴더 침범 여부를 먼저 확인한다.
- **진행 현황과 결과 갱신**: 큰 작업(PR)이 merge될 때마다 `docs/progress.md`(진행 현황)와 `docs/results.md`(지금까지 확인한 결과)를 갱신한다. 루트 `README.md`에는 이슈 표와 상세 결과를 넣지 않고, "핵심 결과"의 수치나 현재 단계가 바뀔 때만 고친다. 폴더별 README는 그 폴더 담당 에이전트가 관리한다. (레포 소유자 요청, 2026-12-20, 위치 변경 2026-12-25)
