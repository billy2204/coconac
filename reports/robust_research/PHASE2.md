# Phase2, development only — no historical test opened

The first9 configurations show unstable rare-class discrimination and a substantial clean/noise gap in frozen CLAP and pooled spectrum. Before any historical test evaluation, add a finite event-segmentation sensitivity study inspired by MDPI2026/8/9/395: high-frequency energy-selected100ms frames (5..15kHz), 25ms frame hop, top10% per recording. These overlap and are NOT independent knocks or new fruit data. No fruit is removed based on predictions.

Use the same old development cohort, duplicate-connected outer folds and inner stopping. Compare CLAP linear, CLAP256/128/64 regularized focal MLP, and CNN32 robust on64x10 logmel. All event/noise sources still train vs stress-disjoint. Segmentation alternatives are selected on development only. Teacher100ms padding remains zero, no repeat. This is an inspired sensitivity study, not a reproduction claim of the published score.

After this finite addition, score top deployable candidates with seeds42/17/73 OOF ensemble at the already selected inner epochs, and select before historical test. Distill only when teacher development robustness is better than the corresponding student. Save this protocol addition and data manifest before scoring the new representations.
