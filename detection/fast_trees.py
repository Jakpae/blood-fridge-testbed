"""학습된 HistGradientBoostingRegressor를 몇 줄씩 자주 부를 때 빠르게 계산한다. 결과는 원래 모델과 같다.

탐지 엔진은 1분을 판정할 때 열모델을 30번 차례로 굴린다. scikit-learn의 predict()는 부를 때마다 입력 검사와
트리별 반복에 2~3 ms를 써서, 처리 시간의 대부분이 계산이 아니라 호출 준비였다. 여기서는 모든 트리를 한 배열로
펴 두고 한꺼번에 내려간다. 모델을 다시 학습하거나 바꾸지 않는다.
"""
from __future__ import annotations

import copy

import numpy as np

MAX_ROWS = 256      # 이보다 많은 줄은 원래 모델이 더 빠르다


class FlatTrees:
    def __init__(self, model):
        self.model = model
        nodes = [p.nodes for (p,) in model._predictors]        # 출력이 하나인 회귀만 다룬다
        sizes = [len(n) for n in nodes]
        a, self.root = np.concatenate(nodes), np.cumsum([0, *sizes[:-1]])
        if a["is_categorical"].any():
            raise ValueError("범주형 분기는 다루지 않는다")
        offset, leaf, me = np.repeat(self.root, sizes), a["is_leaf"].astype(bool), np.arange(len(a))
        # 잎은 자기 자신을 가리키게 해서, 깊이가 다른 트리도 같은 횟수만큼 내려간다
        self.feature = np.where(leaf, 0, a["feature_idx"]).astype(np.intp)
        self.threshold = np.where(leaf, np.inf, a["num_threshold"])
        self.nan_left = a["missing_go_to_left"].astype(bool)
        self.left = np.where(leaf, me, a["left"] + offset)
        self.right = np.where(leaf, me, a["right"] + offset)
        self.value, self.depth = a["value"].astype(float), int(a["depth"].max())
        self.base = float(np.ravel(model._baseline_prediction)[0])

    def predict(self, X):
        X = np.asarray(X, float)
        if len(X) > MAX_ROWS:
            return self.model.predict(X)
        has_nan = np.isnan(X).any()
        row = np.arange(len(X))[:, None]
        i = np.broadcast_to(self.root, (len(X), len(self.root)))
        for _ in range(self.depth):
            x = X[row, self.feature[i]]
            go = x <= self.threshold[i]
            if has_nan:
                go = np.where(np.isnan(x), self.nan_left[i], go)
            i = np.where(go, self.left[i], self.right[i])
        return self.base + self.value[i].sum(axis=1)


def _probe(flat, n_features):
    """분기 기준값 근처에서 뽑은 확인용 입력. 결측도 섞는다."""
    rng = np.random.default_rng(0)
    split = np.isfinite(flat.threshold)
    X = np.zeros((64, n_features))
    for k in range(n_features):
        t = flat.threshold[split & (flat.feature == k)]
        if len(t):
            X[:, k] = rng.choice(t, 64) + rng.choice([-1e-6, 0.0, 1e-6], 64)
    X[rng.random(X.shape) < 0.05] = np.nan
    return X


def speed_up(owner, name):
    """owner.name에 든 트리 모델을 FlatTrees로 바꾼 얕은 복사본을 돌려준다. 원본은 바꾸지 않는다.

    scikit-learn의 비공개 속성을 읽으므로, 형식이 다르거나 확인용 입력에서 값이 다르면 원래 모델을 그대로 쓴다."""
    model = getattr(owner, name, None)
    try:
        flat = FlatTrees(model)
        X = _probe(flat, model.n_features_in_)
        if not np.allclose(flat.predict(X), model.predict(X), rtol=0, atol=1e-9):
            return owner
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return owner
    fast = copy.copy(owner)
    setattr(fast, name, flat)
    return fast
