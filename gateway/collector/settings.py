import os

from dotenv import load_dotenv

from .topology import topology

load_dotenv()
SITE, FRIDGES = topology()
HOST = os.getenv("MQTT_HOST", "127.0.0.1")
MQTT_CA = os.getenv("MQTT_CA")
MQTT_PORT = 8883 if MQTT_CA else 1883
DB = os.getenv("INFLUX_URL", "http://127.0.0.1:8086")


def key(node):
    name = "BFT_KEY_" + node.upper().replace("/", "_")
    value = bytes.fromhex(os.environ[name])
    if len(value) != 32:
        raise ValueError(name)
    return value
