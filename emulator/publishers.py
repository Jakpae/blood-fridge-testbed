"""발행 대상: MQTT 브로커, 표준출력(JSON Lines), 테스트용 메모리 수집."""
from __future__ import annotations

import json
import sys
import threading

from .envelope import TOPIC_PREFIX
from .keys import read_env_file


def _nid_of(topic: str) -> str:
    # bft/v1/{site}/{fridge}/{node}/{kind}
    parts = topic[len(TOPIC_PREFIX) + 1:].split("/")
    return "/".join(parts[:3])


def mqtt_credentials(auth: dict, fridge: str, node: str):
    """(사용자, 비밀번호) 또는 None."""
    pw = auth.get(f"MQTT_{fridge.upper()}_{node.upper()}")
    if pw:
        return f"{fridge}-{node}", pw
    pw = auth.get(f"MQTT_{node.upper()}")
    if pw:
        return node, pw
    return None


class CollectPublisher:
    def __init__(self):
        self.messages = []

    def publish(self, msg):
        self.messages.append(msg)

    def flush(self):
        pass


class StdoutPublisher:
    """브로커 없이 확인용. 한 줄에 메시지 하나: {"topic", "retain", "payload"}"""

    def __init__(self, stream=sys.stdout):
        self.stream = stream

    def publish(self, msg):
        self.stream.write(json.dumps({"topic": msg.topic, "retain": msg.retain,
                                      "payload": msg.payload.decode("utf-8")}, ensure_ascii=False) + "\n")

    def flush(self):
        self.stream.flush()


def mqtt_client_id(nid):
    """게이트웨이가 계정마다 정한 client ID (#135). pwr·env는 펌웨어와 같고, 에뮬레이터에만 있는 gt는 `emu-`를 붙인다."""
    return ("emu-" if nid.endswith("/gt") else "") + nid.replace("/", "-")


class MqttPublisher:
    """노드마다 MQTT 클라이언트를 하나씩 만든다 (실물처럼 노드별 계정·LWT를 갖도록).

    auth_file은 게이트웨이(#5)의 .env를 그대로 쓴다. 계정 규칙(PR #13 리뷰에서 합의한 안):
      - 냉장고별 계정: 사용자 `{fridge}-{node}` (예: fr01-pwr), 비밀번호 변수 `MQTT_{FRIDGE}_{NODE}`
      - (호환) 냉장고 1대용 계정: 사용자 `{node}`, 비밀번호 변수 `MQTT_{NODE}`
    둘 다 없으면 익명으로 접속한다.

    client ID가 펌웨어와 같으므로 실물 노드와 같은 냉장고 이름으로 동시에 실행하면 서로 연결을 끊는다.
    """

    def __init__(self, fridges, host="localhost", port=1883, tls=False, cafile=None, auth_file=None,
                 keepalive=30, connect_timeout=10.0):
        import paho.mqtt.client as mqtt

        auth = read_env_file(auth_file) if auth_file else {}
        self.clients = {}
        self._pending = []
        self._status = {}       # 노드별 마지막 status (재접속 때 다시 알린다)
        self.reconnects = 0
        for f in fridges:
            for n in f.nodes:
                nid = f.nodes[n].nid
                c = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                                client_id=mqtt_client_id(nid), protocol=mqtt.MQTTv311)
                cred = mqtt_credentials(auth, f.fridge, n)
                if cred:
                    c.username_pw_set(*cred)
                if tls:
                    c.tls_set(ca_certs=cafile)
                c.max_queued_messages_set(0)
                c.will_set(f.status_topic(n), f.status_payload(False, 0), qos=1, retain=True)
                ev, result = threading.Event(), {}

                def on_connect(client, userdata, flags, reason, props, ev=ev, result=result, nid=nid):
                    first = not ev.is_set()
                    result["reason"] = reason
                    ev.set()
                    if not first and not reason.is_failure:
                        # 끊긴 동안 브로커가 LWT(offline)를 retain했으므로 마지막 상태를 다시 알린다.
                        self.reconnects += 1
                        last = self._status.get(nid)
                        if last is not None:
                            client.publish(last.topic, last.payload, qos=last.qos, retain=True)

                c.on_connect = on_connect
                c.connect(host, port, keepalive)
                c.loop_start()
                # CONNACK을 받기 전에 발행하면 연결 실패를 알아채지 못하므로 기다린다.
                if not ev.wait(connect_timeout):
                    raise ConnectionError(f"{nid}: {host}:{port} 브로커 응답 없음")
                if result["reason"].is_failure:
                    raise ConnectionError(f"{nid}: 접속 거부 ({result['reason']})")
                self.clients[nid] = c

    def publish(self, msg):
        if msg.topic.endswith("/status"):
            self._status[_nid_of(msg.topic)] = msg
        info = self.clients[_nid_of(msg.topic)].publish(msg.topic, msg.payload, qos=msg.qos, retain=msg.retain)
        self._pending.append(info)
        if len(self._pending) > 2000:
            # 최대 속도 재생에서 대기열이 끝없이 커지지 않도록 앞쪽이 전송될 때까지 기다린다.
            self._drain(1000)

    def _drain(self, keep=0, timeout=30.0):
        while len(self._pending) > keep:
            info = self._pending.pop(0)
            info.wait_for_publish(timeout=timeout)
            if not info.is_published():
                raise TimeoutError(f"MQTT 전송 확인 실패 (mid={info.mid})")

    def sync(self):
        """보낸 메시지가 모두 브로커에 도착(QoS 1 PUBACK)할 때까지 기다린다."""
        self._drain(0)

    def flush(self):
        try:
            self._drain(0)
        finally:
            self._close()

    def _close(self):
        for c in self.clients.values():
            c.disconnect()
            c.loop_stop()
