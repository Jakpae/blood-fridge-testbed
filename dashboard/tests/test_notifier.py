"""det/alarm 서명 검증(docs/interfaces.md v1.1, fail-closed) 및 알림 발송 검증."""
import hashlib
import hmac
import json

from dashboard.__main__ import dispatch_mqtt_message
from dashboard.config import load_config
from dashboard.exporter import StatusStore
from dashboard.notifier import AlarmNotifier, format_alarm_message, verify_alarm_envelope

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

    # 6) stale (5분 = 300,000 ms 초과 거부, 4분 59초는 허용)
    ok_4m59s = _signed_alarm(seq=6, ts=NOW_MS - 299_000)
    assert verify_alarm_envelope(topic, ok_4m59s, verifiers, last, now_ms=NOW_MS)[0] == "ok"
    stale_5m01s = _signed_alarm(seq=7, ts=NOW_MS - 301_000)
    assert verify_alarm_envelope(topic, stale_5m01s, verifiers, last, now_ms=NOW_MS)[0] == "stale"

    # 7) future (+5초 초과 거부)
    future_10s = _signed_alarm(seq=8, ts=NOW_MS + 10_000)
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

    # 시험 모드에서도 재전송과 5분 초과 오래된 경보는 거부한다.
    assert notifier.handle_mqtt(topic, _signed_alarm(event="start", seq=1), now_ms=NOW_MS) == "replay"
    stale = _signed_alarm(event="start", seq=2, ts=NOW_MS - 301_000)
    assert notifier.handle_mqtt(topic, stale, now_ms=NOW_MS) == "stale"
    assert len(sent_tg) == 1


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

    # 새 시퀀스(seq=2)나 탐지기 재부팅(boot=2, seq=0)은 정상 알림 전송
    next_msg = _signed_alarm(event="start", boot=1, seq=2, ts=NOW_MS + 60_000)
    assert notifier2.handle_mqtt(topic, next_msg, now_ms=NOW_MS + 60_000) == "sent"
    reboot_msg = _signed_alarm(event="start", boot=2, seq=0, ts=NOW_MS + 120_000)
    assert notifier2.handle_mqtt(topic, reboot_msg, now_ms=NOW_MS + 120_000) == "sent"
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
