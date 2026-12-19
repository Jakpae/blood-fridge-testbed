"""에뮬레이터 메시지 → DetectorService (MQTT 없이) → det/est, det/alarm."""
import json

from detection.integrity import verify
from detection.service import DetectorService, Signer
from emulator.keys import KeyStore, keygen_lines
from emulator.publishers import CollectPublisher
from emulator.runner import VirtualFridge, run
from emulator.scenario import AttackSpec, build_scenario
from emulator.state import BootCounter

T0 = 1_797_724_800_000
IDS = [f"lab01/fr01/{n}" for n in ("pwr", "env", "gt", "det")]


def test_emulator_to_detector_raises_alarm(art, tmp_path):
    kf = tmp_path / "k.env"
    kf.write_text("\n".join(keygen_lines(IDS)), encoding="utf-8")
    ks = KeyStore(kf)
    # 냉장고 0번 물리값, 공격(offset)은 250분째부터
    df = build_scenario(330, seed=2026, attack=AttackSpec("offset", 250))
    fr = VirtualFridge("lab01", "fr01", df, ks, BootCounter(tmp_path))
    pub = CollectPublisher()
    run([fr], pub, T0, speed=0, log=None)

    out = []
    keys = {i: ks.get(i) for i in IDS[:2]}
    svc = DetectorService(art, "lab01", "fr01", keys, Signer("lab01/fr01/det", ks.get(IDS[3]), 1),
                          publish=lambda t, p, r: out.append((t, p)), clock="message", log=None)
    for m in pub.messages:
        if m.topic.endswith(("pwr/tele", "env/tele")):
            svc.on_message(m.topic, m.payload)
    assert svc.verdicts == {"ok": 2 * 330 * 6}

    est = [(t, p) for t, p in out if t.endswith("/det/est")]
    assert len(est) >= 325          # 마지막 구간은 다음 메시지가 없어서 닫히지 않는다
    det_keys = {IDS[3]: ks.get(IDS[3])}
    last = {}
    for t, p in out:                # 발행 순서대로 검증해야 seq가 증가한다
        code, body = verify(t, p, det_keys, last, clock="message")
        assert code == "ok"
        last[body["id"]] = (body["boot"], body["seq"])
    alarms = [json.loads(json.loads(p)["body"])["v"] for t, p in out if t.endswith("/det/alarm")]
    starts = [a for a in alarms if a["event"] == "start"]
    assert starts, "공격을 넣었는데 경보가 없다"
    first = json.loads(json.loads(est[0][1])["body"])["v"]
    assert set(first) >= {"bin_ts", "T_rep", "T_est", "state", "scores", "alarm"}
    onset_min = (starts[0]["onset_ts"] - T0) // 60_000
    assert 240 <= onset_min <= 260
