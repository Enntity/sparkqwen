# qwen3.8-27b-tf · SparkModelBench

1x NVIDIA DGX Spark (GB10, 128 GB unified memory, 2200 MHz GPU clock cap) · TensorFold Native v1.3.7 (ashhart/TensorFold v1.3.7 release binary, pangoleen/qwen3.8-27b-dgx-spark-tensorfold flags)

Serving measurements and quality tasks by **Alex Ellis, OpenFaaS Ltd**. [RigMark](https://github.com/alexellis/rigmark) · [RigMark Quality](https://github.com/alexellis/rigmark-quality). Enntity adds the staggered four-request field guide.

Comparison `sparkqwen-unify-20261201` · suite `918e86bb9677`

## RigMark Quality · task completion

| Task | Checks passed | Finished | Seconds | Output tokens |
|---|---|---|---:|---:|
| python-expiry | True | True | 33.30 | 2544 |
| go-transfer-ledger | True | True | 107.60 | 6086 |
| payment-recovery | True | True | 12.20 | 787 |
| evidence-revisions | True | True | 6.10 | 374 |

## RigMark · generation, median

| Workload | Tok/s | Last output (s) | Output tokens | Gates |
|---|---:|---:|---:|---:|
| code | 97.04 | 31.16 | 3122 | 5/5 |
| prose | 35.53 | 41.92 | 1506 | 5/5 |
| structured | 134.56 | 7.79 | 1019 | 5/5 |

## RigMark · concurrency

Code prompts started together, 256 output tokens each, median of 3 rounds. Aggregate throughput includes prefill and scheduling.

| Requests | Aggregate tok/s | Per-stream tok/s | Per-stream TTFT (s) |
|---:|---:|---:|---:|
| 1 | 50.71 | 54.29 | 0.35 |
| 2 | 87.98 | 47.83 | 0.41 |
| 4 | 137.94 | 38.85 | 0.58 |
| 8 | 189.36 | 27.16 | 1.26 |

## SparkGLM · staggered C4

| Round | Wall (s) | Stream TTFT (s) | Longest visible gap (s) | Full streams |
|---|---:|---|---:|---|
| warmup | 71.94 | 13.51, 43.75, 54.17, 30.44 | 3.30 | True |
| 1 | 72.45 | 13.53, 43.75, 54.14, 30.45 | 3.30 | True |
| 2 | 72.39 | 13.54, 43.79, 54.23, 30.48 | 3.31 | True |
| 3 | 71.99 | 13.53, 43.75, 54.15, 30.47 | 3.31 | True |

Median measured wall time **72.39 s**.

## RigMark · prefill

| Prompt tokens | First TTFT (s) | First tok/s | Replay TTFT (s) | Replay tok/s | First cache evidence |
|---:|---:|---:|---:|---:|---|
| 8192 | 6.01 | 1,361.91 | 5.90 | 1,389.23 | zero cached tokens reported |
| 32768 | 25.87 | 1,266.78 | 25.78 | 1,271.28 | zero cached tokens reported |
| 65536 | 58.82 | 1,114.24 | 58.84 | 1,113.86 | zero cached tokens reported |
| 131072 | 147.08 | 891.16 | 147.16 | 890.68 | zero cached tokens reported |

Outside the declared context limit including output reserve: 262144.
