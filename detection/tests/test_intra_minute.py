"""에뮬레이터 분 안 변동(intra="interp", 센서 잡음)과 10초 표본 손실에서도 탐지가 유지되는지 (#68 리뷰)."""
import json

import numpy as np
import pytest

from detection.service import DetectorService, Signer
from emulator.keys import KeyStore, keygen_lines
from emulator.publishers import CollectPublisher
from emulator.runner import VirtualFridge, run
from emulator.scenario import AttackSpec, build_scenario
from emulator.state import BootCounter

T0 = 1_797_724_800_000
IDS = [f"lab01/fr01/{n}" for n in ("pwr", "env", "gt", "det")]
ATTACK_AT = 250


@pytest.mark.parametrize("loss", [0.0, 0.2])
def test_offset_detected_with_intra_minute_noise_and_loss(art, tmp_path, loss):
    kf = tmp_path / "k.env"
    kf.write_text("\n".join(keygen_lines(IDS)), encoding="utf-8")
    ks = KeyStore(kf)
    df = build_scenario(300, seed=2026, attack=AttackSpec("offset", ATTACK_AT))
    pub = CollectPublisher()
    run([VirtualFridge("lab01", "fr01", df, ks, BootCounter(tmp_path), intra="interp", noise=1.0)],
        pub, T0, speed=0, log=None)
    tele = [(m.topic, m.payload) for m in pub.messages if m.topic.endswith(("pwr/tele", "env/tele"))]
    keep = np.random.default_rng(1).random(len(tele)) >= loss      # 10초 표본을 독립적으로 버린다
    out = []
    svc = DetectorService(art, "lab01", "fr01", {i: ks.get(i) for i in IDS[:2]}, Signer(IDS[3], ks.get(IDS[3]), 1),
                          publish=lambda t, p, r: out.append((t, p)), clock="message", log=None)
    for (t, p), k in zip(tele, keep):
        if k:
            svc.on_message(t, p)
    svc.finish()
    starts = [json.loads(json.loads(p)["body"]) for t, p in out if t.endswith("/det/alarm")]
    starts = [(b["ts"] - T0) // 60_000 - 1 for b in starts if b["v"]["event"] == "start"]
    assert starts and all(m >= ATTACK_AT for m in starts)          # 공격 전 오경보 없음
    assert starts[0] - ATTACK_AT <= 5
