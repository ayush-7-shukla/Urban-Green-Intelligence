"""Model factory, hyper-parameter search spaces, ensemble and metrics."""
import numpy as np
from scipy.stats import loguniform, randint, uniform
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import cohen_kappa_score, f1_score, precision_recall_fscore_support
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier

import config as C

SPACES = {
    "RandomForest": dict(
        n_estimators=[200, 300, 400],
        max_depth=[8, 12, 16, 24, None],
        min_samples_leaf=[1, 2, 3, 5, 8],
        max_features=["sqrt", 0.3, 0.5],
        class_weight=["balanced", "balanced_subsample"],
        max_samples=[0.5, 0.7],
    ),
    "XGBoost": dict(
        n_estimators=randint(150, 600),
        learning_rate=loguniform(0.02, 0.2),
        max_depth=randint(3, 9),
        min_child_weight=randint(1, 12),
        subsample=uniform(0.6, 0.4),
        colsample_bytree=uniform(0.5, 0.5),
        reg_lambda=loguniform(0.5, 20),
        reg_alpha=loguniform(1e-3, 2),
        gamma=uniform(0, 2),
    ),
}


def to_py(params):
    """numpy scalars -> plain Python (so params can be saved as JSON / JSONB)."""
    out = {}
    for k, v in params.items():
        out[k] = v.item() if isinstance(v, np.generic) else v
    return out


class SoftVote:
    """Average of predicted probabilities from several fitted classifiers."""

    def __init__(self, members):
        self.members = members
        self.classes_ = members[0].classes_

    def predict_proba(self, X):
        return np.mean([m.predict_proba(X) for m in self.members], axis=0)

    def predict(self, X):
        return self.classes_[self.predict_proba(X).argmax(axis=1)]


def fit_model(name, params, X, y, seed=C.SEED):
    """Fit one model. Class imbalance is handled inside (class_weight / balanced sample weights)."""
    if name == "Ensemble":
        return SoftVote([fit_model(n, params[n], X, y, seed) for n in C.MODEL_NAMES])
    if name == "RandomForest":
        m = RandomForestClassifier(**params, n_jobs=-1, random_state=seed)
        return m.fit(X, y)
    if name == "XGBoost":
        m = XGBClassifier(**params, objective="multi:softprob", tree_method="hist",
                          eval_metric="mlogloss", n_jobs=-1, random_state=seed)
        return m.fit(X, y, sample_weight=compute_sample_weight("balanced", y))
    raise ValueError(name)


def metrics(y_true, y_pred):
    """The four metrics the synopsis names, plus ordinal-aware ones (risk classes are ordered:
    calling a 'Very High' zone 'Low' is a worse mistake than calling it 'High')."""
    y_true, y_pred = np.asarray(y_true).astype(int), np.asarray(y_pred).astype(int)
    p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, average="macro", zero_division=0)
    per_class_f1 = f1_score(y_true, y_pred, average=None, labels=[0, 1, 2, 3], zero_division=0)
    per_class_recall = precision_recall_fscore_support(y_true, y_pred, labels=[0, 1, 2, 3], zero_division=0)[1]
    return {
        "accuracy": float((y_true == y_pred).mean()),
        "precision_macro": float(p),
        "recall_macro": float(r),
        "f1_macro": float(f),
        "f1_weighted": float(f1_score(y_true, y_pred, average="weighted", zero_division=0)),
        "kappa_quadratic": float(cohen_kappa_score(y_true, y_pred, weights="quadratic")),
        "within_one_class": float((np.abs(y_true - y_pred) <= 1).mean()),
        "recall_very_high": float(per_class_recall[3]),
        "f1_per_class": {lab: float(v) for lab, v in zip(C.RISK_LABELS, per_class_f1)},
    }
