# qwen3.8-flash-next-vllm · SparkModelBench

2x NVIDIA DGX Spark (GB10, 128 GB unified memory each, 2200 MHz GPU clock cap) · MiaAI-Lab vLLM v0.30.0 (MiaAI-Lab/Qwen3.8-Flash-Next-Dual-DGX-Sparks @ cd839d0b, start-v030.sh)

Serving measurements and quality tasks by **Alex Ellis, OpenFaaS Ltd**. [RigMark](https://github.com/alexellis/rigmark) · [RigMark Quality](https://github.com/alexellis/rigmark-quality). Enntity adds the staggered four-request field guide.

Comparison `sparkqwen-unify-20261201` · suite `918e86bb9677`

## RigMark Quality · task completion

| Task | Checks passed | Finished | Seconds | Output tokens |
|---|---|---|---:|---:|
| python-expiry | True | True | 24.80 | 1407 |
| go-transfer-ledger | True | True | 230.10 | 10914 |
| payment-recovery | True | True | 12.30 | 665 |
| evidence-revisions | True | True | 6.30 | 337 |

## RigMark · generation, median

| Workload | Tok/s | Last output (s) | Output tokens | Gates |
|---|---:|---:|---:|---:|
| code | 67.61 | 28.73 | 1931 | 5/5 |
| prose | 43.31 | 30.16 | 1301 | 5/5 |
| structured | 74.12 | 8.29 | 599 | 5/5 |

## RigMark · concurrency

Code prompts started together, 256 output tokens each, median of 3 rounds. Aggregate throughput includes prefill and scheduling.

| Requests | Aggregate tok/s | Per-stream tok/s | Per-stream TTFT (s) |
|---:|---:|---:|---:|
| 1 | 56.31 | 58.43 | 0.22 |
| 2 | 97.20 | 52.26 | 0.27 |
| 4 | 161.83 | 43.00 | 0.31 |
| 8 | 251.31 | 34.66 | 0.62 |

## SparkGLM · staggered C4

| Round | Wall (s) | Stream TTFT (s) | Longest visible gap (s) | Full streams |
|---|---:|---|---:|---|
| warmup | 37.11 | 10.15, 14.07, 17.55, 19.88 | 2.61 | True |
| 1 | 33.98 | 8.49, 11.95, 15.39, 17.73 | 2.34 | True |
| 2 | 33.83 | 8.47, 11.91, 15.38, 17.72 | 2.32 | True |
| 3 | 33.10 | 8.46, 11.91, 15.38, 17.71 | 2.33 | True |

Median measured wall time **33.83 s**.

## RigMark · prefill

| Prompt tokens | First TTFT (s) | First tok/s | Replay TTFT (s) | Replay tok/s | First cache evidence |
|---:|---:|---:|---:|---:|---|
| 8192 | 2.40 | 3,407.80 | 0.33 | 24,765.33 | zero cached tokens reported |
| 32768 | 9.36 | 3,502.75 | 0.28 | 115,662.11 | zero cached tokens reported |
| 65536 | 18.87 | 3,473.15 | 0.36 | 182,395.56 | zero cached tokens reported |
| 131072 | 38.09 | 3,440.70 | 0.36 | 366,378.76 | zero cached tokens reported |

Outside the declared context limit including output reserve: 262144.
