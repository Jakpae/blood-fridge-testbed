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


def collector_topics(site, fridges):
    paths = ("pwr/tele", "env/tele", "gt/tele", "det/est", "det/alarm")
    return [f"bft/v1/{site}/{f}/{path}" for f in fridges for path in paths]
