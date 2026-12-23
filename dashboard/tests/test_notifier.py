"""det/alarm 서명 검증(docs/interfaces.md v1.1, fail-closed) 및 알림 발송 검증."""
import hashlib
import hmac
import json

import paho.mqtt.client as mqtt

from dashboard.__main__ import MQTT_CLIENT_ID, create_mqtt_client, dispatch_mqtt_message
from dashboard.config import load_config
from dashboard.exporter import StatusStore
from dashboard.notifier import (
    AlarmNotifier,
    DELAYED_ENDED_NOTE,
    DELAYED_PREFIX,
    _format_delayed_message,
    format_alarm_message,
    verify_alarm_envelope,
)

SAMPLE_MAC_HEX = "00" * 32
SAMPLE_MAC_BYTES = bytes.fromhex(SAMPLE_MAC_HEX)
NOW_MS = 1_766_200_000_000


def _signed_alarm(
    event="start",
    boot=1,
    seq=1,
    node_id="lab01/fr01/det",
    mac_bytes=SAMPLE_MAC_BYTES,
    ts=NOW_MS,
) -> bytes:
    body_obj = {
        "id": node_id,
        "boot": boot,
        "seq": seq,
        "ts": ts,
        "v": {
            "event": event,
            "module": "thermal",
            "sensors": "T+P",
            "onset_ts": ts - 540_000,
            "T_rep": 4.05,
            "T_est": 8.20,
        },
    }
    body_raw = json.dumps(body_obj, separators=(",", ":"))
    tag = hmac.new(mac_bytes, body_raw.encode("utf-8"), hashlib.sha256).hexdigest()
    return json.dumps({"body": body_raw, "tag": tag}, separators=(",", ":")).encode("utf-8")


def test_config_topics_never_include_gt_and_dashboard_mqtt_env():
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01,fr02",
        "MQTT_DASHBOARD": "dummy-pass",
    })
    all_topics = cfg.status_topics() + cfg.alarm_topics()
    assert len(cfg.status_topics()) == 6
    assert len(cfg.alarm_topics()) == 2
    assert all("/gt/" not in t for t in all_topics)
    assert cfg.mqtt_username == "dashboard"
    assert cfg.mqtt_password == "dummy-pass"


def test_verify_alarm_envelope_follows_v1_1_order_and_stale_5min():
    topic = "bft/v1/lab01/fr01/det/alarm"
    verifiers = {"lab01/fr01/det": SAMPLE_MAC_BYTES}
    last: dict[str, tuple[int, int]] = {}

    code, body = verify_alarm_envelope(topic, _signed_alarm(), verifiers, last, now_ms=NOW_MS)
    assert code == "ok" and body is not None

    # 1) malformed
    assert verify_alarm_envelope(topic, b"{not-json", verifiers, last, now_ms=NOW_MS)[0] == "malformed"

    # 2) unknown_node (키 없음 → fail-closed 거부)
    assert verify_alarm_envelope(topic, _signed_alarm(), {}, last, now_ms=NOW_MS)[0] == "unknown_node"

    # 3) id_mismatch (키는 있으나 토픽과 불일치)
    both_verifiers = {"lab01/fr01/det": SAMPLE_MAC_BYTES, "lab01/fr02/det": SAMPLE_MAC_BYTES}
    wrong_id = _signed_alarm(node_id="lab01/fr02/det")
    assert verify_alarm_envelope(topic, wrong_id, both_verifiers, last, now_ms=NOW_MS)[0] == "id_mismatch"

    # 4) auth_fail
    bad_sig = _signed_alarm(mac_bytes=bytes.fromhex("11" * 32))
    assert verify_alarm_envelope(topic, bad_sig, verifiers, last, now_ms=NOW_MS)[0] == "auth_fail"

    # 5) replay
    last["lab01/fr01/det"] = (1, 5)
    assert verify_alarm_envelope(topic, _signed_alarm(seq=5), verifiers, last, now_ms=NOW_MS)[0] == "replay"
    assert verify_alarm_envelope(topic, _signed_alarm(seq=4), verifiers, last, now_ms=NOW_MS)[0] == "replay"

    # 6) stale (기본 24시간 = 86,400,000 ms 초과 거부; 5분 초과~24시간 정각은 허용)
    ok_4m59s = _signed_alarm(seq=6, ts=NOW_MS - 299_000)
    assert verify_alarm_envelope(topic, ok_4m59s, verifiers, last, now_ms=NOW_MS)[0] == "ok"
    ok_5m01s = _signed_alarm(seq=7, ts=NOW_MS - 301_000)
    assert verify_alarm_envelope(topic, ok_5m01s, verifiers, last, now_ms=NOW_MS)[0] == "ok"
    ok_24h = _signed_alarm(seq=8, ts=NOW_MS - 86_400_000)
    assert verify_alarm_envelope(topic, ok_24h, verifiers, last, now_ms=NOW_MS)[0] == "ok"
    stale_24h_1ms = _signed_alarm(seq=9, ts=NOW_MS - 86_400_001)
    assert verify_alarm_envelope(topic, stale_24h_1ms, verifiers, last, now_ms=NOW_MS)[0] == "stale"

    # 명시적으로 max_age_ms를 넘기면 해당 기준을 따른다.
    assert verify_alarm_envelope(topic, ok_5m01s, verifiers, last, now_ms=NOW_MS, max_age_ms=300_000)[0] == "stale"

    # 7) future (+5초 초과 거부)
    future_10s = _signed_alarm(seq=10, ts=NOW_MS + 10_000)
    assert verify_alarm_envelope(topic, future_10s, verifiers, last, now_ms=NOW_MS)[0] == "future"


def test_missing_key_rejected_by_default_fail_closed():
    sent_tg = []
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
    })
    assert cfg.allow_unsigned_alarms is False
    notifier = AlarmNotifier(
        cfg,
        telegram_sender=lambda tok, cid, txt: sent_tg.append((tok, cid, txt)),
    )
    topic = "bft/v1/lab01/fr01/det/alarm"
    res = notifier.handle_mqtt(topic, _signed_alarm(event="start", seq=1), now_ms=NOW_MS)
    assert res == "unknown_node"
    assert not sent_tg


def test_missing_key_allowed_only_with_notify_allow_unsigned_and_warns(capsys):
    sent_tg = []
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "NOTIFY_ALLOW_UNSIGNED": "1",
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
    })
    assert cfg.allow_unsigned_alarms is True
    notifier = AlarmNotifier(
        cfg,
        telegram_sender=lambda tok, cid, txt: sent_tg.append((tok, cid, txt)),
    )
    startup_out = capsys.readouterr().out
    assert "NOTIFY_ALLOW_UNSIGNED=1" in startup_out
    assert "WARNING" in startup_out

    topic = "bft/v1/lab01/fr01/det/alarm"
    res = notifier.handle_mqtt(topic, _signed_alarm(event="start", seq=1), now_ms=NOW_MS)
    assert res == "sent"
    assert len(sent_tg) == 1

    # 시험 모드에서도 재전송과 24시간 초과 오래된 경보는 거부하고, 5분~24시간은 [지연 전송]으로 보낸다.
    assert notifier.handle_mqtt(topic, _signed_alarm(event="start", seq=1), now_ms=NOW_MS) == "replay"
    # 묶기 창(기본 10분) 이후에 10분 전 시각의 경보가 도착하면 [지연 전송]으로 발송된다.
    delayed_10m = _signed_alarm(event="start", seq=2, ts=NOW_MS)
    assert notifier.handle_mqtt(topic, delayed_10m, now_ms=NOW_MS + 600_000) == "sent"
    assert len(sent_tg) == 2
    assert sent_tg[1][2].startswith(DELAYED_PREFIX)
    stale_over_24h = _signed_alarm(event="start", seq=3, ts=NOW_MS - 86_400_001)
    assert notifier.handle_mqtt(topic, stale_over_24h, now_ms=NOW_MS + 600_000) == "stale"
    assert len(sent_tg) == 2


def test_alarm_notifier_sends_only_on_start_and_blocks_replay():
    sent_tg = []
    sent_mail = []
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    notifier = AlarmNotifier(
        cfg,
        telegram_sender=lambda tok, cid, txt: sent_tg.append((tok, cid, txt)),
        email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)),
    )
    topic = "bft/v1/lab01/fr01/det/alarm"

    # end 이벤트는 무시하되 카운터는 갱신됨
    assert notifier.handle_mqtt(topic, _signed_alarm(event="end", seq=1), now_ms=NOW_MS) == "ignored_non_start"
    assert not sent_tg and not sent_mail

    # start 이벤트는 전송
    assert notifier.handle_mqtt(topic, _signed_alarm(event="start", seq=2), now_ms=NOW_MS) == "sent"
    assert len(sent_tg) == 1 and len(sent_mail) == 1
    assert "T+P" in sent_tg[0][2]
    assert "8.20 °C" in sent_tg[0][2]

    # 동일 (id, boot, seq) 재전달(QoS 1)은 replay로 차단
    assert notifier.handle_mqtt(topic, _signed_alarm(event="start", seq=2), now_ms=NOW_MS) == "replay"
    assert len(sent_tg) == 1 and len(sent_mail) == 1


def test_alarm_notifier_logs_when_no_channel_configured():
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
    })
    notifier = AlarmNotifier(cfg)
    res = notifier.handle_mqtt(
        "bft/v1/lab01/fr01/det/alarm", _signed_alarm(event="start", seq=5), now_ms=NOW_MS
    )
    assert res == "logged"


