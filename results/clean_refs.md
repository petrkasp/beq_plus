353 problems, 162 with a faithful original reference.

| model | seeds | samples used | dropped (no clean verdict) |
|---|---|---|---|
| kimina-7b | [0, 1, 2] | 8455 | 17 |
| goedel-v2-8b | [0, 1, 2] | 8459 | 13 |
| qwen3-8b | [0, 1, 2] | 8393 | 79 |

### BEq+@1, all (353 problems)

| | ProofNet | ProofNet-Verified | change |
|---|---|---|---|
| kimina-7b | 42.3 | 32.3 | -10.0 [-13.9, -6.2] |
| goedel-v2-8b | 15.1 | 22.5 | +7.5 [+4.9, +10.1] |
| qwen3-8b | 1.1 | 1.7 | +0.6 [+0.2, +1.1] |
| gap kimina-7b - goedel-v2-8b | +27.2 | +9.8 | -17.5 [-22.4, -12.9] |
| gap kimina-7b - qwen3-8b | +41.2 | +30.6 | -10.6 [-14.4, -6.9] |
| gap goedel-v2-8b - qwen3-8b | +14.0 | +20.8 | +6.8 [+4.4, +9.3] |

### BEq+@1, faithful reference (162 problems)

| | ProofNet | ProofNet-Verified | change |
|---|---|---|---|
| kimina-7b | 59.0 | 59.1 | +0.1 [-0.9, +1.2] |
| goedel-v2-8b | 29.5 | 30.1 | +0.6 [-0.2, +1.9] |
| qwen3-8b | 2.2 | 2.4 | +0.2 [+0.0, +0.5] |
| gap kimina-7b - goedel-v2-8b | +29.4 | +29.0 | -0.5 [-2.2, +1.0] |
| gap kimina-7b - qwen3-8b | +56.7 | +56.7 | -0.1 [-1.1, +1.1] |
| gap goedel-v2-8b - qwen3-8b | +27.3 | +27.7 | +0.4 [-0.2, +1.4] |

### BEq+@1, flawed reference (191 problems)

| | ProofNet | ProofNet-Verified | change |
|---|---|---|---|
| kimina-7b | 28.2 | 9.6 | -18.6 [-25.3, -11.7] |
| goedel-v2-8b | 2.8 | 16.1 | +13.3 [+8.9, +17.9] |
| qwen3-8b | 0.2 | 1.2 | +1.0 [+0.3, +1.9] |
| gap kimina-7b - goedel-v2-8b | +25.3 | -6.5 | -31.9 [-40.2, -23.7] |
| gap kimina-7b - qwen3-8b | +28.0 | +8.4 | -19.6 [-26.2, -12.8] |
| gap goedel-v2-8b - qwen3-8b | +2.7 | +15.0 | +12.3 [+8.1, +16.7] |

### BEq+@8, all (353 problems)

| | ProofNet | ProofNet-Verified | change |
|---|---|---|---|
| kimina-7b | 60.3 | 45.2 | -15.1 [-20.1, -9.9] |
| goedel-v2-8b | 24.3 | 35.9 | +11.6 [+8.0, +15.4] |
| qwen3-8b | 4.5 | 6.7 | +2.2 [+0.7, +3.9] |
| gap kimina-7b - goedel-v2-8b | +36.1 | +9.3 | -26.7 [-33.2, -20.2] |
| gap kimina-7b - qwen3-8b | +55.8 | +38.5 | -17.3 [-22.5, -12.0] |
| gap goedel-v2-8b - qwen3-8b | +19.7 | +29.2 | +9.4 [+6.1, +12.8] |

### BEq+@8, faithful reference (162 problems)

| | ProofNet | ProofNet-Verified | change |
|---|---|---|---|
| kimina-7b | 76.1 | 76.7 | +0.6 [+0.0, +1.9] |
| goedel-v2-8b | 44.2 | 44.4 | +0.2 [-1.2, +1.9] |
| qwen3-8b | 8.4 | 9.1 | +0.6 [+0.0, +1.9] |
| gap kimina-7b - goedel-v2-8b | +31.9 | +32.3 | +0.4 [-1.4, +2.5] |
| gap kimina-7b - qwen3-8b | +67.7 | +67.7 | +0.0 [-1.9, +1.9] |
| gap goedel-v2-8b - qwen3-8b | +35.8 | +35.4 | -0.4 [-1.2, +0.0] |

### BEq+@8, flawed reference (191 problems)

| | ProofNet | ProofNet-Verified | change |
|---|---|---|---|
| kimina-7b | 46.9 | 18.5 | -28.4 [-37.5, -19.4] |
| goedel-v2-8b | 7.3 | 28.6 | +21.3 [+15.0, +27.7] |
| qwen3-8b | 1.2 | 4.7 | +3.5 [+0.7, +6.5] |
| gap kimina-7b - goedel-v2-8b | +39.6 | -10.1 | -49.7 [-60.9, -39.1] |
| gap kimina-7b - qwen3-8b | +45.7 | +13.8 | -31.9 [-41.0, -22.9] |
| gap goedel-v2-8b - qwen3-8b | +6.1 | +23.9 | +17.8 [+12.0, +23.9] |
