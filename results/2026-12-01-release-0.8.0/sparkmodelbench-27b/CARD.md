# qwen3.8-27b-atlas · SparkModelBench

1x NVIDIA DGX Spark (GB10, 128 GB unified memory, 2200 MHz GPU clock cap) · SparkQwen 0.8.0 (Enntity/atlas spark @ 2e74e94e6, profile 27b-max)

Serving measurements and quality tasks by **Alex Ellis, OpenFaaS Ltd**. [RigMark](https://github.com/alexellis/rigmark) · [RigMark Quality](https://github.com/alexellis/rigmark-quality). Enntity adds the staggered four-request field guide.

Comparison `sparkqwen-unify-20261201` · suite `918e86bb9677`

## RigMark Quality · task completion

| Task | Checks passed | Finished | Seconds | Output tokens |
|---|---|---|---:|---:|
| python-expiry | True | True | 44.00 | 2093 |
| go-transfer-ledger | True | True | 115.40 | 4841 |
| payment-recovery | True | True | 19.10 | 835 |
| evidence-revisions | True | True | 9.20 | 374 |

## RigMark · generation, median

| Workload | Tok/s | Last output (s) | Output tokens | Gates |
|---|---:|---:|---:|---:|
| code | 82.47 | 25.47 | 2062 | 5/5 |
| prose | 32.09 | 50.06 | 1599 | 5/5 |
| structured | 129.38 | 7.91 | 991 | 5/5 |

## RigMark · concurrency

Code prompts started together, 256 output tokens each, median of 3 rounds. Aggregate throughput includes prefill and scheduling.

| Requests | Aggregate tok/s | Per-stream tok/s | Per-stream TTFT (s) |
|---:|---:|---:|---:|
| 1 | 50.10 | 52.70 | 0.26 |
| 2 | 72.17 | 39.40 | 0.40 |
| 4 | 115.58 | 32.14 | 0.66 |
| 8 | 157.92 | 22.92 | 1.20 |

## SparkGLM · staggered C4

| Round | Wall (s) | Stream TTFT (s) | Longest visible gap (s) | Full streams |
|---|---:|---|---:|---|
| warmup | 66.09 | 10.62, 31.55, 41.79, 18.49 | 2.52 | True |
| 1 | 65.88 | 10.65, 31.61, 41.82, 18.52 | 2.51 | True |
| 2 | 65.93 | 10.65, 31.56, 41.78, 18.51 | 2.54 | True |
| 3 | 64.72 | 10.63, 31.57, 41.79, 18.50 | 2.52 | True |

Median measured wall time **65.88 s**.

## RigMark · prefill

| Prompt tokens | First TTFT (s) | First tok/s | Replay TTFT (s) | Replay tok/s | First cache evidence |
|---:|---:|---:|---:|---:|---|
| 8192 | 4.53 | 1,808.13 | 0.12 | 67,357.34 | zero cached tokens reported |
| 32768 | 20.15 | 1,626.17 | 0.17 | 188,809.05 | zero cached tokens reported |
| 65536 | 45.77 | 1,432.01 | 0.24 | 270,305.05 | zero cached tokens reported |
| 131072 | 117.83 | 1,112.37 | 0.38 | 348,594.82 | zero cached tokens reported |

Outside the declared context limit including output reserve: 262144.