def test_format_alarm_message_fields():
    _, body = verify_alarm_envelope(
        "bft/v1/lab01/fr01/det/alarm",
        _signed_alarm(),
        {"lab01/fr01/det": SAMPLE_MAC_BYTES},
        {},
        now_ms=NOW_MS,
    )
    subject, text = format_alarm_message(body)
    assert "lab01/fr01/det" in subject
    assert "4.05 °C" in text and "8.20 °C" in text


def test_alarm_notifier_persists_counters_across_restart(tmp_path):
    """알림기를 재시작(5분 이내)해도 브로커가 다시 보내는 QoS 1 경보로 중복 알림이 나가지 않는다."""
    state_file = tmp_path / "state" / "alarm_state.json"
    env = {
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(state_file),
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
    }
    topic = "bft/v1/lab01/fr01/det/alarm"
    first_msg = _signed_alarm(event="start", boot=1, seq=1, ts=NOW_MS)

    sent_before = []
    notifier1 = AlarmNotifier(
        load_config(env),
        telegram_sender=lambda tok, cid, txt: sent_before.append((tok, cid, txt)),
    )
    assert notifier1.handle_mqtt(topic, first_msg, now_ms=NOW_MS) == "sent"
    assert len(sent_before) == 1
    assert state_file.exists()

    # 20초 뒤 알림기 프로세스 재시작 모사: 브로커 QoS 1 재전달 메시지는 replay로 차단되어야 한다.
    sent_after = []
    notifier2 = AlarmNotifier(
        load_config(env),
        telegram_sender=lambda tok, cid, txt: sent_after.append((tok, cid, txt)),
    )
    assert notifier2.handle_mqtt(topic, first_msg, now_ms=NOW_MS + 20_000) == "replay"
    assert len(sent_after) == 0

    # 새 시퀀스(seq=2)나 탐지기 재부팅(boot=2, seq=0, 묶기 창 10분 이후)은 정상 알림 전송
    next_msg = _signed_alarm(event="start", boot=1, seq=2, ts=NOW_MS + 60_000)
    assert notifier2.handle_mqtt(topic, next_msg, now_ms=NOW_MS + 60_000) == "sent"
    reboot_msg = _signed_alarm(event="start", boot=2, seq=0, ts=NOW_MS + 700_000)
    assert notifier2.handle_mqtt(topic, reboot_msg, now_ms=NOW_MS + 700_000) == "sent"
    assert len(sent_after) == 2


def test_telegram_failure_still_sends_email_and_logs_only_exception_type(capsys):
    """텔레그램 전송이 실패해도 메일은 정상 발송('sent')되며 로그에 토큰이나 URL이 노출되지 않는다."""
    sent_mail = []
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })

    def failing_tg(tok, cid, txt):
        raise OSError(f"https://api.telegram.org/bot{tok}/sendMessage connection refused")

    notifier = AlarmNotifier(
        cfg,
        telegram_sender=failing_tg,
        email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)),
    )
    topic = "bft/v1/lab01/fr01/det/alarm"
    res = notifier.handle_mqtt(topic, _signed_alarm(event="start", seq=1), now_ms=NOW_MS)

    assert res == "sent"
    assert len(sent_mail) == 1
    out = capsys.readouterr().out
    assert "[alarm] 텔레그램 전송 실패: OSError" in out
    assert "dummy-bot" not in out
    assert "api.telegram.org" not in out


def test_all_channels_fail_returns_send_failed_without_raising_and_protects_mqtt_loop(
    capsys, tmp_path
):
    """모든 전송 채널이 실패하면 예외 전파 없이 'send_failed'를 반환하고, on_message도 루프를 보호한다."""
    state_file = tmp_path / "alarm_state.json"
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(state_file),
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })

    def failing_tg(tok, cid, txt):
        raise OSError(f"https://api.telegram.org/bot{tok}/sendMessage unreachable")

    def failing_mail(c, subj, txt):
        raise TimeoutError("smtp.local timed out")

    notifier = AlarmNotifier(cfg, telegram_sender=failing_tg, email_sender=failing_mail)
    topic = "bft/v1/lab01/fr01/det/alarm"
    msg = _signed_alarm(event="start", seq=1)

    res = notifier.handle_mqtt(topic, msg, now_ms=NOW_MS)
    assert res == "send_failed"
    out = capsys.readouterr().out
    assert "[alarm] 텔레그램 전송 실패: OSError" in out
    assert "[alarm] 메일 전송 실패: TimeoutError" in out
    assert "dummy-bot" not in out
    assert "api.telegram.org" not in out

    # 전송 전 상태를 저장하는 최대 1회 전달 정책: 재전달 시 replay로 거부됨
    assert notifier.handle_mqtt(topic, msg, now_ms=NOW_MS + 1_000) == "replay"

    # on_message 디스패처도 예기치 않은 예외를 밖으로 던지지 않아야 한다.
    store = StatusStore(cfg.site, cfg.fridges)

    class BrokenNotifier:
        def handle_mqtt(self, t, p):
            raise RuntimeError("unexpected crash")

    dispatch_mqtt_message(
        topic,
        msg,
        status_store=store,
        notifier=BrokenNotifier(),  # type: ignore[arg-type]
        topic_prefix=cfg.topic_prefix,
    )
    err_out = capsys.readouterr().out
    assert "RuntimeError" in err_out
    assert "unexpected crash" not in err_out


def test_failed_alarm_queues_and_retries_with_exponential_backoff(tmp_path):
    """전송 실패 시 디스크 대기열에 저장하고 지수 백오프(10s→20s→40s)로 재시도해 성공 후 제거한다."""
    state_file = tmp_path / "alarm_state.json"
    queue_file = tmp_path / "alarm_retry_queue.json"
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(state_file),
        "ALARM_QUEUE_PATH": str(queue_file),
        "ALARM_RETRY_BASE_S": "10",
        "ALARM_RETRY_MAX_S": "60",
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    fail_now = {"tg": True, "mail": True}
    sent_tg = []
    sent_mail = []

    def tg_sender(tok, cid, txt):
        if fail_now["tg"]:
            raise OSError("tg down")
        sent_tg.append(txt)

    def mail_sender(c, subj, txt):
        if fail_now["mail"]:
            raise TimeoutError("smtp down")
        sent_mail.append((subj, txt))

    notifier = AlarmNotifier(cfg, telegram_sender=tg_sender, email_sender=mail_sender)
    topic = "bft/v1/lab01/fr01/det/alarm"
    msg = _signed_alarm(event="start", seq=1, ts=NOW_MS)

    assert notifier.handle_mqtt(topic, msg, now_ms=NOW_MS) == "send_failed"
    assert notifier.pending_retries() == 2
    saved = json.loads(queue_file.read_text(encoding="utf-8"))
    assert {item["channel"] for item in saved} == {"telegram", "email"}
    assert all(item["next_retry_ms"] == NOW_MS + 10_000 for item in saved)

    # 9.999초 경과 시 아직 백오프 기간이므로 재시도하지 않는다.
    assert notifier.process_retry_queue(now_ms=NOW_MS + 9_999) == {"sent": 0, "retried": 0, "dropped": 0}
    assert not sent_tg and not sent_mail

    # 10초 경과 시 첫 재시도 실패 → 다음 백오프는 20초 증가(attempts=2)
    assert notifier.process_retry_queue(now_ms=NOW_MS + 10_000) == {"sent": 0, "retried": 2, "dropped": 0}
    saved2 = json.loads(queue_file.read_text(encoding="utf-8"))
    assert all(item["attempts"] == 2 and item["next_retry_ms"] == NOW_MS + 30_000 for item in saved2)

    # 29초 경과 시 아직 재시도하지 않음
    assert notifier.process_retry_queue(now_ms=NOW_MS + 29_999) == {"sent": 0, "retried": 0, "dropped": 0}

    # 30초 경과 시 전송 복구 → 양 채널 성공 및 대기열 비움 (5분 이하이므로 [지연 전송] 없음)
    fail_now["tg"] = False
    fail_now["mail"] = False
    assert notifier.process_retry_queue(now_ms=NOW_MS + 30_000) == {"sent": 2, "retried": 0, "dropped": 0}
    assert len(sent_tg) == 1 and len(sent_mail) == 1
    assert "[지연 전송]" not in sent_tg[0]
    assert "[지연 전송]" not in sent_mail[0][0]
    assert notifier.pending_retries() == 0

    # 이후 재호출 및 동일 MQTT 재전달에도 중복 전송이 없다.
    assert notifier.process_retry_queue(now_ms=NOW_MS + 120_000) == {"sent": 0, "retried": 0, "dropped": 0}
    assert notifier.handle_mqtt(topic, msg, now_ms=NOW_MS + 40_000) == "replay"
    assert len(sent_tg) == 1 and len(sent_mail) == 1


