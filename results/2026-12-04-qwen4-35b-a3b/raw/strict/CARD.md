# qwen4-35b-a3b-atlas · SparkModelBench

1x NVIDIA DGX Spark (GB10, 128 GB) · SparkQwen 0.9.0 (Atlas, Enntity/atlas feat/qwen4-35b-a3b @ cdf3820e4)

Serving measurements and quality tasks by **Alex Ellis, OpenFaaS Ltd**. [RigMark](https://github.com/alexellis/rigmark) · [RigMark Quality](https://github.com/alexellis/rigmark-quality). Enntity adds staggered C4, prompt-logprob fidelity, and 2-hop long-context needles.

Comparison `qwen4-35b-a3b-sparkqwen` · suite `58fa117e33db`

## RigMark Quality · task completion

| Task | Checks passed | Finished | Seconds | Output tokens |
|---|---|---|---:|---:|
| python-expiry | True | True | 24.00 | 881 |
| node-idempotency | True | True | 36.70 | 2260 |
| go-worker-pool | True | True | 76.30 | 2740 |
| go-transfer-ledger | True | True | 122.10 | 4472 |
| statement-redact | False | False | 303.30 | 14693 |
| stock-transfer | True | True | 14.80 | 504 |
| payment-recovery | True | True | 20.30 | 744 |
| ticket-routing | True | True | 6.80 | 177 |
| evidence-revisions | True | True | 9.30 | 288 |
| multilingual-evidence | True | True | 9.20 | 310 |
| long-context-retrieval | True | True | 6.70 | 132 |
| security-boundary | False | True | 15.40 | 718 |

## Enntity · distribution fidelity (prompt-logprob NLL)

| Bucket | Scored tokens | Mean NLL (nats) | Perplexity | Non-finite | Seconds |
|---|---:|---:|---:|---:|---:|
| Short mix | 24,205 | 1.31562 | 3.73 | 0 | 37.00 |
| Long 32K doc | 31,466 | 0.60725 | 1.84 | 0 | 36.37 |
| Overall | 55,671 | 0.91524 | 2.50 | 0 | 73.36 |

## Enntity · long-context 2-hop needles

Overall: **24/24** (100.00%) in 173.98 s.

| Target depth | Median prompt tokens | Passed | Seconds |
|---:|---:|---:|---:|
| 16384 | 19,113 | 6/6 | 13.17 |
| 32768 | 38,153 | 6/6 | 22.86 |
| 65536 | 76,233 | 6/6 | 44.65 |
| 131072 | 144,573 | 6/6 | 93.30 |

## RigMark · generation, median

| Workload | Tok/s | Last output (s) | Output tokens | Gates |
|---|---:|---:|---:|---:|
| code | 80.86 | 46.96 | 3709 | 5/5 |
| prose | 46.74 | 31.10 | 1424 | 5/5 |
| structured | 120.09 | 8.35 | 997 | 5/5 |

## RigMark · concurrency

Code prompts started together, 256 output tokens each, median of 3 rounds. Aggregate throughput includes prefill and scheduling.

| Requests | Aggregate tok/s | Per-stream tok/s | Per-stream TTFT (s) |
|---:|---:|---:|---:|
| 1 | 66.90 | 70.39 | 0.20 |
| 2 | 85.06 | 46.39 | 0.24 |
| 4 | 110.57 | 29.71 | 0.35 |
| 8 | 152.18 | 20.71 | 0.54 |

## SparkGLM · staggered C4

| Round | Wall (s) | Stream TTFT (s) | Longest visible gap (s) | Full streams |
|---|---:|---|---:|---|
| warmup | 40.32 | 4.33, 16.87, 22.92, 8.03 | 1.15 | True |
| 1 | 42.99 | 4.33, 16.89, 22.84, 8.14 | 1.16 | True |
| 2 | 40.56 | 4.35, 16.96, 22.89, 8.12 | 1.15 | True |
| 3 | 40.01 | 4.34, 16.91, 22.94, 8.06 | 1.16 | True |

Median measured wall time **40.56 s**.

## RigMark · prefill

| Prompt tokens | First TTFT (s) | First tok/s | Replay TTFT (s) | Replay tok/s | First cache evidence |
|---:|---:|---:|---:|---:|---|
| 8192 | 2.10 | 3,900.08 | 0.10 | 80,969.42 | zero cached tokens reported |
| 32768 | 8.14 | 4,024.98 | 0.11 | 296,068.74 | zero cached tokens reported |
| 65536 | 16.86 | 3,887.94 | 0.12 | 562,174.03 | zero cached tokens reported |
| 131072 | 37.17 | 3,526.64 | 0.13 | 993,391.14 | zero cached tokens reported |

Outside the declared context limit including output reserve: 262144.
