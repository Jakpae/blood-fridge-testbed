"""빠른 트리 계산이 원래 모델과 같은 값을 내는지 확인한다."""
import numpy as np
import pytest

import detection.engine as engine
from detection.fast_trees import MAX_ROWS, FlatTrees, _probe, speed_up
from detection.tests.test_engine_regression import episode, stream


@pytest.mark.parametrize("part,name", [("thermal", "g"), ("virtual", "m")])
def test_same_prediction(art, part, name):
    model = getattr(art[part], name)
    flat = FlatTrees(model)
    X = _probe(flat, model.n_features_in_)
    assert np.isnan(X).any()
    want = model.predict(X)
    assert np.ptp(want) > 0
    np.testing.assert_allclose(flat.predict(X), want, rtol=0, atol=1e-10)
    np.testing.assert_allclose(flat.predict(X[:1]), want[:1], rtol=0, atol=1e-10)
    many = np.tile(X, (MAX_ROWS // len(X) + 1, 1))
    np.testing.assert_allclose(flat.predict(many), model.predict(many), rtol=0, atol=1e-10)


def test_artifact_is_not_modified(art):
    before = art["thermal"].g
    fast = speed_up(art["thermal"], "g")
    assert isinstance(fast.g, FlatTrees) and art["thermal"].g is before


def test_falls_back_to_original_model(art, monkeypatch):
    """scikit-learn의 내부 형식이 달라졌거나 값이 다르면 원래 모델을 쓴다."""
    monkeypatch.setattr(FlatTrees, "predict", lambda self, X: np.zeros(len(X)))
    assert speed_up(art["thermal"], "g") is art["thermal"]

    class Other:
        g = object()
    other = Other()
    assert speed_up(other, "g") is other
    other.g = None                       # 보정층이 없는 열모델
    assert speed_up(other, "g") is other


def test_engine_output_is_unchanged(art, monkeypatch):
    df = episode("defrost_replay")
    fast = stream(art, df)
    monkeypatch.setattr(engine, "speed_up", lambda owner, name: owner)
    slow = stream(art, df)
    assert [r.alarm for r in fast] == [r.alarm for r in slow] and any(r.alarm for r in fast)
    assert [[(e["event"], e["module"], e["sensors"]) for e in r.events] for r in fast] == \
           [[(e["event"], e["module"], e["sensors"]) for e in r.events] for r in slow]
    np.testing.assert_allclose([r.T_est for r in fast], [r.T_est for r in slow], rtol=0, atol=1e-9)
    for m in fast[0].scores:
        np.testing.assert_allclose([r.scores[m] for r in fast], [r.scores[m] for r in slow], rtol=0, atol=1e-8)