def test_partial_channel_failure_retries_only_failed_channel(tmp_path):
    """텔레그램 성공 + 메일 실패 시 메일만 대기열에 넣어 재시도하며 텔레그램 중복 전송이 없다."""
    state_file = tmp_path / "alarm_state.json"
    queue_file = tmp_path / "alarm_retry_queue.json"
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(state_file),
        "ALARM_QUEUE_PATH": str(queue_file),
        "ALARM_RETRY_BASE_S": "5",
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    sent_tg = []
    sent_mail = []
    mail_ok = {"ready": False}

    def mail_sender(c, subj, txt):
        if not mail_ok["ready"]:
            raise OSError("smtp temp failure")
        sent_mail.append((subj, txt))

    notifier = AlarmNotifier(
        cfg,
        telegram_sender=lambda tok, cid, txt: sent_tg.append(txt),
        email_sender=mail_sender,
    )
    msg = _signed_alarm(event="start", seq=3, ts=NOW_MS)
    assert notifier.handle_mqtt("bft/v1/lab01/fr01/det/alarm", msg, now_ms=NOW_MS) == "sent"
    assert len(sent_tg) == 1 and len(sent_mail) == 0

    queued = json.loads(queue_file.read_text(encoding="utf-8"))
    assert len(queued) == 1 and queued[0]["channel"] == "email"

    mail_ok["ready"] = True
    assert notifier.process_retry_queue(now_ms=NOW_MS + 5_000) == {"sent": 1, "retried": 0, "dropped": 0}
    assert len(sent_tg) == 1 and len(sent_mail) == 1
    assert notifier.pending_retries() == 0


def test_retry_queue_persists_across_restart_and_stores_no_secrets(tmp_path):
    """재시작 후에도 대기열이 유지되어 실패한 채널만 재전송하고, MQTT 재전달은 replay로 차단한다."""
    state_file = tmp_path / "state" / "alarm_state.json"
    queue_file = tmp_path / "state" / "alarm_retry_queue.json"
    env = {
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(state_file),
        "ALARM_QUEUE_PATH": str(queue_file),
        "ALARM_RETRY_BASE_S": "10",
        "TELEGRAM_BOT_TOKEN": "super-secret-tg-token",
        "TELEGRAM_CHAT_ID": "99999",
        "SMTP_HOST": "smtp.local",
        "SMTP_PASSWORD": "super-secret-smtp-pass",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    }
    topic = "bft/v1/lab01/fr01/det/alarm"
    msg = _signed_alarm(event="start", boot=2, seq=7, ts=NOW_MS)

    sent_tg = []
    sent_mail = []
    notifier1 = AlarmNotifier(
        load_config(env),
        telegram_sender=lambda tok, cid, txt: sent_tg.append(txt),
        email_sender=lambda c, subj, txt: (_ for _ in ()).throw(OSError("smtp down")),
    )
    assert notifier1.handle_mqtt(topic, msg, now_ms=NOW_MS) == "sent"
    assert len(sent_tg) == 1

    raw_queue = queue_file.read_text(encoding="utf-8")
    assert "super-secret-tg-token" not in raw_queue
    assert "super-secret-smtp-pass" not in raw_queue
    assert "api.telegram.org" not in raw_queue

    # 재시작 모사: 새 인스턴스가 상태 파일과 재시도 대기열을 디스크에서 복원
    notifier2 = AlarmNotifier(
        load_config(env),
        telegram_sender=lambda tok, cid, txt: sent_tg.append(txt),
        email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)),
    )
    assert notifier2.pending_retries() == 1
    # 브로커 QoS 1 재전달은 replay로 차단(텔레그램 중복 방지)
    assert notifier2.handle_mqtt(topic, msg, now_ms=NOW_MS + 15_000) == "replay"
    assert len(sent_tg) == 1
    # 대기열 처리 시 실패했던 메일만 1회 재전송됨
    assert notifier2.process_retry_queue(now_ms=NOW_MS + 15_000) == {"sent": 1, "retried": 0, "dropped": 0}
    assert len(sent_tg) == 1 and len(sent_mail) == 1
    assert notifier2.pending_retries() == 0


def test_retry_delayed_label_after_5min_and_drop_after_24h(tmp_path, capsys):
    """5분~24시간 지연 재시도는 [지연 전송] 표시를 붙이고, 24시간 초과는 폐기·경고 로그를 남긴다."""
    state_file = tmp_path / "alarm_state.json"
    queue_file = tmp_path / "alarm_retry_queue.json"
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(state_file),
        "ALARM_QUEUE_PATH": str(queue_file),
        "ALARM_MAX_AGE_MS": "300000",
        "ALARM_RETRY_BASE_S": "10",
        "ALARM_RETRY_MAX_S": "30",
        "ALARM_QUEUE_MAX_AGE_S": "86400",
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
    })
    sent_tg = []
    notifier = AlarmNotifier(
        cfg,
        telegram_sender=lambda tok, cid, txt: (_ for _ in ()).throw(
            OSError(f"https://api.telegram.org/bot{tok}/fail")
        ),
    )
    msg1 = _signed_alarm(event="start", seq=1, ts=NOW_MS)
    assert notifier.handle_mqtt("bft/v1/lab01/fr01/det/alarm", msg1, now_ms=NOW_MS) == "send_failed"
    capsys.readouterr()

    # 10분 경과 시 재시도 실패 → 토큰 비노출 및 백오프 상한(30초) 적용 확인
    notifier.process_retry_queue(now_ms=NOW_MS + 600_000)
    out = capsys.readouterr().out
    assert "[alarm] 텔레그램 전송 실패: OSError" in out
    assert "dummy-bot" not in out
    q_after_fail = json.loads(queue_file.read_text(encoding="utf-8"))
    assert q_after_fail[0]["next_retry_ms"] == NOW_MS + 600_000 + 20_000

    # 3차 실패 시 지수 백오프(40초)가 상한(30초)으로 제한됨을 확인
    notifier.process_retry_queue(now_ms=NOW_MS + 620_000)
    q_after_cap = json.loads(queue_file.read_text(encoding="utf-8"))
    assert q_after_cap[0]["attempts"] == 3
    assert q_after_cap[0]["next_retry_ms"] == NOW_MS + 620_000 + 30_000

    # 11분 경과 시 성공 → [지연 전송] 표시 포함
    notifier_ok = AlarmNotifier(cfg, telegram_sender=lambda tok, cid, txt: sent_tg.append(txt))
    assert notifier_ok.process_retry_queue(now_ms=NOW_MS + 660_000) == {"sent": 1, "retried": 0, "dropped": 0}
    assert len(sent_tg) == 1
    assert sent_tg[0].startswith("[지연 전송] ")
    assert "11분 지연" in sent_tg[0]

    # 24시간 초과 항목은 폐기하고 경고 로그를 남긴다.
    notifier_expire = AlarmNotifier(
        cfg,
        telegram_sender=lambda tok, cid, txt: (_ for _ in ()).throw(
            OSError(f"https://api.telegram.org/bot{tok}/fail")
        ),
    )
    msg2 = _signed_alarm(event="start", seq=2, ts=NOW_MS + 1_000_000)
    assert notifier_expire.handle_mqtt("bft/v1/lab01/fr01/det/alarm", msg2, now_ms=NOW_MS + 1_000_000) == "send_failed"
    capsys.readouterr()
    res = notifier_expire.process_retry_queue(now_ms=NOW_MS + 1_000_000 + 86_401_000)
    assert res == {"sent": 0, "retried": 0, "dropped": 1}
    assert notifier_expire.pending_retries() == 0
    drop_out = capsys.readouterr().out
    assert "만료 경보 폐기" in drop_out
    assert "dummy-bot" not in drop_out


def test_corrupted_retry_queue_recovers_cleanly(tmp_path):
    """손상된 대기열 JSON 파일이 있어도 기동 시 예외 없이 빈 대기열로 복구한다."""
    queue_file = tmp_path / "alarm_retry_queue.json"
    queue_file.write_text("{corrupt-json", encoding="utf-8")
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "ALARM_QUEUE_PATH": str(queue_file),
    })
    notifier = AlarmNotifier(cfg)
    assert notifier.pending_retries() == 0


def test_write_ahead_survives_crash_during_send_and_resends_on_restart(tmp_path, monkeypatch):
    """write-ahead 순서(대기열→_last→성공 채널 삭제)를 지키며, 전송 도중 종료 후 재시작 시 재전송된다."""
    import dashboard.notifier as notifier_mod

    state_file = tmp_path / "state" / "alarm_state.json"
    queue_file = tmp_path / "state" / "alarm_retry_queue.json"
    env = {
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(state_file),
        "ALARM_QUEUE_PATH": str(queue_file),
        "ALARM_RETRY_BASE_S": "10",
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    }
    write_order = []
    orig_save_queue = notifier_mod._save_retry_queue
    orig_save_state = notifier_mod._save_alarm_state

    def spy_save_queue(path, queue):
        write_order.append(("queue", len(queue)))
        return orig_save_queue(path, queue)

    def spy_save_state(path, state):
        write_order.append(("state", len(state)))
        return orig_save_state(path, state)

    monkeypatch.setattr(notifier_mod, "_save_retry_queue", spy_save_queue)
    monkeypatch.setattr(notifier_mod, "_save_alarm_state", spy_save_state)

    class SimulatedCrash(BaseException):
        pass

    def crash_during_tg(tok, cid, txt):
        # 전송 시점에 이미 대기열과 _last가 모두 디스크에 기록되어 있어야 한다.
        assert queue_file.exists() and state_file.exists()
        raise SimulatedCrash("killed mid-send")

    notifier1 = AlarmNotifier(
        load_config(env),
        telegram_sender=crash_during_tg,
        email_sender=lambda c, subj, txt: None,
    )
    topic = "bft/v1/lab01/fr01/det/alarm"
    msg = _signed_alarm(event="start", boot=1, seq=9, ts=NOW_MS)

    try:
        notifier1.handle_mqtt(topic, msg, now_ms=NOW_MS)
        raise AssertionError("SimulatedCrash가 발생해야 합니다.")
    except SimulatedCrash:
        pass

    # 저장 순서 확인: (a) 대기열 선저장(2채널) → (b) _last 저장
    assert write_order[:2] == [("queue", 2), ("state", 1)]
    persisted = json.loads(queue_file.read_text(encoding="utf-8"))
    assert {item["channel"] for item in persisted} == {"telegram", "email"}
    assert all(item["next_retry_ms"] == NOW_MS for item in persisted)

    # 재시작 모사: 브로커 재전달은 replay로 차단되고, 대기열에 남은 2채널이 즉시 재전송된다.
    sent_tg = []
    sent_mail = []
    notifier2 = AlarmNotifier(
        load_config(env),
        telegram_sender=lambda tok, cid, txt: sent_tg.append(txt),
        email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)),
    )
    assert notifier2.pending_retries() == 2
    assert notifier2.handle_mqtt(topic, msg, now_ms=NOW_MS + 1_000) == "replay"
    assert notifier2.process_retry_queue(now_ms=NOW_MS + 1_000) == {"sent": 2, "retried": 0, "dropped": 0}
    assert len(sent_tg) == 1 and len(sent_mail) == 1
    assert notifier2.pending_retries() == 0


