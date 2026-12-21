"""대시보드 브리지 설정 (환경변수 기반, 하드코딩 금지)."""
from dataclasses import dataclass, field
import os
import re


# 대시보드에서 감시하는 노드 목록. 정답(gt)은 절대 포함하지 않는다.
ALLOWED_STATUS_NODES = ("pwr", "env", "det")


@dataclass(frozen=True)
class DashboardConfig:
    site: str = "lab01"
    fridges: tuple[str, ...] = ("fr01",)
    topic_prefix: str = "bft/v1"
    mqtt_host: str = "127.0.0.1"
    mqtt_port: int = 1883
    mqtt_username: str = "dashboard"
    mqtt_password: str = ""
    mqtt_tls: bool = False
    mqtt_cafile: str = ""
    verdict_db_path: str = "/state/gateway.db"
    metrics_host: str = "0.0.0.0"
    metrics_port: int = 9108
    det_verifiers: dict[str, bytes] = field(default_factory=dict)
    allow_unsigned_alarms: bool = False
    alarm_max_age_ms: int = 300_000
    alarm_coalesce_s: float = 600.0
    alarm_state_path: str = ""
    alarm_queue_path: str = ""
    alarm_retry_base_s: float = 10.0
    alarm_retry_max_s: float = 600.0
    alarm_queue_max_age_s: float = 86_400.0
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    alert_email_from: str = ""
    alert_email_to: str = ""

    def status_topics(self) -> list[str]:
        return [
            f"{self.topic_prefix}/{self.site}/{fridge}/{node}/status"
            for fridge in self.fridges
            for node in ALLOWED_STATUS_NODES
        ]

    def alarm_topics(self) -> list[str]:
        return [
            f"{self.topic_prefix}/{self.site}/{fridge}/det/alarm"
            for fridge in self.fridges
        ]


def load_config(env: dict[str, str] | None = None) -> DashboardConfig:
    src = os.environ if env is None else env
    site = src.get("SITE", "lab01").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", site):
        raise ValueError(f"잘못된 SITE 값: {site!r}")

    raw_fridges = [s.strip() for s in src.get("FRIDGES", "fr01").split(",") if s.strip()]
    if not raw_fridges or not all(re.fullmatch(r"fr[0-9]+", f) for f in raw_fridges):
        raise ValueError(f"잘못된 FRIDGES 값: {raw_fridges!r}")

    det_verifiers: dict[str, bytes] = {}
    for fridge in raw_fridges:
        env_name = f"BFT_KEY_{site.upper()}_{fridge.upper()}_DET"
        hex_val = src.get(env_name, "").strip()
        if hex_val:
            det_verifiers[f"{site}/{fridge}/det"] = bytes.fromhex(hex_val)

    mqtt_pass = src.get("MQTT_DASHBOARD", "") or src.get("MQTT_PASSWORD", "")
    mqtt_user = src.get("MQTT_USERNAME", "dashboard").strip() if mqtt_pass else src.get("MQTT_USERNAME", "").strip()

    return DashboardConfig(
        site=site,
        fridges=tuple(raw_fridges),
        topic_prefix=src.get("TOPIC_PREFIX", "bft/v1").strip().rstrip("/"),
        mqtt_host=src.get("MQTT_HOST", "127.0.0.1").strip(),
        mqtt_port=int(src.get("MQTT_PORT", "1883")),
        mqtt_username=mqtt_user,
        mqtt_password=mqtt_pass,
        mqtt_tls=src.get("MQTT_TLS", "0").strip().lower() in ("1", "true", "yes"),
        mqtt_cafile=src.get("MQTT_CAFILE", "").strip(),
        verdict_db_path=src.get("VERDICT_DB_PATH", "/state/gateway.db").strip(),
        metrics_host=src.get("METRICS_HOST", "0.0.0.0").strip(),
        metrics_port=int(src.get("METRICS_PORT", "9108")),
        det_verifiers=det_verifiers,
        allow_unsigned_alarms=src.get("NOTIFY_ALLOW_UNSIGNED", "0").strip() == "1",
        alarm_max_age_ms=int(src.get("ALARM_MAX_AGE_MS", "300000")),
        alarm_coalesce_s=max(0.0, float(src.get("ALARM_COALESCE_S", "600"))),
        alarm_state_path=src.get("ALARM_STATE_PATH", "").strip(),
        alarm_queue_path=src.get("ALARM_QUEUE_PATH", "").strip(),
        alarm_retry_base_s=max(0.1, float(src.get("ALARM_RETRY_BASE_S", "10"))),
        alarm_retry_max_s=max(0.1, float(src.get("ALARM_RETRY_MAX_S", "600"))),
        alarm_queue_max_age_s=max(1.0, float(src.get("ALARM_QUEUE_MAX_AGE_S", "86400"))),
        telegram_bot_token=src.get("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=src.get("TELEGRAM_CHAT_ID", "").strip(),
        smtp_host=src.get("SMTP_HOST", "").strip(),
        smtp_port=int(src.get("SMTP_PORT", "587")),
        smtp_user=src.get("SMTP_USER", "").strip(),
        smtp_password=src.get("SMTP_PASSWORD", ""),
        alert_email_from=src.get("ALERT_EMAIL_FROM", "").strip(),
        alert_email_to=src.get("ALERT_EMAIL_TO", "").strip(),
    )
