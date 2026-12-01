"""Compact alternatives sharing the existing log-mel input and integer-friendly layers."""

import numpy as np
import tensorflow as tf

from coco.models.cnn import build_small_cnn

ARCHITECTURES = ("frequency_cnn", "spectral_mlp", "depthwise_cnn", "residual_cnn")


def build_alternative(
    architecture, input_shape=(40, 20, 1), input_mean=0.0, input_std=1.0, num_classes=3
):
    if architecture not in ARCHITECTURES:
        raise ValueError(f"Unknown architecture: {architecture}")
    if not np.isfinite(input_std) or input_std <= 0:
        raise ValueError("Input scale must be finite and positive")
    if architecture == "frequency_cnn":
        return build_small_cnn(
            input_shape=input_shape,
            num_classes=num_classes,
            head="frequency",
            dropout_rate=0.3,
            learning_rate=0.0007,
            input_mean=input_mean,
            input_std=input_std,
        )
    inp = tf.keras.Input(shape=input_shape, name="log_mel_input")
    x = tf.keras.layers.Rescaling(1 / input_std, offset=-input_mean / input_std)(inp)
    if architecture == "spectral_mlp":
        # Retain absolute frequency and four time regions, with no learned convolution.
        x = tf.keras.layers.AveragePooling2D((1, 5))(x)
        x = tf.keras.layers.Flatten()(x)
        x = tf.keras.layers.Dense(32, activation="relu")(x)
    elif architecture == "depthwise_cnn":
        x = tf.keras.layers.Conv2D(8, 3, padding="same", use_bias=False)(x)
        x = tf.keras.layers.BatchNormalization()(x)
        x = tf.keras.layers.ReLU()(x)
        x = tf.keras.layers.MaxPooling2D(2)(x)
        for channels in (16, 32):
            x = tf.keras.layers.SeparableConv2D(
                channels, 3, padding="same", use_bias=False
            )(x)
            x = tf.keras.layers.BatchNormalization()(x)
            x = tf.keras.layers.ReLU()(x)
            x = tf.keras.layers.MaxPooling2D(2)(x)
        x = tf.keras.layers.AveragePooling2D((1, int(x.shape[2])))(x)
        x = tf.keras.layers.Flatten()(x)
    else:
        x = tf.keras.layers.Conv2D(8, 3, padding="same", use_bias=False)(x)
        x = tf.keras.layers.BatchNormalization()(x)
        x = tf.keras.layers.ReLU()(x)
        x = tf.keras.layers.MaxPooling2D(2)(x)
        for channels in (16, 24):
            shortcut = tf.keras.layers.Conv2D(
                channels, 1, strides=2, padding="same", use_bias=False
            )(x)
            shortcut = tf.keras.layers.BatchNormalization()(shortcut)
            h = tf.keras.layers.Conv2D(
                channels, 3, strides=2, padding="same", use_bias=False
            )(x)
            h = tf.keras.layers.BatchNormalization()(h)
            h = tf.keras.layers.ReLU()(h)
            h = tf.keras.layers.Conv2D(channels, 3, padding="same", use_bias=False)(h)
            h = tf.keras.layers.BatchNormalization()(h)
            x = tf.keras.layers.Add()([shortcut, h])
            x = tf.keras.layers.ReLU()(x)
        x = tf.keras.layers.AveragePooling2D((1, int(x.shape[2])))(x)
        x = tf.keras.layers.Flatten()(x)
    x = tf.keras.layers.Dropout(0.3)(x)
    outputs = tf.keras.layers.Dense(num_classes, activation="softmax")(x)
    model = tf.keras.Model(inp, outputs, name=architecture)
    model.compile(
        optimizer=tf.keras.optimizers.Adam(0.0007),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    return model