def _signed_custom_alarm(
    *,
    module="thermal",
    event="start",
    boot=1,
    seq=1,
    node_id="lab01/fr01/det",
    ts=NOW_MS,
    include_temps=True,
) -> bytes:
    v = {"event": event, "module": module, "sensors": "?" if module in ("power_lost", "env_lost") else "T+P", "onset_ts": ts - 300_000}
    if include_temps:
        v["T_rep"] = 4.05
        v["T_est"] = 8.20
    body_obj = {"id": node_id, "boot": boot, "seq": seq, "ts": ts, "v": v}
    body_raw = json.dumps(body_obj, separators=(",", ":"))
    tag = hmac.new(SAMPLE_MAC_BYTES, body_raw.encode("utf-8"), hashlib.sha256).hexdigest()
    return json.dumps({"body": body_raw, "tag": tag}, separators=(",", ":")).encode("utf-8")


def test_power_lost_alarm_uses_distinct_title_and_handles_missing_temps():
    """규약 v1.3: module='power_lost'는 '위변조 경보' 대신 '전력 채널 두절 경보' 제목으로 발송한다."""
    sent_mail = []
    sent_tg = []
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    notifier = AlarmNotifier(
        cfg,
        telegram_sender=lambda tok, cid, txt: sent_tg.append(txt),
        email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)),
    )
    msg = _signed_custom_alarm(module="power_lost", seq=1, include_temps=False)
    assert notifier.handle_mqtt("bft/v1/lab01/fr01/det/alarm", msg, now_ms=NOW_MS) == "sent"
    assert len(sent_mail) == 1 and len(sent_tg) == 1
    assert "전력 채널 두절 경보" in sent_mail[0][0]
    assert "위변조 경보" not in sent_mail[0][0]
    assert "전력 채널 두절 경보 시작" in sent_tg[0]
    assert "N/A" in sent_tg[0]


def test_env_lost_alarm_uses_distinct_title_and_mentions_undetectable():
    """규약 v1.5: module='env_lost'는 '온도 채널 두절 경보' 제목과 '두절 중에는 위변조를 탐지하지 못함' 안내를 쓴다."""
    sent_mail = []
    sent_tg = []
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    notifier = AlarmNotifier(
        cfg,
        telegram_sender=lambda tok, cid, txt: sent_tg.append(txt),
        email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)),
    )
    msg = _signed_custom_alarm(module="env_lost", seq=1, include_temps=False)
    assert notifier.handle_mqtt("bft/v1/lab01/fr01/det/alarm", msg, now_ms=NOW_MS) == "sent"
    assert len(sent_mail) == 1 and len(sent_tg) == 1
    assert "온도 채널 두절 경보" in sent_mail[0][0]
    assert "위변조 경보" not in sent_mail[0][0]
    assert "온도 채널 두절 경보 시작" in sent_tg[0]
    assert "두절 중에는 위변조를 탐지하지 못함" in sent_mail[0][1]
    assert "두절 중에는 위변조를 탐지하지 못함" in sent_tg[0]
    assert "N/A" in sent_tg[0]


def test_env_lost_and_power_lost_same_minute_both_notify(tmp_path):
    """env_lost와 power_lost가 같은 분에 시작해도 묶이지 않고 각각 독립 알림이 나간다."""
    sent_mail = []
    sent_tg = []
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(tmp_path / "alarm_state.json"),
        "ALARM_QUEUE_PATH": str(tmp_path / "alarm_retry_queue.json"),
        "ALARM_COALESCE_S": "600",
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    notifier = AlarmNotifier(
        cfg,
        telegram_sender=lambda tok, cid, txt: sent_tg.append(txt),
        email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)),
    )
    topic = "bft/v1/lab01/fr01/det/alarm"
    # 규약 v1.5: 같은 시각에 여러 건을 내보내면 ts를 1ms씩 늘려 발행한다.
    env_msg = _signed_custom_alarm(module="env_lost", seq=1, ts=NOW_MS, include_temps=False)
    pwr_msg = _signed_custom_alarm(module="power_lost", seq=2, ts=NOW_MS + 1, include_temps=False)

    assert notifier.handle_mqtt(topic, env_msg, now_ms=NOW_MS) == "sent"
    assert notifier.handle_mqtt(topic, pwr_msg, now_ms=NOW_MS + 1) == "sent"
    assert len(sent_mail) == 2 and len(sent_tg) == 2
    assert "온도 채널 두절 경보" in sent_mail[0][0]
    assert "두절 중에는 위변조를 탐지하지 못함" in sent_mail[0][1]
    assert "전력 채널 두절 경보" in sent_mail[1][0]
    assert "위변조 경보" not in sent_mail[0][0]
    assert "위변조 경보" not in sent_mail[1][0]


def test_coalesces_repeated_starts_via_disk_queue_without_false_delayed_label(tmp_path):
    """반복 start는 디스크 대기열의 summary 항목으로 묶이며 창 끝 발송 시 [지연 전송]이 붙지 않는다."""
    sent_mail = []
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01,fr02",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "BFT_KEY_LAB01_FR02_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(tmp_path / "alarm_state.json"),
        "ALARM_QUEUE_PATH": str(tmp_path / "alarm_retry_queue.json"),
        "ALARM_COALESCE_S": "600",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    notifier = AlarmNotifier(cfg, email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)))
    t0 = NOW_MS
    topic1 = "bft/v1/lab01/fr01/det/alarm"
    topic2 = "bft/v1/lab01/fr02/det/alarm"

    assert notifier.handle_mqtt(topic1, _signed_custom_alarm(module="thermal", seq=1, ts=t0), now_ms=t0) == "sent"
    assert notifier.handle_mqtt(topic1, _signed_custom_alarm(module="thermal", event="end", seq=2, ts=t0 + 60_000), now_ms=t0 + 60_000) == "ignored_non_start"
    assert notifier.handle_mqtt(topic1, _signed_custom_alarm(module="thermal", seq=3, ts=t0 + 120_000), now_ms=t0 + 120_000) == "coalesced"
    assert notifier.handle_mqtt(topic1, _signed_custom_alarm(module="thermal", seq=4, ts=t0 + 599_000), now_ms=t0 + 599_000) == "coalesced"

    # 다른 module(power_lost) 및 다른 냉장고(fr02)는 즉시 독립 발송
    assert notifier.handle_mqtt(topic1, _signed_custom_alarm(module="power_lost", seq=5, ts=t0 + 180_000), now_ms=t0 + 180_000) == "sent"
    assert notifier.handle_mqtt(topic2, _signed_custom_alarm(node_id="lab01/fr02/det", module="thermal", seq=1, ts=t0 + 180_000), now_ms=t0 + 180_000) == "sent"
    assert len(sent_mail) == 3

    # 창 종료 전에는 summary가 나가지 않음
    assert notifier.process_retry_queue(now_ms=t0 + 599_999) == {"sent": 0, "retried": 0, "dropped": 0}
    # 창 끝(t0 + 600s)에 summary 1건만 발송되며, [지연 전송]이 잘못 붙지 않고 "10분 안에 3회 발생" 표시
    assert notifier.process_retry_queue(now_ms=t0 + 600_000) == {"sent": 1, "retried": 0, "dropped": 0}
    assert len(sent_mail) == 4
    assert "10분 안에 3회 발생" in sent_mail[-1][0]
    assert "10분 안에 3회 발생" in sent_mail[-1][1]
    assert "[지연 전송]" not in sent_mail[-1][0]
    assert notifier.pending_retries() == 0


