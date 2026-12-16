"""Small 2D CNN for 40x20 log-mel spectrogram coconut maturity classification."""

from __future__ import annotations

import numpy as np
import tensorflow as tf
from sklearn.metrics import f1_score
from sklearn.utils.class_weight import compute_class_weight


def compute_balanced_class_weights(y: np.ndarray, num_classes: int) -> dict[int, float]:
    """Compute balanced class weights for cross-entropy loss."""
    classes = np.arange(num_classes)
    present = np.unique(y)
    weights = compute_class_weight(class_weight="balanced", classes=present, y=y)
    weight_map = {int(c): 1.0 for c in classes}
    for c, w in zip(present, weights):
        weight_map[int(c)] = float(w)
    return weight_map


def build_small_cnn(
    input_shape: tuple[int, int, int] = (40, 20, 1),
    num_classes: int = 3,
    channels: tuple[int, int, int] = (16, 24, 32),
    dropout_rate: float = 0.30,
    learning_rate: float = 1e-3,
    dense_units: int = 32,
    l2_reg: float = 1e-4,
    use_spatial_head: bool = True,
) -> tf.keras.Model:
    """Build 3-block Spatial 2D CNN (Conv3x3 + BN + ReLU + MaxPool, static Reshape, Dense) for ESP32-S3."""
    reg = tf.keras.regularizers.l2(l2_reg) if l2_reg > 0 else None
    inputs = tf.keras.Input(shape=input_shape, name="log_mel_input")
    x = inputs
    for idx, ch in enumerate(channels, start=1):
        x = tf.keras.layers.Conv2D(
            filters=ch,
            kernel_size=(3, 3),
            padding="same",
            use_bias=False,
            kernel_regularizer=reg,
            name=f"conv_{idx}",
        )(x)
        x = tf.keras.layers.BatchNormalization(name=f"bn_{idx}")(x)
        x = tf.keras.layers.ReLU(name=f"relu_{idx}")(x)
        x = tf.keras.layers.MaxPooling2D(pool_size=(2, 2), name=f"pool_{idx}")(x)

    if use_spatial_head:
        flat_dim = int(np.prod(x.shape[1:]))
        # Static Reshape avoids SHAPE/STRIDED_SLICE/PACK ops in TFLite Micro
        x = tf.keras.layers.Reshape((flat_dim,), name="flatten")(x)
        if dropout_rate > 0:
            x = tf.keras.layers.Dropout(dropout_rate, name="dropout_1")(x)
        x = tf.keras.layers.Dense(
            dense_units,
            activation="relu",
            kernel_regularizer=reg,
            name="fc_1",
        )(x)
        if dropout_rate > 0:
            x = tf.keras.layers.Dropout(dropout_rate * 0.5, name="dropout_2")(x)
    else:
        x = tf.keras.layers.GlobalAveragePooling2D(name="gap")(x)
        if dropout_rate > 0:
            x = tf.keras.layers.Dropout(dropout_rate, name="dropout")(x)

    outputs = tf.keras.layers.Dense(num_classes, activation="softmax", name="classifier")(x)

    model = tf.keras.Model(inputs=inputs, outputs=outputs, name="coco_spatial_cnn")
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=learning_rate),
        loss=tf.keras.losses.SparseCategoricalCrossentropy(),
        metrics=["accuracy"],
    )
    return model


class MacroF1EarlyStopping(tf.keras.callbacks.Callback):
    """Evaluate validation macro-F1 each epoch, keep best weights, and stop early."""

    def __init__(
        self,
        X_val: np.ndarray,
        y_val: np.ndarray,
        patience: int = 15,
        restore_best_weights: bool = True,
    ) -> None:
        super().__init__()
        self.X_val = X_val
        self.y_val = y_val
        self.patience = patience
        self.restore_best_weights = restore_best_weights
        self.best_f1 = -1.0
        self.best_loss = float("inf")
        self.best_epoch = 0
        self.wait = 0
        self.best_weights: list[np.ndarray] | None = None

    def on_epoch_end(self, epoch: int, logs: dict | None = None) -> None:
        logs = logs or {}
        probs = self.model.predict(self.X_val, verbose=0)
        preds = np.argmax(probs, axis=1)
        val_f1 = float(f1_score(self.y_val, preds, average="macro", zero_division=0))
        val_loss = float(logs.get("val_loss", float("inf")))
        logs["val_macro_f1"] = val_f1

        improved = (val_f1 > self.best_f1 + 1e-5) or (
            abs(val_f1 - self.best_f1) <= 1e-5 and val_loss < self.best_loss - 1e-5
        )
        if improved:
            self.best_f1 = val_f1
            self.best_loss = val_loss
            self.best_epoch = epoch + 1
            self.wait = 0
            self.best_weights = self.model.get_weights()
        else:
            self.wait += 1
            if self.wait >= self.patience:
                self.model.stop_training = True

    def on_train_end(self, logs: dict | None = None) -> None:
        if self.restore_best_weights and self.best_weights is not None:
            self.model.set_weights(self.best_weights)


def train_cnn(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    num_classes: int = 3,
    channels: tuple[int, int, int] = (8, 16, 32),
    dropout_rate: float = 0.15,
    learning_rate: float = 1e-3,
    batch_size: int = 32,
    epochs: int = 80,
    patience: int = 15,
    seed: int = 42,
) -> tuple[tf.keras.Model, dict[str, list[float]]]:
    """Train the Small 2D CNN with class-weighted cross-entropy and val macro-F1 early stopping."""
    tf.keras.utils.set_random_seed(seed)

    model = build_small_cnn(
        input_shape=X_train.shape[1:],
        num_classes=num_classes,
        channels=channels,
        dropout_rate=dropout_rate,
        learning_rate=learning_rate,
    )
    class_weights = compute_balanced_class_weights(y_train, num_classes=num_classes)
    f1_cb = MacroF1EarlyStopping(X_val=X_val, y_val=y_val, patience=patience)
    lr_cb = tf.keras.callbacks.ReduceLROnPlateau(
        monitor="val_loss", factor=0.5, patience=max(4, patience // 3), min_lr=1e-4, verbose=0
    )

    history = model.fit(
        X_train,
        y_train,
        validation_data=(X_val, y_val),
        batch_size=batch_size,
        epochs=epochs,
        class_weight=class_weights,
        callbacks=[f1_cb, lr_cb],
        verbose=0,
    )

    hist_dict = {k: [float(v) for v in vals] for k, vals in history.history.items()}
    return model, hist_dict
