import os
import re

from dotenv import load_dotenv

load_dotenv()
SITE = os.getenv("SITE", "lab01")
FRIDGE = os.getenv("FRIDGE", "fr01")
if not re.fullmatch(r"[A-Za-z0-9_-]+", SITE) or not re.fullmatch(r"fr[0-9]+", FRIDGE):
    raise ValueError("SITE/FRIDGE 설정 확인")
ROOT = f"{SITE}/{FRIDGE}"
HOST = os.getenv("MQTT_HOST", "127.0.0.1")
DB = os.getenv("INFLUX_URL", "http://127.0.0.1:8086")


def key(node):
    name = "BFT_KEY_" + node.upper().replace("/", "_")
    value = bytes.fromhex(os.environ[name])
    if len(value) != 32:
        raise ValueError(name)
    return value