def test_first_send_failure_then_second_start_delivers_both(tmp_path):
    """첫 start 전송이 실패한 뒤 두 번째 start가 와도 첫 경보 재시도와 요약 알림이 모두 전달된다."""
    sent_mail = []
    mail_ok = {"ready": False}
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(tmp_path / "alarm_state.json"),
        "ALARM_QUEUE_PATH": str(tmp_path / "alarm_retry_queue.json"),
        "ALARM_RETRY_BASE_S": "10",
        "ALARM_COALESCE_S": "600",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })

    def mail_sender(c, subj, txt):
        if not mail_ok["ready"]:
            raise OSError("network down")
        sent_mail.append((subj, txt))

    notifier = AlarmNotifier(cfg, email_sender=mail_sender)
    t0 = NOW_MS
    topic = "bft/v1/lab01/fr01/det/alarm"

    # 첫 start 실패 → 대기열 적재
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=1, ts=t0), now_ms=t0) == "send_failed"
    assert notifier.pending_retries() == 1

    # 2분 뒤 네트워크 복구 상태에서 두 번째 start 도착 → coalesced(요약도 대기열에 별도 적재)
    mail_ok["ready"] = True
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=2, ts=t0 + 120_000), now_ms=t0 + 120_000) == "coalesced"
    assert notifier.pending_retries() == 2

    # 즉시 재시도 루프가 첫 경보를 먼저 전달
    assert notifier.process_retry_queue(now_ms=t0 + 120_000) == {"sent": 1, "retried": 0, "dropped": 0}
    assert len(sent_mail) == 1
    assert "위변조 경보" in sent_mail[0][0]
    assert "회 발생" not in sent_mail[0][0]

    # 창 끝(t0 + 600s)에 요약 알림("10분 안에 2회 발생") 전달
    assert notifier.process_retry_queue(now_ms=t0 + 600_000) == {"sent": 1, "retried": 0, "dropped": 0}
    assert len(sent_mail) == 2
    assert "10분 안에 2회 발생" in sent_mail[1][0]
    assert notifier.pending_retries() == 0


def test_coalesced_summary_survives_restart_and_delivers_at_window_end(tmp_path):
    """묶는 중 재시작해도 디스크 대기열의 요약 알림이 유실되지 않고 창 끝 시각에 발송된다."""
    env = {
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(tmp_path / "alarm_state.json"),
        "ALARM_QUEUE_PATH": str(tmp_path / "alarm_retry_queue.json"),
        "ALARM_COALESCE_S": "600",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    }
    t0 = NOW_MS
    topic = "bft/v1/lab01/fr01/det/alarm"
    msg1 = _signed_custom_alarm(seq=1, ts=t0)
    msg2 = _signed_custom_alarm(seq=2, ts=t0 + 120_000)

    sent1 = []
    notifier1 = AlarmNotifier(load_config(env), email_sender=lambda c, subj, txt: sent1.append((subj, txt)))
    assert notifier1.handle_mqtt(topic, msg1, now_ms=t0) == "sent"
    assert notifier1.handle_mqtt(topic, msg2, now_ms=t0 + 120_000) == "coalesced"
    assert len(sent1) == 1

    # 재시작 모사: msg2 재전달은 replay로 차단, 창 끝 시각에 요약 알림 발송
    sent2 = []
    notifier2 = AlarmNotifier(load_config(env), email_sender=lambda c, subj, txt: sent2.append((subj, txt)))
    assert notifier2.pending_retries() == 1
    assert notifier2.handle_mqtt(topic, msg2, now_ms=t0 + 150_000) == "replay"
    assert notifier2.process_retry_queue(now_ms=t0 + 600_000) == {"sent": 1, "retried": 0, "dropped": 0}
    assert len(sent2) == 1
    assert "10분 안에 2회 발생" in sent2[0][0]
    assert "[지연 전송]" not in sent2[0][0]
    assert notifier2.pending_retries() == 0


def test_summary_send_failure_retries_with_backoff(tmp_path):
    """요약 알림 전송이 실패하면 대기열에 남아 지수 백오프로 재시도 후 성공한다."""
    sent_mail = []
    mail_ok = {"ready": False}
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(tmp_path / "alarm_state.json"),
        "ALARM_QUEUE_PATH": str(tmp_path / "alarm_retry_queue.json"),
        "ALARM_RETRY_BASE_S": "10",
        "ALARM_COALESCE_S": "600",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })

    def mail_sender(c, subj, txt):
        if not mail_ok["ready"]:
            raise TimeoutError("smtp down")
        sent_mail.append((subj, txt))

    notifier = AlarmNotifier(cfg, email_sender=mail_sender)
    t0 = NOW_MS
    topic = "bft/v1/lab01/fr01/det/alarm"

    # 첫 start는 성공, 두 번째 start는 coalesced 요약 대기열 적재
    mail_ok["ready"] = True
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=1, ts=t0), now_ms=t0) == "sent"
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=2, ts=t0 + 120_000), now_ms=t0 + 120_000) == "coalesced"

    # 창 끝 시점에 요약 전송 실패 → 10초 백오프
    mail_ok["ready"] = False
    assert notifier.process_retry_queue(now_ms=t0 + 600_000) == {"sent": 0, "retried": 1, "dropped": 0}
    assert notifier.process_retry_queue(now_ms=t0 + 609_999) == {"sent": 0, "retried": 0, "dropped": 0}

    # 10초 뒤 복구 → 요약 재전송 성공
    mail_ok["ready"] = True
    assert notifier.process_retry_queue(now_ms=t0 + 610_000) == {"sent": 1, "retried": 0, "dropped": 0}
    assert len(sent_mail) == 2
    assert "10분 안에 2회 발생" in sent_mail[1][0]
    assert notifier.pending_retries() == 0


def test_load_retry_queue_rejects_missing_or_invalid_subject(tmp_path):
    """#76 후속: 대기열 JSON에서 subject가 누락되거나 문자열이 아닌 항목은 버린다."""
    queue_file = tmp_path / "alarm_retry_queue.json"
    bad_items = [
        {"id": "lab01/fr01/det", "boot": 1, "seq": 1, "channel": "email", "text": "no subject",
         "attempts": 1, "created_ms": NOW_MS, "next_retry_ms": NOW_MS},
        {"id": "lab01/fr01/det", "boot": 1, "seq": 2, "channel": "email", "subject": 123, "text": "bad subject",
         "attempts": 1, "created_ms": NOW_MS, "next_retry_ms": NOW_MS},
        {"id": "lab01/fr01/det", "boot": 1, "seq": 3, "channel": "email", "subject": "ok", "text": "valid",
         "attempts": 1, "created_ms": NOW_MS, "next_retry_ms": NOW_MS},
    ]
    queue_file.write_text(json.dumps(bad_items), encoding="utf-8")
    cfg = load_config({"SITE": "lab01", "FRIDGES": "fr01", "ALARM_QUEUE_PATH": str(queue_file)})
    notifier = AlarmNotifier(cfg)
    assert notifier.pending_retries() == 1


def test_in_flight_released_even_on_unexpected_exception(tmp_path):
    """#76 후속: 전송 중 예상치 못한 예외(BaseException)가 나도 _in_flight가 반드시 해제된다."""
    sent_mail = []
    should_crash = {"on": True}
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(tmp_path / "alarm_state.json"),
        "ALARM_QUEUE_PATH": str(tmp_path / "alarm_retry_queue.json"),
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })

    class UnexpectedCrash(BaseException):
        pass

    def mail_sender(c, subj, txt):
        if should_crash["on"]:
            raise UnexpectedCrash("fatal")
        sent_mail.append((subj, txt))

    notifier = AlarmNotifier(cfg, email_sender=mail_sender)
    try:
        notifier.handle_mqtt("bft/v1/lab01/fr01/det/alarm", _signed_custom_alarm(seq=1, ts=NOW_MS), now_ms=NOW_MS)
        raise AssertionError("UnexpectedCrash가 발생해야 합니다.")
    except UnexpectedCrash:
        pass

    assert not notifier._in_flight
    should_crash["on"] = False
    assert notifier.process_retry_queue(now_ms=NOW_MS + 1_000) == {"sent": 1, "retried": 0, "dropped": 0}
    assert len(sent_mail) == 1


def test_coalesce_disabled_when_setting_is_zero():
    """ALARM_COALESCE_S=0이면 반복 start를 묶지 않고 매번 즉시 발송한다."""
    sent_mail = []
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_COALESCE_S": "0",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    notifier = AlarmNotifier(cfg, email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)))
    topic = "bft/v1/lab01/fr01/det/alarm"
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(module="thermal", seq=1, ts=NOW_MS), now_ms=NOW_MS) == "sent"
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(module="thermal", seq=2, ts=NOW_MS + 120_000), now_ms=NOW_MS + 120_000) == "sent"
    assert len(sent_mail) == 2


