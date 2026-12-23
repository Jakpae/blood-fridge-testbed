"""대시보드 브리지 CLI: python -m dashboard {serve | test-alert}."""
import argparse
import hashlib
import hmac
import json
import threading
import time

import paho.mqtt.client as mqtt

from .config import load_config
from .exporter import StatusStore, make_metrics_server
from .notifier import AlarmNotifier


MQTT_CLIENT_ID = "bft-dashboard-bridge"


def create_mqtt_client(cfg) -> mqtt.Client:
    """지속 세션(clean_session=False, MQTT 3.1.1)과 고정 client ID로 MQTT 클라이언트를 생성한다."""
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=MQTT_CLIENT_ID,
        clean_session=False,
        protocol=mqtt.MQTTv311,
    )
    if cfg.mqtt_username:
        client.username_pw_set(cfg.mqtt_username, cfg.mqtt_password)
    if cfg.mqtt_tls:
        client.tls_set(ca_certs=cfg.mqtt_cafile or None)
    return client


def dispatch_mqtt_message(
    topic: str,
    payload: bytes,
    *,
    status_store: StatusStore,
    notifier: AlarmNotifier,
    topic_prefix: str,
) -> None:
    """MQTT 수신 메시지를 처리하며, 예외가 paho loop_forever를 중단시키지 않도록 보호한다."""
    try:
        if topic.endswith("/status"):
            status_store.update_from_mqtt(topic, payload, prefix=topic_prefix)
        elif topic.endswith("/det/alarm"):
            notifier.handle_mqtt(topic, payload)
    except Exception as exc:
        print(f"[dashboard] 메시지 처리 실패 ({topic}): {type(exc).__name__}", flush=True)


def run_serve() -> None:
    cfg = load_config()
    status_store = StatusStore(cfg.site, cfg.fridges)
    notifier = AlarmNotifier(cfg)
    server = make_metrics_server(cfg, status_store)

    http_thread = threading.Thread(target=server.serve_forever, daemon=True)
    http_thread.start()
    stop_event = threading.Event()
    retry_interval_s = min(max(cfg.alarm_retry_base_s / 2.0, 1.0), 5.0)

    def _retry_loop() -> None:
        while not stop_event.is_set():
            try:
                notifier.process_retry_queue()
            except Exception as exc:
                print(f"[dashboard] 재시도 루프 예외 차단: {type(exc).__name__}", flush=True)
            stop_event.wait(retry_interval_s)

    retry_thread = threading.Thread(target=_retry_loop, daemon=True, name="bft-alarm-retry")
    retry_thread.start()
    print(
        f"[dashboard] Prometheus /metrics 대기 중: http://{cfg.metrics_host}:{cfg.metrics_port}/metrics",
        flush=True,
    )

    client = create_mqtt_client(cfg)

    topics = [(t, 1) for t in (*cfg.status_topics(), *cfg.alarm_topics())]

    def on_connect(c, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            print(f"[dashboard] MQTT 연결 실패: {reason_code}", flush=True)
            return
        print(f"[dashboard] MQTT 연결 완료, 구독 {len(topics)}개 토픽 (gt 제외)", flush=True)
        c.subscribe(topics)

    def on_message(c, userdata, msg):
        try:
            dispatch_mqtt_message(
                msg.topic,
                msg.payload,
                status_store=status_store,
                notifier=notifier,
                topic_prefix=cfg.topic_prefix,
            )
        except Exception as exc:
            print(f"[dashboard] 콜백 예외 차단: {type(exc).__name__}", flush=True)

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect_async(cfg.mqtt_host, cfg.mqtt_port)
    try:
        client.loop_forever(retry_first_connection=True)
    except KeyboardInterrupt:
        stop_event.set()
        server.shutdown()


def run_test_alert() -> None:
    cfg = load_config()
    notifier = AlarmNotifier(cfg)
    fridge = cfg.fridges[0]
    node_id = f"{cfg.site}/{fridge}/det"
    now_ms = int(time.time() * 1000)
    body_obj = {
        "id": node_id,
        "boot": 1,
        "seq": 1,
        "ts": now_ms,
        "v": {
            "event": "start",
            "module": "thermal",
            "sensors": "T+P",
            "onset_ts": now_ms - 540_000,
            "T_rep": 4.10,
            "T_est": 8.45,
        },
    }
    body_raw = json.dumps(body_obj, separators=(",", ":"))
    verifiers = cfg.det_verifiers
    mac_key = verifiers.get(node_id)
    tag = (
        hmac.new(mac_key, body_raw.encode("utf-8"), hashlib.sha256).hexdigest()
        if mac_key is not None
        else "0" * 64
    )
    payload = json.dumps({"body": body_raw, "tag": tag}, separators=(",", ":")).encode("utf-8")
    topic = f"{cfg.topic_prefix}/{cfg.site}/{fridge}/det/alarm"
    result = notifier.handle_mqtt(topic, payload)
    print(f"[dashboard] test-alert 결과: {result}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="혈액 냉장고 대시보드 브리지·알림 CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve", help="Prometheus /metrics 서버 및 MQTT 알림 브리지 실행")
    sub.add_parser("test-alert", help="모의 det/alarm start 이벤트로 알림 전송 점검")
    args = parser.parse_args()
    if args.cmd == "serve":
        run_serve()
    elif args.cmd == "test-alert":
        run_test_alert()


if __name__ == "__main__":
    main()
