"""바뀐 파일을 보고 PR에서 돌릴 작업을 정한다 (필요한 시험만 돌려 결과를 빨리 본다, #10).

- 문서(*.md)만 바뀌면 시험을 돌리지 않는다.
- 바뀐 폴더와, 그 폴더의 코드를 가져다 쓰는 폴더만 시험한다.
- main push와 수동 실행(workflow_dispatch)은 모두 돌린다. 바뀐 파일을 알아내지 못해도 모두 돌린다.
"""
import json
import os
import subprocess

# 앞의 경로가 바뀌면 뒤 폴더의 시험을 돌린다. 새 의존이 생기면 여기에 더한다.
USED_BY = {
    "simulation/": ["emulator", "detection", "network"],
    "emulator/": ["emulator", "detection", "network"],
    "detection/": ["detection", "network"],
    "gateway/": ["gateway"],
    "gateway/collector/": ["detection", "network", "dashboard"],    # integrity.py(셋 다)와 topology.py(network)를 쓴다
    "network/": ["network", "gateway"],                # gateway 시험이 network observe로 인증과 ACL을 확인한다
    "dashboard/": ["dashboard"],
}
ALL = ["emulator", "detection", "gateway", "network", "dashboard"]


def scope(files):
    """files가 None이면 모두 돌린다."""
    if files is None:
        return {"dirs": ALL, "firmware": True, "gateway": True}
    code = [f for f in files if not f.endswith(".md")]
    dirs = {d for f in code for prefix, users in USED_BY.items() if f.startswith(prefix) for d in users}
    return {"dirs": [d for d in ALL if d in dirs], "firmware": any(f.startswith("firmware/") for f in code),
            "gateway": any(f.startswith("gateway/") for f in code)}


def changed_files():
    if os.environ.get("EVENT") != "pull_request":
        return None
    try:
        out = subprocess.run(["git", "diff", "--no-renames", "--name-only", f"{os.environ['BASE']}...{os.environ['HEAD']}"],
                             capture_output=True, text=True, check=True).stdout
    except (KeyError, subprocess.CalledProcessError):
        return None
    return [f for f in out.splitlines() if f]


if __name__ == "__main__":
    lines = [f"{k}={json.dumps(v)}" for k, v in scope(changed_files()).items()]
    print("\n".join(lines))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
