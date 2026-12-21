"""브로커와 수집기가 공유하는 사이트·냉장고 설정."""
import os
import re


def topology():
    site = os.getenv("SITE", "lab01")
    fridges = [s.strip() for s in os.getenv("FRIDGES", "fr01").split(",")]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", site):
        raise ValueError("SITE")
    if len(set(fridges)) != len(fridges) or not all(re.fullmatch(r"fr[0-9]+", f) for f in fridges):
        raise ValueError("FRIDGES")
    return site, fridges


def client_id(site, account):
    """브로커 계정별 고정 ID를 펌웨어·탐지기·대시보드와 맞춘다."""
    if account in ("collector", "dashboard", "eval"):
        return {"collector": "gateway", "dashboard": "bft-dashboard-bridge", "eval": "eval"}[account]
    fridge, node = account.split("-")
    if node == "det":
        return f"det-{site}-{fridge}"
    prefix = "emu-" if node == "gt" else ""
    return f"{prefix}{site}-{account}"


def collector_topics(site, fridges):
    paths = ("pwr/tele", "env/tele", "gt/tele", "det/est", "det/alarm")
    return [f"bft/v1/{site}/{f}/{path}" for f in fridges for path in paths]
