# qwen4-35b-a3b-atlas · SparkModelBench

1x NVIDIA DGX Spark (GB10, 128 GB) · SparkQwen 0.9.0 (Atlas, Enntity/atlas feat/qwen4-35b-a3b @ cdf3820e4)

Serving measurements and quality tasks by **Alex Ellis, OpenFaaS Ltd**. [RigMark](https://github.com/alexellis/rigmark) · [RigMark Quality](https://github.com/alexellis/rigmark-quality). Enntity adds staggered C4, prompt-logprob fidelity, and 2-hop long-context needles.

Comparison `qwen4-35b-a3b-sparkqwen` · suite `58fa117e33db`

## RigMark Quality · task completion

| Task | Checks passed | Finished | Seconds | Output tokens |
|---|---|---|---:|---:|
| python-expiry | True | True | 24.80 | 1444 |
| node-idempotency | True | True | 20.50 | 1874 |
| go-worker-pool | True | True | 89.50 | 5767 |
| go-transfer-ledger | True | True | 143.70 | 10026 |
| statement-redact | False | False | 79.60 | 8374 |
| stock-transfer | True | True | 10.50 | 424 |
| payment-recovery | True | True | 16.70 | 851 |
| ticket-routing | True | True | 5.90 | 228 |
| evidence-revisions | True | True | 7.10 | 300 |
| multilingual-evidence | True | True | 6.80 | 345 |
| long-context-retrieval | True | True | 4.30 | 111 |
| security-boundary | False | True | 8.40 | 649 |

## Enntity · distribution fidelity (prompt-logprob NLL)

| Bucket | Scored tokens | Mean NLL (nats) | Perplexity | Non-finite | Seconds |
|---|---:|---:|---:|---:|---:|
| Short mix | 24,205 | 1.32521 | 3.76 | 0 | 30.92 |
| Long 32K doc | 31,466 | 0.61269 | 1.85 | 0 | 33.10 |
| Overall | 55,671 | 0.92249 | 2.52 | 0 | 64.02 |

## Enntity · long-context 2-hop needles

Overall: **24/24** (100.00%) in 131.86 s.

| Target depth | Median prompt tokens | Passed | Seconds |
|---:|---:|---:|---:|
| 16384 | 19,113 | 6/6 | 8.98 |
| 32768 | 38,153 | 6/6 | 16.25 |
| 65536 | 76,233 | 6/6 | 33.12 |
| 131072 | 144,573 | 6/6 | 73.51 |

## RigMark · generation, median

| Workload | Tok/s | Last output (s) | Output tokens | Gates |
|---|---:|---:|---:|---:|
| code | 128.96 | 38.48 | 4808 | 4/5 |
| prose | 78.50 | 20.66 | 1582 | 5/5 |
| structured | 225.15 | 4.49 | 997 | 5/5 |

## RigMark · concurrency

Code prompts started together, 256 output tokens each, median of 3 rounds. Aggregate throughput includes prefill and scheduling.

| Requests | Aggregate tok/s | Per-stream tok/s | Per-stream TTFT (s) |
|---:|---:|---:|---:|
| 1 | 98.52 | 107.11 | 0.12 |
| 2 | 147.53 | 82.07 | 0.15 |
| 4 | 223.19 | 60.15 | 0.23 |
| 8 | 312.06 | 44.73 | 0.45 |

## SparkGLM · staggered C4

| Round | Wall (s) | Stream TTFT (s) | Longest visible gap (s) | Full streams |
|---|---:|---|---:|---|
| warmup | 26.96 | 3.11, 11.64, 15.50, 4.85 | 0.80 | True |
| 1 | 26.97 | 3.11, 11.63, 15.48, 4.85 | 0.80 | True |
| 2 | 26.53 | 3.10, 11.60, 15.41, 4.83 | 0.81 | True |
| 3 | 26.69 | 3.10, 11.62, 15.44, 4.84 | 0.80 | True |

Median measured wall time **26.69 s**.

## RigMark · prefill

| Prompt tokens | First TTFT (s) | First tok/s | Replay TTFT (s) | Replay tok/s | First cache evidence |
|---:|---:|---:|---:|---:|---|
| 8192 | 1.53 | 5,361.58 | 0.08 | 108,418.59 | zero cached tokens reported |
| 32768 | 6.01 | 5,447.69 | 0.08 | 393,486.72 | zero cached tokens reported |
| 65536 | 12.62 | 5,191.00 | 0.09 | 710,432.75 | zero cached tokens reported |
| 131072 | 28.82 | 4,548.59 | 0.11 | 1,236,155.12 | zero cached tokens reported |

Outside the declared context limit including output reserve: 262144.
