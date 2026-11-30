"""Baseline classical ML models on 80-dim MFCC+delta statistics."""

from __future__ import annotations

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC


def train_random_forest(
    X_train: np.ndarray,
    y_train: np.ndarray,
    n_estimators: int = 200,
    seed: int = 42,
) -> RandomForestClassifier:
    """Train Random Forest (200 trees) baseline on 80-dim MFCC features."""
    clf = RandomForestClassifier(
        n_estimators=n_estimators,
        class_weight="balanced",
        random_state=seed,
        n_jobs=-1,
    )
    clf.fit(X_train, y_train)
    return clf


def train_svm_rbf(
    X_train: np.ndarray,
    y_train: np.ndarray,
    c: float = 1.0,
    gamma: str | float = "scale",
    seed: int = 42,
) -> Pipeline:
    """Train StandardScaler + SVM (RBF kernel) baseline on 80-dim MFCC features."""
    clf = Pipeline(
        [
            ("scaler", StandardScaler()),
            (
                "svm",
                SVC(
                    C=c,
                    kernel="rbf",
                    gamma=gamma,
                    class_weight="balanced",
                    probability=True,
                    random_state=seed,
                ),
            ),
        ]
    )
    clf.fit(X_train, y_train)
    return clf
