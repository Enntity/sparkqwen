# qwen3.8-27b-sglang · SparkModelBench

1x NVIDIA DGX Spark (GB10, 128 GB unified memory, 2200 MHz GPU clock cap) · MiaAI-Lab/Qwen3.8-27B-SGLang-DGX-Spark @ 9fb18edf (start-dflash.sh, SGLang nightly-cu134-20260909-708f51e)

Serving measurements and quality tasks by **Alex Ellis, OpenFaaS Ltd**. [RigMark](https://github.com/alexellis/rigmark) · [RigMark Quality](https://github.com/alexellis/rigmark-quality). Enntity adds the staggered four-request field guide.

Comparison `sparkqwen-unify-20261201` · suite `918e86bb9677`

## RigMark Quality · task completion

| Task | Checks passed | Finished | Seconds | Output tokens |
|---|---|---|---:|---:|
| python-expiry | True | True | 74.20 | 3312 |
| go-transfer-ledger | True | True | 214.40 | 8882 |
| payment-recovery | True | True | 28.20 | 1132 |
| evidence-revisions | True | True | 11.60 | 525 |

## RigMark · generation, median

| Workload | Tok/s | Last output (s) | Output tokens | Gates |
|---|---:|---:|---:|---:|
| code | 49.33 | 66.22 | 3322 | 5/5 |
| prose | 20.12 | 73.28 | 1505 | 5/5 |
| structured | 60.53 | 17.63 | 1069 | 5/5 |

## RigMark · concurrency

Code prompts started together, 256 output tokens each, median of 3 rounds. Aggregate throughput includes prefill and scheduling.

| Requests | Aggregate tok/s | Per-stream tok/s | Per-stream TTFT (s) |
|---:|---:|---:|---:|
| 1 | 32.12 | 33.12 | 0.27 |
| 2 | 58.08 | 31.80 | 0.29 |
| 4 | 103.18 | 28.01 | 0.40 |
| 8 | 172.71 | 24.63 | 0.65 |

## SparkGLM · staggered C4

| Round | Wall (s) | Stream TTFT (s) | Longest visible gap (s) | Full streams |
|---|---:|---|---:|---|
| warmup | 60.60 | 17.45, 24.95, 32.46, 35.56 | 21.13 | True |
| 1 | 61.42 | 17.01, 24.53, 32.05, 34.97 | 21.11 | True |
| 2 | 59.63 | 17.01, 24.51, 32.03, 34.95 | 21.10 | True |
| 3 | 60.09 | 17.02, 24.52, 32.05, 34.96 | 21.10 | True |

Median measured wall time **60.09 s**.

## RigMark · prefill

| Prompt tokens | First TTFT (s) | First tok/s | Replay TTFT (s) | Replay tok/s | First cache evidence |
|---:|---:|---:|---:|---:|---|
| 8192 | 4.08 | 2,008.05 | 4.11 | 1,995.40 | unverified |
| 32768 | 19.12 | 1,713.72 | 5.69 | 5,756.00 | unverified |
| 65536 | 47.18 | 1,388.99 | 8.02 | 8,172.73 | unverified |
| 131072 | 130.27 | 1,006.12 | 12.47 | 10,514.21 | unverified |

Outside the declared context limit including output reserve: 262144.
