353 problems, 162 with a faithful original reference.

| model | seeds | samples used | dropped (no clean verdict) |
|---|---|---|---|
| kimina-7b | [0, 1, 2] | 8455 | 17 |
| goedel-v2-8b | [0] | 2817 | 7 |
| qwen3-8b | [0, 1, 2] | 8393 | 79 |

### BEq+@1, all (353 problems)

| | ProofNet | ProofNet-Verified | change |
|---|---|---|---|
| kimina-7b | 42.3 | 32.3 | -10.0 [-13.9, -6.2] |
| goedel-v2-8b | 15.4 | 22.7 | +7.3 [+4.8, +10.0] |
| qwen3-8b | 1.1 | 1.7 | +0.6 [+0.2, +1.1] |
| gap kimina-7b - goedel-v2-8b | +26.9 | +9.6 | -17.3 [-22.2, -12.7] |
| gap kimina-7b - qwen3-8b | +41.2 | +30.6 | -10.6 [-14.4, -6.9] |
| gap goedel-v2-8b - qwen3-8b | +14.3 | +21.0 | +6.7 [+4.3, +9.2] |

### BEq+@1, faithful reference (162 problems)

| | ProofNet | ProofNet-Verified | change |
|---|---|---|---|
| kimina-7b | 59.0 | 59.1 | +0.1 [-0.9, +1.2] |
| goedel-v2-8b | 30.2 | 30.8 | +0.5 [-0.2, +1.9] |
| qwen3-8b | 2.2 | 2.4 | +0.2 [+0.0, +0.5] |
| gap kimina-7b - goedel-v2-8b | +28.7 | +28.3 | -0.4 [-2.2, +1.0] |
| gap kimina-7b - qwen3-8b | +56.7 | +56.7 | -0.1 [-1.1, +1.1] |
| gap goedel-v2-8b - qwen3-8b | +28.0 | +28.4 | +0.4 [-0.2, +1.4] |

### BEq+@1, flawed reference (191 problems)

| | ProofNet | ProofNet-Verified | change |
|---|---|---|---|
| kimina-7b | 28.2 | 9.6 | -18.6 [-25.3, -11.7] |
| goedel-v2-8b | 2.8 | 15.9 | +13.1 [+8.7, +17.7] |
| qwen3-8b | 0.2 | 1.2 | +1.0 [+0.3, +1.9] |
| gap kimina-7b - goedel-v2-8b | +25.4 | -6.3 | -31.6 [-40.0, -23.5] |
| gap kimina-7b - qwen3-8b | +28.0 | +8.4 | -19.6 [-26.2, -12.8] |
| gap goedel-v2-8b - qwen3-8b | +2.6 | +14.7 | +12.1 [+7.9, +16.4] |

### BEq+@8, all (353 problems)

| | ProofNet | ProofNet-Verified | change |
|---|---|---|---|
| kimina-7b | 60.3 | 45.2 | -15.1 [-20.1, -9.9] |
| goedel-v2-8b | 24.4 | 35.4 | +11.0 [+7.4, +15.0] |
| qwen3-8b | 4.5 | 6.7 | +2.2 [+0.7, +3.9] |
| gap kimina-7b - goedel-v2-8b | +36.0 | +9.8 | -26.2 [-32.7, -19.5] |
| gap kimina-7b - qwen3-8b | +55.8 | +38.5 | -17.3 [-22.5, -12.0] |
| gap goedel-v2-8b - qwen3-8b | +19.8 | +28.7 | +8.9 [+5.3, +12.4] |

### BEq+@8, faithful reference (162 problems)

| | ProofNet | ProofNet-Verified | change |
|---|---|---|---|
| kimina-7b | 76.1 | 76.7 | +0.6 [+0.0, +1.9] |
| goedel-v2-8b | 44.4 | 44.4 | +0.0 [-1.9, +1.9] |
| qwen3-8b | 8.4 | 9.1 | +0.6 [+0.0, +1.9] |
| gap kimina-7b - goedel-v2-8b | +31.7 | +32.3 | +0.6 [-1.2, +3.1] |
| gap kimina-7b - qwen3-8b | +67.7 | +67.7 | +0.0 [-1.9, +1.9] |
| gap goedel-v2-8b - qwen3-8b | +36.0 | +35.4 | -0.6 [-1.9, +0.0] |

### BEq+@8, flawed reference (191 problems)

| | ProofNet | ProofNet-Verified | change |
|---|---|---|---|
| kimina-7b | 46.9 | 18.5 | -28.4 [-37.5, -19.4] |
| goedel-v2-8b | 7.3 | 27.7 | +20.4 [+14.1, +27.2] |
| qwen3-8b | 1.2 | 4.7 | +3.5 [+0.7, +6.5] |
| gap kimina-7b - goedel-v2-8b | +39.6 | -9.2 | -48.9 [-60.2, -38.0] |
| gap kimina-7b - qwen3-8b | +45.7 | +13.8 | -31.9 [-41.0, -22.9] |
| gap goedel-v2-8b - qwen3-8b | +6.1 | +23.0 | +16.9 [+10.6, +23.4] |
