"""Recovered Antigravity architectures, used here only for float32 training/export.

Original int8/ESP-NN speed claims do not apply to this float32 path.
"""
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
    x = tf.keras.layers.Dense(dense_units, activation="relu", kernel_regularizer=reg, name="fc_1")(x)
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
    """ESP32-S3 ESP-NN SIMD-co-designed Spatial DS-CNN:
    - Stem: Conv3x3(8) -> Pool(2x2) -> Conv1x1(c1) [hits mult8_1x1 SIMD, cuts 1-ch 3x3 MACs in half!]
    - Block 2: DWConv3x3 + BN + ReLU + Conv1x1(c2) + BN + ReLU + Pool(2x2) [hits mult8_3x3 DW + mult8_1x1 PW SIMD!]
    - Block 3: DWConv3x3 + BN + ReLU + Conv1x1(c3) + BN + ReLU + Pool(2x2) [hits mult8_3x3 DW + mult8_1x1 PW SIMD!]
    - Head: Flatten (5x2xc3 = 320) -> Dropout(0.30) -> Dense(32, ReLU) -> Dropout(0.15) -> Dense(num_classes, Softmax)
    """
    reg = tf.keras.regularizers.l2(l2_reg)
    c1, c2, c3 = channels
    inp = tf.keras.Input(shape=input_shape, name="log_mel_input")

    # Stem: 8 filters on 1-ch input (2x faster than 16 filters on 1-ch!), then 8-aligned 1x1 expansion after 2x2 pool!
    x = tf.keras.layers.Conv2D(8, (3, 3), padding="same", use_bias=False, kernel_regularizer=reg, name="stem_conv")(inp)
    x = tf.keras.layers.BatchNormalization(name="stem_bn")(x)
    x = tf.keras.layers.ReLU(name="stem_relu")(x)
    x = tf.keras.layers.MaxPooling2D((2, 2), name="pool_1")(x)  # (20, 10, 8)
    x = tf.keras.layers.Conv2D(c1, (1, 1), padding="same", use_bias=False, kernel_regularizer=reg, name="stem_pw")(x)
    x = tf.keras.layers.BatchNormalization(name="stem_pw_bn")(x)
    x = tf.keras.layers.ReLU(name="stem_pw_relu")(x)  # (20, 10, 16)

    # Block 2: Depthwise 3x3 (16 ch, mult8 SIMD!) + Pointwise 1x1 (16->24/32, mult8 SIMD!)
    x = tf.keras.layers.DepthwiseConv2D((3, 3), padding="same", use_bias=False, depthwise_regularizer=reg, name="dw_2")(x)
    x = tf.keras.layers.BatchNormalization(name="dw_2_bn")(x)
    x = tf.keras.layers.ReLU(name="dw_2_relu")(x)
    x = tf.keras.layers.Conv2D(c2, (1, 1), padding="same", use_bias=False, kernel_regularizer=reg, name="pw_2")(x)
    x = tf.keras.layers.BatchNormalization(name="pw_2_bn")(x)
    x = tf.keras.layers.ReLU(name="pw_2_relu")(x)
    x = tf.keras.layers.MaxPooling2D((2, 2), name="pool_2")(x)  # (10, 5, c2)

    # Block 3: Depthwise 3x3 (c2 ch, mult8 SIMD!) + Pointwise 1x1 (c2->32, mult8 SIMD!)
    x = tf.keras.layers.DepthwiseConv2D((3, 3), padding="same", use_bias=False, depthwise_regularizer=reg, name="dw_3")(x)
    x = tf.keras.layers.BatchNormalization(name="dw_3_bn")(x)
    x = tf.keras.layers.ReLU(name="dw_3_relu")(x)
    x = tf.keras.layers.Conv2D(c3, (1, 1), padding="same", use_bias=False, kernel_regularizer=reg, name="pw_3")(x)
    x = tf.keras.layers.BatchNormalization(name="pw_3_bn")(x)
    x = tf.keras.layers.ReLU(name="pw_3_relu")(x)
    x = tf.keras.layers.MaxPooling2D((2, 2), name="pool_3")(x)  # (5, 2, 32)

    x = tf.keras.layers.Flatten(name="flatten")(x)  # 320
    x = tf.keras.layers.Dropout(0.30, name="drop_1")(x)
    x = tf.keras.layers.Dense(dense_units, activation="relu", kernel_regularizer=reg, name="fc_1")(x)
    x = tf.keras.layers.Dropout(0.15, name="drop_2")(x)
    out = tf.keras.layers.Dense(num_classes, activation="softmax", name="classifier")(x)

    model = tf.keras.Model(inp, out, name="coco_spatial_dscnn_s3")
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=lr),
        loss=tf.keras.losses.SparseCategoricalCrossentropy(),
        metrics=["accuracy"],
    )
    return model

