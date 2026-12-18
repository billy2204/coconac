"""Spatial8k and DS8k classifiers for 40 by 20 log-Mel inputs."""

from __future__ import annotations

import tensorflow as tf


def build_spatial_cnn(
    input_shape=(40, 20, 1),
    num_classes=3,
    channels=(16, 24, 32),
    dense_units=32,
    l2_reg=1e-4,
    lr=1e-3,
) -> tf.keras.Model:
    reg = tf.keras.regularizers.l2(l2_reg)
    inp = tf.keras.Input(shape=input_shape, name="log_mel_input")
    x = inp
    for idx, ch in enumerate(channels, start=1):
        x = tf.keras.layers.Conv2D(
            ch, (3, 3), padding="same", use_bias=False, kernel_regularizer=reg, name=f"conv_{idx}"
        )(x)
        x = tf.keras.layers.BatchNormalization(name=f"bn_{idx}")(x)
        x = tf.keras.layers.ReLU(name=f"relu_{idx}")(x)
        x = tf.keras.layers.MaxPooling2D((2, 2), name=f"pool_{idx}")(x)
    x = tf.keras.layers.Flatten(name="flatten")(x)
    x = tf.keras.layers.Dropout(0.30, name="drop_1")(x)
    x = tf.keras.layers.Dense(dense_units, activation="relu", kernel_regularizer=reg, name="fc_1")(
        x
    )
    x = tf.keras.layers.Dropout(0.15, name="drop_2")(x)
    out = tf.keras.layers.Dense(num_classes, activation="softmax", name="classifier")(x)
    model = tf.keras.Model(inp, out, name="coco_spatial_cnn")
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=lr),
        loss=tf.keras.losses.SparseCategoricalCrossentropy(),
        metrics=["accuracy"],
    )
    return model


def build_spatial_dscnn_s3(
    input_shape=(40, 20, 1),
    num_classes=3,
    channels=(16, 24, 32),
    dense_units=32,
    l2_reg=1e-4,
    lr=1e-3,
) -> tf.keras.Model:
    """Depthwise separable convolutions with a shared dense classifier layout."""
    reg = tf.keras.regularizers.l2(l2_reg)
    c1, c2, c3 = channels
    inp = tf.keras.Input(shape=input_shape, name="log_mel_input")

    x = tf.keras.layers.Conv2D(
        8, (3, 3), padding="same", use_bias=False, kernel_regularizer=reg, name="stem_conv"
    )(inp)
    x = tf.keras.layers.BatchNormalization(name="stem_bn")(x)
    x = tf.keras.layers.ReLU(name="stem_relu")(x)
    x = tf.keras.layers.MaxPooling2D((2, 2), name="pool_1")(x)  # (20, 10, 8)
    x = tf.keras.layers.Conv2D(
        c1, (1, 1), padding="same", use_bias=False, kernel_regularizer=reg, name="stem_pw"
    )(x)
    x = tf.keras.layers.BatchNormalization(name="stem_pw_bn")(x)
    x = tf.keras.layers.ReLU(name="stem_pw_relu")(x)  # (20, 10, 16)

    x = tf.keras.layers.DepthwiseConv2D(
        (3, 3), padding="same", use_bias=False, depthwise_regularizer=reg, name="dw_2"
    )(x)
    x = tf.keras.layers.BatchNormalization(name="dw_2_bn")(x)
    x = tf.keras.layers.ReLU(name="dw_2_relu")(x)
    x = tf.keras.layers.Conv2D(
        c2, (1, 1), padding="same", use_bias=False, kernel_regularizer=reg, name="pw_2"
    )(x)
    x = tf.keras.layers.BatchNormalization(name="pw_2_bn")(x)
    x = tf.keras.layers.ReLU(name="pw_2_relu")(x)
    x = tf.keras.layers.MaxPooling2D((2, 2), name="pool_2")(x)  # (10, 5, c2)

    x = tf.keras.layers.DepthwiseConv2D(
        (3, 3), padding="same", use_bias=False, depthwise_regularizer=reg, name="dw_3"
    )(x)
    x = tf.keras.layers.BatchNormalization(name="dw_3_bn")(x)
    x = tf.keras.layers.ReLU(name="dw_3_relu")(x)
    x = tf.keras.layers.Conv2D(
        c3, (1, 1), padding="same", use_bias=False, kernel_regularizer=reg, name="pw_3"
    )(x)
    x = tf.keras.layers.BatchNormalization(name="pw_3_bn")(x)
    x = tf.keras.layers.ReLU(name="pw_3_relu")(x)
    x = tf.keras.layers.MaxPooling2D((2, 2), name="pool_3")(x)  # (5, 2, 32)

    x = tf.keras.layers.Flatten(name="flatten")(x)  # 320
    x = tf.keras.layers.Dropout(0.30, name="drop_1")(x)
    x = tf.keras.layers.Dense(dense_units, activation="relu", kernel_regularizer=reg, name="fc_1")(
        x
    )
    x = tf.keras.layers.Dropout(0.15, name="drop_2")(x)
    out = tf.keras.layers.Dense(num_classes, activation="softmax", name="classifier")(x)

    model = tf.keras.Model(inp, out, name="coco_spatial_dscnn_s3")
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=lr),
        loss=tf.keras.losses.SparseCategoricalCrossentropy(),
        metrics=["accuracy"],
    )
    return model
