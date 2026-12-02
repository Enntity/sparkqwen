# qwen3.8-flash-next · SparkModelBench

2x NVIDIA DGX Spark (GB10, 128 GB unified memory each, 2200 MHz GPU clock cap) · KindlingAI gr8 v1.2.0 (kindlingai/recipes qwen3.8-flash-next/dgx-spark/2x/exlr8-gr8)

Serving measurements and quality tasks by **Alex Ellis, OpenFaaS Ltd**. [RigMark](https://github.com/alexellis/rigmark) · [RigMark Quality](https://github.com/alexellis/rigmark-quality). Enntity adds the staggered four-request field guide.

Comparison `sparkqwen-unify-20261201` · suite `918e86bb9677`

## RigMark Quality · task completion

| Task | Checks passed | Finished | Seconds | Output tokens |
|---|---|---|---:|---:|
| python-expiry | True | True | 14.10 | 1201 |
| go-transfer-ledger | True | True | 128.50 | 8000 |
| payment-recovery | True | True | 8.00 | 684 |
| evidence-revisions | True | True | 3.60 | 313 |

## RigMark · generation, median

| Workload | Tok/s | Last output (s) | Output tokens | Gates |
|---|---:|---:|---:|---:|
| code | 125.21 | 15.44 | 1963 | 5/5 |
| prose | 81.54 | 15.50 | 1252 | 5/5 |
| structured | 133.84 | 4.64 | 605 | 5/5 |

## RigMark · concurrency

Code prompts started together, 256 output tokens each, median of 3 rounds. Aggregate throughput includes prefill and scheduling.

| Requests | Aggregate tok/s | Per-stream tok/s | Per-stream TTFT (s) |
|---:|---:|---:|---:|
| 1 | 106.60 | 112.73 | 0.14 |
| 2 | 144.06 | 81.34 | 0.32 |
| 4 | 184.69 | 55.26 | 0.68 |
| 8 | 242.19 | 43.24 | 1.59 |

## SparkGLM · staggered C4

| Round | Wall (s) | Stream TTFT (s) | Longest visible gap (s) | Full streams |
|---|---:|---|---:|---|
| warmup | 33.73 | 10.75, 17.96, 20.44, 20.88 | 0.71 | True |
| 1 | 34.43 | 10.71, 17.85, 20.32, 20.76 | 0.72 | True |
| 2 | 33.64 | 10.69, 17.85, 20.32, 20.75 | 0.72 | True |
| 3 | 33.61 | 10.71, 17.85, 20.31, 20.74 | 0.71 | True |

Median measured wall time **33.64 s**.

## RigMark · prefill

| Prompt tokens | First TTFT (s) | First tok/s | Replay TTFT (s) | Replay tok/s | First cache evidence |
|---:|---:|---:|---:|---:|---|
| 8192 | 2.55 | 3,209.99 | 2.55 | 3,217.52 | unverified |
| 32768 | 10.33 | 3,171.44 | 10.34 | 3,168.23 | unverified |
| 65536 | 21.08 | 3,109.52 | 21.07 | 3,111.20 | unverified |
| 131072 | 43.55 | 3,009.80 | 43.53 | 3,011.02 | unverified |

Outside the declared context limit including output reserve: 262144.