def test_queue_overflow_preserves_first_alarm_and_drops_summary_then_repeats(tmp_path, monkeypatch):
    """#109: 대기열 한도 초과 시 첫 경보와 _in_flight는 남기고 요약→중간 반복 순으로 버린다."""
    import dashboard.notifier as notifier_mod

    monkeypatch.setattr(notifier_mod, "MAX_QUEUE_ITEMS", 3)
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01,fr02",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "BFT_KEY_LAB01_FR02_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(tmp_path / "alarm_state.json"),
        "ALARM_QUEUE_PATH": str(tmp_path / "alarm_retry_queue.json"),
        "ALARM_COALESCE_S": "600",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    notifier = AlarmNotifier(
        cfg,
        email_sender=lambda c, subj, txt: (_ for _ in ()).throw(OSError("smtp down")),
    )
    t0 = NOW_MS
    t_fr1 = "bft/v1/lab01/fr01/det/alarm"
    t_fr2 = "bft/v1/lab01/fr02/det/alarm"

    # 1) fr01/thermal 첫 경보 (seq=1)
    assert notifier.handle_mqtt(t_fr1, _signed_custom_alarm(module="thermal", seq=1, ts=t0), now_ms=t0) == "send_failed"
    # 2) fr01/thermal 반복 (seq=2) → summary 적재
    assert notifier.handle_mqtt(t_fr1, _signed_custom_alarm(module="thermal", seq=2, ts=t0 + 60_000), now_ms=t0 + 60_000) == "coalesced"
    # 3) fr01/power_lost 첫 경보 (seq=3) → 3건(한도 도달)
    assert notifier.handle_mqtt(t_fr1, _signed_custom_alarm(module="power_lost", seq=3, ts=t0 + 90_000), now_ms=t0 + 90_000) == "send_failed"
    assert notifier.pending_retries() == 3

    # 4) fr01/thermal 다음 창 반복 경보(seq=4) → 4건째 추가 시 summary가 먼저 버려져야 함
    assert notifier.handle_mqtt(t_fr1, _signed_custom_alarm(module="thermal", seq=4, ts=t0 + 700_000), now_ms=t0 + 700_000) == "send_failed"
    kinds = [(it["id"], it["module"], it["kind"], it["seq"]) for it in notifier._queue]
    assert len(kinds) == 3
    assert ("lab01/fr01/det", "thermal", "summary", 1) not in kinds
    assert ("lab01/fr01/det", "thermal", "alarm", 1) in kinds
    assert ("lab01/fr01/det", "power_lost", "alarm", 3) in kinds

    # 5) fr02/thermal 첫 경보(seq=1) 추가 → 중간 반복(seq=4)이 버려지고 첫 경보 3개가 모두 남는다.
    assert notifier.handle_mqtt(t_fr2, _signed_custom_alarm(node_id="lab01/fr02/det", module="thermal", seq=1, ts=t0 + 720_000), now_ms=t0 + 720_000) == "send_failed"
    kinds2 = {(it["id"], it["module"], it["seq"]) for it in notifier._queue}
    assert kinds2 == {
        ("lab01/fr01/det", "thermal", 1),
        ("lab01/fr01/det", "power_lost", 3),
        ("lab01/fr02/det", "thermal", 1),
    }
    assert notifier._dropped["email"] == 2

    # 전송 중(_in_flight) 항목은 한도 초과 시에도 절대 버려지지 않는다.
    all_keys = {notifier_mod._item_key(it) for it in notifier._queue}
    kept, dropped = notifier_mod._trim_queue(
        notifier._queue + [{
            "id": "lab01/fr02/det", "boot": 1, "seq": 9, "ts": t0 + 800_000,
            "channel": "email", "kind": "summary", "module": "thermal",
            "subject": "s", "text": "t", "attempts": 0, "created_ms": t0 + 800_000, "next_retry_ms": t0 + 800_000,
        }],
        in_flight=all_keys,
        max_items=3,
    )
    assert len(kept) == 3
    assert len(dropped) == 1 and dropped[0]["seq"] == 9


def test_queue_overflow_on_restart_load_and_recovery_notice(tmp_path, monkeypatch):
    """#109: 재시작 로드 때도 동일 규칙으로 첫 경보를 남기고, 복구 시 '장애 중 N건 생략'을 1회 알린다."""
    import dashboard.notifier as notifier_mod

    monkeypatch.setattr(notifier_mod, "MAX_QUEUE_ITEMS", 2)
    queue_file = tmp_path / "alarm_retry_queue.json"
    state_file = tmp_path / "alarm_state.json"
    raw_items = [
        {"id": "lab01/fr01/det", "boot": 1, "seq": 1, "ts": NOW_MS, "channel": "email",
         "kind": "alarm", "module": "thermal", "subject": "first", "text": "first",
         "attempts": 1, "created_ms": NOW_MS, "next_retry_ms": NOW_MS},
        {"id": "lab01/fr01/det", "boot": 1, "seq": 1, "ts": NOW_MS + 600_000, "channel": "email",
         "kind": "summary", "module": "thermal", "subject": "sum", "text": "sum",
         "attempts": 0, "created_ms": NOW_MS + 600_000, "next_retry_ms": NOW_MS},
        {"id": "lab01/fr01/det", "boot": 1, "seq": 2, "ts": NOW_MS + 700_000, "channel": "email",
         "kind": "alarm", "module": "thermal", "subject": "rep", "text": "rep",
         "attempts": 1, "created_ms": NOW_MS + 700_000, "next_retry_ms": NOW_MS},
        {"id": "lab01/fr01/det", "boot": 1, "seq": 3, "ts": NOW_MS + 800_000, "channel": "email",
         "kind": "alarm", "module": "power_lost", "subject": "pl", "text": "pl",
         "attempts": 1, "created_ms": NOW_MS + 800_000, "next_retry_ms": NOW_MS},
    ]
    queue_file.write_text(json.dumps(raw_items), encoding="utf-8")

    env = {
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "ALARM_STATE_PATH": str(state_file),
        "ALARM_QUEUE_PATH": str(queue_file),
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    }
    sent_mail = []
    mail_ok = {"ready": False}

    def mail_sender(c, subj, txt):
        if not mail_ok["ready"]:
            raise OSError("still down")
        sent_mail.append((subj, txt))

    notifier = AlarmNotifier(load_config(env), email_sender=mail_sender)
    # 요약과 중간 반복(seq=2)이 버려지고 두 첫 경보(seq=1 thermal, seq=3 power_lost)가 남아야 한다.
    assert {(it["module"], it["seq"]) for it in notifier._queue} == {("thermal", 1), ("power_lost", 3)}
    assert notifier._dropped == {"email": 2}
    dropped_file = tmp_path / "alarm_retry_queue.dropped.json"
    assert dropped_file.exists()

    # 재시작 뒤에도 생략 건수가 유지된다.
    notifier2 = AlarmNotifier(load_config(env), email_sender=mail_sender)
    assert notifier2._dropped == {"email": 2}

    # 복구 시 대기 중인 첫 경보 2건 + "장애 중 2건 생략" 안내 1건이 발송되고, 재호출 시 중복 없음
    mail_ok["ready"] = True
    res = notifier2.process_retry_queue(now_ms=NOW_MS + 900_000)
    assert res["sent"] == 2
    assert len(sent_mail) == 3
    assert any("장애 중 2건 생략" in subj for subj, _ in sent_mail)
    assert not dropped_file.exists()
    assert notifier2.process_retry_queue(now_ms=NOW_MS + 910_000) == {"sent": 0, "retried": 0, "dropped": 0}
    assert len(sent_mail) == 3


def test_coalesce_boundary_exact_window_end_starts_new_window(tmp_path):
    """반복 묶기 창 판정이 < (미만)이므로 창 끝 정각에 온 start는 새 창으로 시작한다."""
    sent_mail = []
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(tmp_path / "alarm_state.json"),
        "ALARM_QUEUE_PATH": str(tmp_path / "alarm_retry_queue.json"),
        "ALARM_COALESCE_S": "600",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    notifier = AlarmNotifier(cfg, email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)))
    t0 = NOW_MS
    topic = "bft/v1/lab01/fr01/det/alarm"

    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=1, ts=t0), now_ms=t0) == "sent"
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=2, ts=t0 + 120_000), now_ms=t0 + 120_000) == "coalesced"
    # 창 끝 정각(t0 + 600s)에 온 start는 이전 창이 아닌 새 창으로 즉시 발송되어야 한다.
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=3, ts=t0 + 600_000), now_ms=t0 + 600_000) == "sent"
    assert len(sent_mail) == 2
    # 이전 창의 요약은 정확히 1건(2회 발생)만 남아 발송되고 중복 요약이 없다.
    assert notifier.process_retry_queue(now_ms=t0 + 600_000) == {"sent": 1, "retried": 0, "dropped": 0}
    assert len(sent_mail) == 3
    assert "10분 안에 2회 발생" in sent_mail[2][0]
    assert notifier.pending_retries() == 0


def test_full_queue_repeat_alarm_sent_has_zero_dropped(tmp_path, monkeypatch):
    """대기열이 가득 찬 상태에서 온 반복 경보가 전송에 성공하면 생략 건수는 0건이고 기존 첫 경보도 유지된다."""
    import dashboard.notifier as notifier_mod

    monkeypatch.setattr(notifier_mod, "MAX_QUEUE_ITEMS", 2)
    queue_file = tmp_path / "alarm_retry_queue.json"
    state_file = tmp_path / "alarm_state.json"
    dropped_file = tmp_path / "alarm_retry_queue.dropped.json"
    raw_items = [
        {"id": "lab01/fr01/det", "boot": 1, "seq": 1, "ts": NOW_MS, "channel": "email",
         "kind": "alarm", "module": "thermal", "subject": "first-th", "text": "first-th",
         "attempts": 1, "created_ms": NOW_MS, "next_retry_ms": NOW_MS + 60_000},
        {"id": "lab01/fr01/det", "boot": 1, "seq": 2, "ts": NOW_MS + 10_000, "channel": "email",
         "kind": "alarm", "module": "power_lost", "subject": "first-pl", "text": "first-pl",
         "attempts": 1, "created_ms": NOW_MS + 10_000, "next_retry_ms": NOW_MS + 60_000},
    ]
    queue_file.write_text(json.dumps(raw_items), encoding="utf-8")

    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(state_file),
        "ALARM_QUEUE_PATH": str(queue_file),
        "ALARM_COALESCE_S": "0",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    sent_mail = []
    notifier = AlarmNotifier(cfg, email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)))
    topic = "bft/v1/lab01/fr01/det/alarm"
    t_repeat = NOW_MS + 20_000

    res = notifier.handle_mqtt(topic, _signed_custom_alarm(module="thermal", seq=3, ts=t_repeat), now_ms=t_repeat)
    assert res == "sent"
    assert len(sent_mail) == 1
    assert notifier._dropped == {}
    assert not dropped_file.exists()
    assert {(it["module"], it["seq"]) for it in notifier._queue} == {("thermal", 1), ("power_lost", 2)}
    assert notifier._in_flight == set()


