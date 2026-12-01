# CoCo working environment

- Run implementation, training, evaluation and quantization on the Windows workstation through SSH (`win`, alias `Windows-Workstation`). Use Ubuntu WSL and repo `/home/billy/CoCo`; its RTX 3070 supports CUDA.
- Mac workspace is used to review and synchronize changes. Do not run training on the Mac.
- Commit source changes and compact deployment artifacts on a dedicated branch so they can be pulled back to the Mac. Keep raw data, environments and training checkpoints out of Git.
- Keep fruit groups disjoint, augment/calibrate only from train, select on validation, and report held-out test results honestly. Never substitute synthetic results for real-data evaluation.
