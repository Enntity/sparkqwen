# qwen3.8-flash-next-atlas · SparkModelBench

2x NVIDIA DGX Spark (GB10, 128 GB unified memory each, 2200 MHz GPU clock cap) · SparkQwen 0.8.0 (Enntity/atlas spark @ 2e74e94e6, profile 8x262k, Spark mode)

Serving measurements and quality tasks by **Alex Ellis, OpenFaaS Ltd**. [RigMark](https://github.com/alexellis/rigmark) · [RigMark Quality](https://github.com/alexellis/rigmark-quality). Enntity adds the staggered four-request field guide.

Comparison `sparkqwen-unify-20261201` · suite `918e86bb9677`

## RigMark Quality · task completion

| Task | Checks passed | Finished | Seconds | Output tokens |
|---|---|---|---:|---:|
| python-expiry | True | True | 47.90 | 1860 |
| go-transfer-ledger | True | True | 226.80 | 9506 |
| payment-recovery | True | True | 24.30 | 984 |
| evidence-revisions | True | True | 9.40 | 350 |

## RigMark · generation, median

| Workload | Tok/s | Last output (s) | Output tokens | Gates |
|---|---:|---:|---:|---:|
| code | 115.41 | 17.60 | 1967 | 4/5 |
| prose | 58.56 | 22.50 | 1312 | 5/5 |
| structured | 129.14 | 4.82 | 599 | 5/5 |

## RigMark · concurrency

Code prompts started together, 256 output tokens each, median of 3 rounds. Aggregate throughput includes prefill and scheduling.

| Requests | Aggregate tok/s | Per-stream tok/s | Per-stream TTFT (s) |
|---:|---:|---:|---:|
| 1 | 78.15 | 82.66 | 0.19 |
| 2 | 122.00 | 66.19 | 0.25 |
| 4 | 196.44 | 53.72 | 0.38 |
| 8 | 284.50 | 40.21 | 0.60 |

## SparkGLM · staggered C4

| Round | Wall (s) | Stream TTFT (s) | Longest visible gap (s) | Full streams |
|---|---:|---|---:|---|
| warmup | 31.36 | 4.58, 12.79, 16.49, 6.16 | 3.91 | True |
| 1 | 30.15 | 4.55, 12.75, 16.43, 6.15 | 3.93 | True |
| 2 | 30.52 | 4.55, 12.75, 16.47, 6.13 | 3.96 | True |
| 3 | 30.42 | 4.55, 12.74, 16.38, 6.14 | 3.89 | True |

Median measured wall time **30.42 s**.

## RigMark · prefill

| Prompt tokens | First TTFT (s) | First tok/s | Replay TTFT (s) | Replay tok/s | First cache evidence |
|---:|---:|---:|---:|---:|---|
| 8192 | 1.97 | 4,155.05 | 0.15 | 55,679.41 | zero cached tokens reported |
| 32768 | 7.85 | 4,175.24 | 0.18 | 186,555.99 | zero cached tokens reported |
| 65536 | 16.58 | 3,953.66 | 0.22 | 301,172.32 | zero cached tokens reported |
| 131072 | 36.49 | 3,592.09 | 0.30 | 431,713.16 | zero cached tokens reported |

Outside the declared context limit including output reserve: 262144.