def test_drop_notice_failure_backs_off_exponentially(tmp_path):
    """채널이 죽어 있는 동안 생략 안내 재시도 간격이 _backoff_ms()에 따라 지수적으로 늘어난다."""
    queue_file = tmp_path / "alarm_retry_queue.json"
    state_file = tmp_path / "alarm_state.json"
    dropped_file = tmp_path / "alarm_retry_queue.dropped.json"
    dropped_file.write_text(json.dumps({"email": 3}), encoding="utf-8")

    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "ALARM_STATE_PATH": str(state_file),
        "ALARM_QUEUE_PATH": str(queue_file),
        "ALARM_RETRY_BASE_S": "10",
        "ALARM_RETRY_MAX_S": "600",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    attempts = []
    mail_ok = {"ready": False}
    clock = {"now": NOW_MS}

    def mail_sender(c, subj, txt):
        attempts.append((clock["now"], subj))
        if not mail_ok["ready"]:
            raise OSError("still down")

    notifier = AlarmNotifier(cfg, email_sender=mail_sender)
    t0 = NOW_MS

    # 1차 실패 → 다음 시도 t0 + 10s
    clock["now"] = t0
    notifier.process_retry_queue(now_ms=clock["now"])
    assert len(attempts) == 1
    assert "장애 중 3건 생략" in attempts[0][1]

    # 백오프 구간 안에서는 재시도하지 않는다.
    clock["now"] = t0 + 9_999
    notifier.process_retry_queue(now_ms=clock["now"])
    assert len(attempts) == 1

    # 2차 실패 → 다음 시도 (t0 + 10s) + 20s = t0 + 30s
    clock["now"] = t0 + 10_000
    notifier.process_retry_queue(now_ms=clock["now"])
    assert len(attempts) == 2

    clock["now"] = t0 + 29_999
    notifier.process_retry_queue(now_ms=clock["now"])
    assert len(attempts) == 2

    # 3차 실패 → 다음 시도 (t0 + 30s) + 40s = t0 + 70s
    clock["now"] = t0 + 30_000
    notifier.process_retry_queue(now_ms=clock["now"])
    assert len(attempts) == 3

    clock["now"] = t0 + 69_999
    notifier.process_retry_queue(now_ms=clock["now"])
    assert len(attempts) == 3

    # 복구 후 t0 + 70s에 4차 시도 성공 → 생략 건수·백오프 정리
    mail_ok["ready"] = True
    clock["now"] = t0 + 70_000
    notifier.process_retry_queue(now_ms=clock["now"])
    assert len(attempts) == 4
    assert notifier._dropped == {}
    assert notifier._drop_notice_backoff == {}
    assert not dropped_file.exists()


def test_create_mqtt_client_uses_persistent_session_and_fixed_client_id():
    """#209: MQTT 클라이언트는 지속 세션(clean_session=False, MQTT 3.1.1)과 고정 client ID를 사용한다."""
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "MQTT_DASHBOARD": "dummy-pass",
    })
    client = create_mqtt_client(cfg)
    assert client._client_id == MQTT_CLIENT_ID.encode("utf-8")
    assert client._client_id == b"bft-dashboard-bridge"
    assert client._clean_session is False
    assert client._protocol == mqtt.MQTTv311


def test_first_receive_delayed_between_5min_and_24h_and_boundaries(tmp_path):
    """#209: 처음 받은 경보가 5분 초과~24시간 이하면 [지연 전송]으로 보내고, 24시간 초과만 stale로 거부한다."""
    sent_tg = []
    sent_mail = []
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(tmp_path / "alarm_state.json"),
        "ALARM_QUEUE_PATH": str(tmp_path / "alarm_retry_queue.json"),
        "ALARM_COALESCE_S": "0",
        "ALARM_MAX_AGE_MS": "300000",
        "ALARM_QUEUE_MAX_AGE_S": "86400",
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    notifier = AlarmNotifier(
        cfg,
        telegram_sender=lambda tok, cid, txt: sent_tg.append(txt),
        email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)),
    )
    topic = "bft/v1/lab01/fr01/det/alarm"

    # 정확히 5분(300,000 ms)은 지연 표시 없이 발송
    assert notifier.handle_mqtt(topic, _signed_alarm(seq=1, ts=NOW_MS - 300_000), now_ms=NOW_MS) == "sent"
    assert DELAYED_PREFIX not in sent_mail[-1][0]
    assert DELAYED_PREFIX not in sent_tg[-1]

    # 5분 + 1ms는 [지연 전송] + 이미 끝난 경보일 수 있음 안내와 함께 발송
    assert notifier.handle_mqtt(topic, _signed_alarm(seq=2, ts=NOW_MS - 300_001), now_ms=NOW_MS) == "sent"
    assert sent_mail[-1][0].count(DELAYED_PREFIX) == 1
    assert sent_mail[-1][1].count(DELAYED_PREFIX) == 1
    assert sent_tg[-1].count(DELAYED_PREFIX) == 1
    assert "5분 지연 전송" in sent_tg[-1]
    assert DELAYED_ENDED_NOTE in sent_tg[-1]

    # 정확히 24시간(86,400,000 ms)은 허용 및 [지연 전송]
    assert notifier.handle_mqtt(topic, _signed_alarm(seq=3, ts=NOW_MS - 86_400_000), now_ms=NOW_MS) == "sent"
    assert sent_mail[-1][0].count(DELAYED_PREFIX) == 1
    assert "1440분 지연 전송" in sent_tg[-1]

    # 24시간 + 1ms는 stale로 거부
    assert notifier.handle_mqtt(topic, _signed_alarm(seq=4, ts=NOW_MS - 86_400_001), now_ms=NOW_MS) == "stale"

    # 지연 경보에서도 서명 오류·replay·future 검사는 그대로 거부된다.
    bad_sig = _signed_alarm(seq=5, ts=NOW_MS - 600_000, mac_bytes=bytes.fromhex("11" * 32))
    assert notifier.handle_mqtt(topic, bad_sig, now_ms=NOW_MS) == "auth_fail"
    assert notifier.handle_mqtt(topic, _signed_alarm(seq=3, ts=NOW_MS - 86_400_000), now_ms=NOW_MS) == "replay"
    assert notifier.handle_mqtt(topic, _signed_alarm(seq=6, ts=NOW_MS + 10_000), now_ms=NOW_MS) == "future"
    assert len(sent_tg) == 3 and len(sent_mail) == 3


def test_delayed_first_receive_retry_and_helper_never_double_prefix(tmp_path):
    """#209: 첫 수신이 지연된 경보가 실패 후 재시도되어도 [지연 전송] 표시가 두 번 붙지 않는다."""
    once_s, once_t = _format_delayed_message("[제목]", "본문", 600_000)
    twice_s, twice_t = _format_delayed_message(once_s, once_t, 900_000)
    assert once_s == twice_s and once_t == twice_t
    assert twice_s.count(DELAYED_PREFIX) == 1
    assert twice_t.count(DELAYED_PREFIX) == 1

    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(tmp_path / "alarm_state.json"),
        "ALARM_QUEUE_PATH": str(tmp_path / "alarm_retry_queue.json"),
        "ALARM_RETRY_BASE_S": "10",
        "ALARM_MAX_AGE_MS": "300000",
        "ALARM_QUEUE_MAX_AGE_S": "86400",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    sent_mail = []
    mail_ok = {"ready": False}

    def mail_sender(c, subj, txt):
        if not mail_ok["ready"]:
            raise OSError("smtp down")
        sent_mail.append((subj, txt))

    notifier = AlarmNotifier(cfg, email_sender=mail_sender)
    topic = "bft/v1/lab01/fr01/det/alarm"
    ts_2h_ago = NOW_MS - 7_200_000
    assert notifier.handle_mqtt(topic, _signed_alarm(seq=1, ts=ts_2h_ago), now_ms=NOW_MS) == "send_failed"

    mail_ok["ready"] = True
    assert notifier.process_retry_queue(now_ms=NOW_MS + 10_000) == {"sent": 1, "retried": 0, "dropped": 0}
    assert len(sent_mail) == 1
    subj, body = sent_mail[0]
    assert subj.count(DELAYED_PREFIX) == 1
    assert body.count(DELAYED_PREFIX) == 1
    assert DELAYED_ENDED_NOTE in body
    assert "120분 지연 전송" in body


