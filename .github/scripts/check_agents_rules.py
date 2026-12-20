"""AGENTS.md 규칙 검사 (CI 전용).

1) 담당 폴더 (AGENTS.md 3장): 브랜치 접두사(claude/, gpt/, gemini/)로 에이전트를 알아내고,
   담당이 아닌 경로를 수정했으면 경고(::warning)를 남긴다. 실패시키지는 않는다.
2) 규약 파일: docs/interfaces.md 또는 AGENTS.md를 바꾼 PR에 `interface-change` 라벨이 없으면 실패한다.
3) simulation/ 변경: 기준선이므로 경고를 남긴다.
"""
import os
import subprocess
import sys

OWN = {
    "claude": ["docs/interfaces.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md", ".github/", "emulator/", "detection/",
               "docs/agent-assignments.md", "README.md", "network/attacks/", "network/impair/",
               "network/README.md"],   # network/README.md는 GPT와 함께 쓰는 파일, 자기 절만 고친다
    "gpt": ["firmware/", "gateway/", "network/"],    # network/attacks/, network/impair/는 제외 (EXCLUDE)
    "gemini": ["hardware/", "dashboard/", "docs/research/"],
}
# 상위 폴더 담당이지만 일부 하위 폴더는 다른 에이전트가 맡는 경우 (#32: network/attacks·impair는 Claude)
EXCLUDE = {"gpt": ["network/attacks/", "network/impair/"]}
SHARED = [".gitignore"]           # 여러 에이전트가 한 줄씩 추가할 수 있는 파일
PROTECTED = ["docs/interfaces.md", "AGENTS.md"]


def changed_files():
    out = subprocess.run(["git", "diff", "--name-only", f"{os.environ['BASE']}...{os.environ['HEAD']}"],
                         capture_output=True, text=True, check=True).stdout
    return [f for f in out.splitlines() if f]


def owned(path, prefixes):
    return any(path == p or (p.endswith("/") and path.startswith(p)) for p in prefixes)


def main():
    files = changed_files()
    branch = os.environ.get("BRANCH", "")
    agent = branch.split("/", 1)[0] if "/" in branch else None
    labels = set(filter(None, os.environ.get("LABELS", "").split(",")))
    print(f"브랜치 {branch} → 에이전트 {agent or '(사람)'}; 변경 파일 {len(files)}개; 라벨 {sorted(labels)}")

    if agent in OWN:
        for f in files:
            if owned(f, EXCLUDE.get(agent, [])) or not owned(f, OWN[agent] + SHARED):
                print(f"::warning file={f}::{agent} 담당 폴더가 아닌 파일을 수정함 (AGENTS.md 3장)")
    for f in files:
        if f.startswith("simulation/"):
            print(f"::warning file={f}::simulation/은 기준선이라 수정하지 않는다 (AGENTS.md 2-5)")

    touched = [f for f in files if f in PROTECTED]
    if touched and "interface-change" not in labels:
        for f in touched:
            print(f"::error file={f}::{f} 변경에는 `interface-change` 라벨과 레포 소유자 승인이 필요함 (AGENTS.md 2-1)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