def build_hybrid_spatial_s3(
    input_shape=(40, 20, 1),
    num_classes=3,
    channels=(16, 32, 32),
    dense_units=32,
    l2_reg=1e-4,
    lr=1e-3,
) -> tf.keras.Model:
    """Hybrid Spatial S3 CNN:
    - Block 1: Full 2D Conv(16, 3x3) + BN + ReLU + MaxPool(2,2) -> (20, 10, 16)
    - Block 2: DepthwiseConv(3x3) + BN + ReLU + PointwiseConv(32, 1x1) + BN + ReLU + MaxPool(2,2) -> (10, 5, 32)
    - Block 3: Residual [DepthwiseConv(3x3) + BN + ReLU + PointwiseConv(32, 1x1) + BN] + ReLU + MaxPool(2,2) -> (5, 2, 32)
    - Head: Flatten(320) -> Dropout(0.30) -> Dense(32, ReLU) -> Dropout(0.15) -> Dense(num_classes, Softmax)
    Float32 inference is verified separately; no int8 SIMD speed claim.
    """
    reg = tf.keras.regularizers.l2(l2_reg)
    c1, c2, c3 = channels
    inp = tf.keras.Input(shape=input_shape, name="log_mel_input")

    # Block 1
    x = tf.keras.layers.Conv2D(c1, (3, 3), padding="same", use_bias=False, kernel_regularizer=reg, name="conv_1")(inp)
    x = tf.keras.layers.BatchNormalization(name="bn_1")(x)
    x = tf.keras.layers.ReLU(name="relu_1")(x)
    x = tf.keras.layers.MaxPooling2D((2, 2), name="pool_1")(x)

    # Block 2 (ESP-NN mult8_3x3 DW + mult8_1x1 PW SIMD!)
    x = tf.keras.layers.DepthwiseConv2D((3, 3), padding="same", use_bias=False, depthwise_regularizer=reg, name="dw_2")(x)
    x = tf.keras.layers.BatchNormalization(name="bn_2a")(x)
    x = tf.keras.layers.ReLU(name="relu_2a")(x)
    x = tf.keras.layers.Conv2D(c2, (1, 1), padding="same", use_bias=False, kernel_regularizer=reg, name="pw_2")(x)
    x = tf.keras.layers.BatchNormalization(name="bn_2b")(x)
    x = tf.keras.layers.ReLU(name="relu_2b")(x)
    x = tf.keras.layers.MaxPooling2D((2, 2), name="pool_2")(x)

    # Block 3 (Residual ESP-NN mult8_3x3 DW + mult8_1x1 PW + s8_esp32s3 Add SIMD!)
    res = x
    y = tf.keras.layers.DepthwiseConv2D((3, 3), padding="same", use_bias=False, depthwise_regularizer=reg, name="dw_3")(x)
    y = tf.keras.layers.BatchNormalization(name="bn_3a")(y)
    y = tf.keras.layers.ReLU(name="relu_3a")(y)
    y = tf.keras.layers.Conv2D(c3, (1, 1), padding="same", use_bias=False, kernel_regularizer=reg, name="pw_3")(y)
    y = tf.keras.layers.BatchNormalization(name="bn_3b")(y)
    if c2 == c3:
        x = tf.keras.layers.Add(name="res_3")([res, y])
    else:
        x = y
    x = tf.keras.layers.ReLU(name="relu_3b")(x)
    x = tf.keras.layers.MaxPooling2D((2, 2), name="pool_3")(x)

    x = tf.keras.layers.Flatten(name="flatten")(x)
    x = tf.keras.layers.Dropout(0.30, name="drop_1")(x)
    x = tf.keras.layers.Dense(dense_units, activation="relu", kernel_regularizer=reg, name="fc_1")(x)
    x = tf.keras.layers.Dropout(0.15, name="drop_2")(x)
    out = tf.keras.layers.Dense(num_classes, activation="softmax", name="classifier")(x)

    model = tf.keras.Model(inp, out, name="coco_hybrid_spatial_s3")
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=lr),
        loss=tf.keras.losses.SparseCategoricalCrossentropy(),
        metrics=["accuracy"],
    )
    return model