def test_delayed_burst_coalesces_and_marks_summary_delayed(tmp_path):
    """#209: 밀린 start 여러 건이 한꺼번에 오면 첫 건은 바로, 나머지는 지연 표시가 포함된 요약으로 간다."""
    sent_mail = []
    mail_ok = {"ready": True}
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(tmp_path / "alarm_state.json"),
        "ALARM_QUEUE_PATH": str(tmp_path / "alarm_retry_queue.json"),
        "ALARM_COALESCE_S": "600",
        "ALARM_RETRY_BASE_S": "10",
        "ALARM_MAX_AGE_MS": "300000",
        "ALARM_QUEUE_MAX_AGE_S": "86400",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })

    def mail_sender(c, subj, txt):
        if not mail_ok["ready"]:
            raise OSError("smtp down")
        sent_mail.append((subj, txt))

    notifier = AlarmNotifier(cfg, email_sender=mail_sender)
    topic = "bft/v1/lab01/fr01/det/alarm"
    t_first = NOW_MS - 7_200_000  # 2시간 전

    # 밀린 start 3건이 재접속 시각 NOW_MS에 한꺼번에 도착
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=1, ts=t_first), now_ms=NOW_MS) == "sent"
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=2, ts=t_first + 60_000), now_ms=NOW_MS) == "coalesced"
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=3, ts=t_first + 120_000), now_ms=NOW_MS) == "coalesced"

    # 첫 건은 즉시 [지연 전송]으로 발송됨
    assert len(sent_mail) == 1
    assert sent_mail[0][0].startswith(DELAYED_PREFIX)
    assert sent_mail[0][0].count(DELAYED_PREFIX) == 1
    assert DELAYED_ENDED_NOTE in sent_mail[0][1]

    # 창 끝(NOW_MS + 600s)에 요약 전송 실패 후 10분 뒤 재시도해도 [지연 전송]이 한 번만 붙는다.
    mail_ok["ready"] = False
    assert notifier.process_retry_queue(now_ms=NOW_MS + 600_000) == {"sent": 0, "retried": 1, "dropped": 0}
    mail_ok["ready"] = True
    assert notifier.process_retry_queue(now_ms=NOW_MS + 1_200_000) == {"sent": 1, "retried": 0, "dropped": 0}

    assert len(sent_mail) == 2
    sum_subj, sum_body = sent_mail[1]
    assert sum_subj.startswith(DELAYED_PREFIX)
    assert sum_subj.count(DELAYED_PREFIX) == 1
    assert "연결이 끊긴 동안 3회 발생" in sum_subj
    assert "10분 안에" not in sum_subj
    assert "연결이 끊긴 동안 3회 발생" in sum_body
    assert "10분 안에" not in sum_body
    assert sum_body.count(DELAYED_PREFIX) == 1
    assert "120분 지연 전송" in sum_body
    assert DELAYED_ENDED_NOTE in sum_body
    assert notifier.pending_retries() == 0


def test_delayed_window_does_not_delay_fresh_alarm_and_preserves_delayed_summary(tmp_path):
    """#210 리뷰: 지연 경보로 열린 묶음 창은 새 경보를 묶지 않고, 지연 요약도 유실하지 않는다."""
    sent_mail = []
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(tmp_path / "alarm_state.json"),
        "ALARM_QUEUE_PATH": str(tmp_path / "alarm_retry_queue.json"),
        "ALARM_COALESCE_S": "600",
        "ALARM_MAX_AGE_MS": "300000",
        "ALARM_QUEUE_MAX_AGE_S": "86400",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    notifier = AlarmNotifier(cfg, email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)))
    topic = "bft/v1/lab01/fr01/det/alarm"
    t_5h_ago = NOW_MS - 5 * 3_600_000
    t_4h_ago = NOW_MS - 4 * 3_600_000

    # 5시간 전·4시간 전 지연 경보 수신: 첫 건은 지연 발송, 둘째 건은 지연 요약 적재
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=1, ts=t_5h_ago), now_ms=NOW_MS) == "sent"
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=2, ts=t_4h_ago), now_ms=NOW_MS) == "coalesced"
    assert len(sent_mail) == 1
    assert sent_mail[0][0].startswith(DELAYED_PREFIX)
    assert DELAYED_ENDED_NOTE in sent_mail[0][1]

    # 1분 뒤 실시간 새 start 도착: 묶이지 않고 지연 표시 없이 즉시 발송되어야 한다.
    t_fresh = NOW_MS + 60_000
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=3, ts=t_fresh), now_ms=t_fresh) == "sent"
    assert len(sent_mail) == 2
    fresh_subj, fresh_body = sent_mail[1]
    assert DELAYED_PREFIX not in fresh_subj
    assert DELAYED_PREFIX not in fresh_body
    assert DELAYED_ENDED_NOTE not in fresh_body

    # 창 끝(NOW_MS + 600s)에 밀려 있던 지연 요약은 유실 없이 "연결이 끊긴 동안 2회 발생"으로 발송
    assert notifier.process_retry_queue(now_ms=NOW_MS + 600_000) == {"sent": 1, "retried": 0, "dropped": 0}
    assert len(sent_mail) == 3
    sum_subj, sum_body = sent_mail[2]
    assert sum_subj.startswith(DELAYED_PREFIX)
    assert "연결이 끊긴 동안 2회 발생" in sum_subj
    assert "10분 안에" not in sum_subj
    assert DELAYED_ENDED_NOTE in sum_body
    assert notifier.pending_retries() == 0


def test_fresh_window_summary_not_polluted_by_delayed_alarm(tmp_path):
    """#210 리뷰: 실시간 경보 창에 지연 경보가 끼어도 실시간 요약에는 지연·종료 안내가 붙지 않는다."""
    sent_mail = []
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(tmp_path / "alarm_state.json"),
        "ALARM_QUEUE_PATH": str(tmp_path / "alarm_retry_queue.json"),
        "ALARM_COALESCE_S": "600",
        "ALARM_MAX_AGE_MS": "300000",
        "ALARM_QUEUE_MAX_AGE_S": "86400",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    notifier = AlarmNotifier(cfg, email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)))
    topic = "bft/v1/lab01/fr01/det/alarm"
    t0 = NOW_MS

    # 실시간 경보 1건 (즉시 발송, 실시간 창 개설)
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=1, ts=t0), now_ms=t0) == "sent"
    # 창 안에 지연 경보(10분 전) 1건 도착 → 실시간 창에 섞이지 않고 즉시 지연 발송
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=2, ts=t0 - 600_000), now_ms=t0 + 60_000) == "sent"
    # 실시간 경보 1건 추가 → 실시간 창에 묶임
    assert notifier.handle_mqtt(topic, _signed_custom_alarm(seq=3, ts=t0 + 120_000), now_ms=t0 + 120_000) == "coalesced"

    assert len(sent_mail) == 2
    assert DELAYED_PREFIX not in sent_mail[0][0]
    assert sent_mail[1][0].startswith(DELAYED_PREFIX)
    assert DELAYED_ENDED_NOTE in sent_mail[1][1]

    # 창 끝(t0 + 600s)에 실시간 요약은 "10분 안에 2회 발생"이며 지연·종료 안내가 없다.
    assert notifier.process_retry_queue(now_ms=t0 + 600_000) == {"sent": 1, "retried": 0, "dropped": 0}
    assert len(sent_mail) == 3
    fresh_sum_subj, fresh_sum_body = sent_mail[2]
    assert "10분 안에 2회 발생" in fresh_sum_subj
    assert "연결이 끊긴 동안" not in fresh_sum_subj
    assert DELAYED_PREFIX not in fresh_sum_subj
    assert DELAYED_PREFIX not in fresh_sum_body
    assert DELAYED_ENDED_NOTE not in fresh_sum_body
    assert notifier.pending_retries() == 0


def test_delayed_start_followed_by_end_sends_start_once_with_ended_note(tmp_path):
    """#209: 꺼진 동안 start 뒤에 end까지 난 경우에도 start 알림은 [지연 전송]으로 한 번 간다."""
    sent_tg = []
    sent_mail = []
    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "BFT_KEY_LAB01_FR01_DET": SAMPLE_MAC_HEX,
        "ALARM_STATE_PATH": str(tmp_path / "alarm_state.json"),
        "ALARM_QUEUE_PATH": str(tmp_path / "alarm_retry_queue.json"),
        "TELEGRAM_BOT_TOKEN": "dummy-bot",
        "TELEGRAM_CHAT_ID": "12345",
        "SMTP_HOST": "smtp.local",
        "ALERT_EMAIL_FROM": "from@local",
        "ALERT_EMAIL_TO": "to@local",
    })
    notifier = AlarmNotifier(
        cfg,
        telegram_sender=lambda tok, cid, txt: sent_tg.append(txt),
        email_sender=lambda c, subj, txt: sent_mail.append((subj, txt)),
    )
    topic = "bft/v1/lab01/fr01/det/alarm"
    t_start = NOW_MS - 3_600_000  # 1시간 전
    t_end = t_start + 300_000     # 5분 뒤 종료

    assert notifier.handle_mqtt(topic, _signed_alarm(event="start", seq=1, ts=t_start), now_ms=NOW_MS) == "sent"
    assert notifier.handle_mqtt(topic, _signed_alarm(event="end", seq=2, ts=t_end), now_ms=NOW_MS) == "ignored_non_start"
    # 동일 start 재전달은 replay로 차단
    assert notifier.handle_mqtt(topic, _signed_alarm(event="start", seq=1, ts=t_start), now_ms=NOW_MS) == "replay"

    assert len(sent_tg) == 1 and len(sent_mail) == 1
    assert sent_mail[0][0].startswith(DELAYED_PREFIX)
    assert sent_tg[0].startswith(DELAYED_PREFIX)
    assert "60분 지연 전송" in sent_tg[0]
    assert DELAYED_ENDED_NOTE in sent_tg[0]
    assert DELAYED_ENDED_NOTE in sent_mail[0][1]
