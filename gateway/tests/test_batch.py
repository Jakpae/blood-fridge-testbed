"""SQLite 대기열에서 HTTP 요청과 오류별 처리 결과를 확인한다."""
import json
from contextlib import nullcontext
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest

from collector import main


@pytest.fixture
def queue(monkeypatch):
    monkeypatch.setattr(main, "BATCH_SIZE", 500)
    db = main.Collector(":memory:", {}).db
    monkeypatch.setenv("INFLUX_WRITE_TOKEN", "test-only")
    yield db
    db.close()


def fill(db, roles):
    with db:
        for seq, role in enumerate(roles):
            node = f"lab01/fr01/{role}"
            body = dict(id=node, boot=1, seq=seq, ts=seq * 10000, v={"T": 4.12})
            db.execute("INSERT INTO pending(topic,body) VALUES (?,?)",
                       (f"bft/v1/{node}/tele", json.dumps(body)))


def capture(monkeypatch, status):
    calls = []

    def request(req, timeout):
        assert req.get_header("Authorization") == "Token test-only"
        bucket = parse_qs(urlsplit(req.full_url).query)["bucket"][0]
        lines = req.data.decode().splitlines()
        seqs = [int(line.rsplit(" ", 1)[1]) // 10000 for line in lines]
        calls.append((bucket, seqs))
        code = status(bucket, seqs)
        if code:
            raise HTTPError(req.full_url, code, "test-only", {}, None)
        return nullcontext()

    monkeypatch.setattr(main, "urlopen", request)
    return calls


def pending(db):
    return db.execute("SELECT rowid,failed FROM pending ORDER BY rowid").fetchall()


def test_limit_and_bucket_order(queue, monkeypatch):
    n = main.BATCH_SIZE
    fill(queue, ["env", "gt"] * (n // 2) + ["pwr"])
    calls = capture(monkeypatch, lambda *_: None)
    assert main.deliver(queue)
    assert calls == [("tele", list(range(0, n, 2))), ("gt", list(range(1, n, 2)))]
    assert pending(queue) == [(n + 1, None)]
    assert main.deliver(queue)
    assert calls[-1] == ("tele", [n])
    assert not main.deliver(queue)


def test_only_bad_batch_retried_individually(queue, monkeypatch):
    fill(queue, ["env", "gt", "env", "gt", "pwr"])
    calls = capture(monkeypatch, lambda bucket, seqs: 400 if 2 in seqs else None)
    main.deliver(queue)
    assert calls == [("tele", [0, 2, 4]), ("tele", [0]), ("tele", [2]),
                     ("tele", [4]), ("gt", [1, 3])]
    assert pending(queue) == [(3, 400)]
    assert not main.deliver(queue)


@pytest.mark.parametrize("code,reason", [(401, "인증 실패"), (403, "쓰기 권한"), (503, "")])
def test_http_retry(queue, monkeypatch, capsys, code, reason):
    fill(queue, ["gt", "env", "env"])
    calls = capture(monkeypatch, lambda bucket, seqs: code if bucket == "tele" else None)
    with pytest.raises(HTTPError):
        main.deliver(queue)
    assert calls == [("gt", [0]), ("tele", [1, 2])]
    assert pending(queue) == [(2, None), (3, None)]
    log = capsys.readouterr().out
    assert "test-only" not in log
    if reason:
        assert str(code) in log and reason in log and "tele" in log
    else:
        assert not log


@pytest.mark.parametrize("code", [413, 422])
def test_isolate_rejected_point(queue, monkeypatch, code):
    fill(queue, ["env"] * 4)
    calls = capture(monkeypatch, lambda bucket, seqs: code if 3 in seqs else None)
    main.deliver(queue)
    assert calls[1] == ("tele", [0, 1])
    assert pending(queue) == [(4, code)]


def test_invalid_json_and_interrupted_retry(queue, monkeypatch):
    fill(queue, ["env"] * 4)
    with queue:
        queue.execute("UPDATE pending SET body='{' WHERE rowid=1")
    capture(monkeypatch, lambda bucket, seqs: 400 if len(seqs) > 1 else 503 if seqs == [2] else None)
    with pytest.raises(HTTPError):
        main.deliver(queue)
    assert pending(queue) == [(1, -1), (3, None), (4, None)]


def test_invalid_shape_does_not_block_queue(queue, monkeypatch):
    fill(queue, ["env", "env"])
    with queue:
        queue.execute("UPDATE pending SET body='{}' WHERE rowid=1")
    calls = capture(monkeypatch, lambda *_: None)
    main.deliver(queue)
    assert pending(queue) == [(1, -1)]
    assert calls == [("tele", [1])]


def test_poll_only_when_idle(queue, monkeypatch):
    monkeypatch.setattr(main, "POLL_MS", 250)
    monkeypatch.setattr(main.sqlite3, "connect", lambda _: queue)
    fill(queue, ["env"])
    capture(monkeypatch, lambda *_: None)
    calls = []

    def stop(seconds):
        calls.append(seconds)
        raise StopIteration

    monkeypatch.setattr(main.time, "sleep", stop)
    with pytest.raises(StopIteration):
        main.drain(":memory:")
    assert calls == [0.25] and not pending(queue)
