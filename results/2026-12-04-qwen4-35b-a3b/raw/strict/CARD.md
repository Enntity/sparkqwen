# qwen4-35b-a3b-atlas · SparkModelBench

1x NVIDIA DGX Spark (GB10, 128 GB) · SparkQwen 0.9.0 (Atlas, Enntity/atlas feat/qwen4-35b-a3b @ 7727f826f)

Serving measurements and quality tasks by **Alex Ellis, OpenFaaS Ltd**. [RigMark](https://github.com/alexellis/rigmark) · [RigMark Quality](https://github.com/alexellis/rigmark-quality). Enntity adds staggered C4, prompt-logprob fidelity, and 2-hop long-context needles.

Comparison `qwen4-35b-a3b-sparkqwen` · suite `58fa117e33db`

## RigMark Quality · task completion

| Task | Checks passed | Finished | Seconds | Output tokens |
|---|---|---|---:|---:|
| python-expiry | True | True | 25.60 | 1091 |
| node-idempotency | True | True | 32.90 | 2089 |
| go-worker-pool | True | True | 150.30 | 3740 |
| go-transfer-ledger | False | True | 68.30 | 2803 |
| statement-redact | False | True | 31.70 | 1457 |
| stock-transfer | True | True | 9.80 | 293 |
| payment-recovery | True | True | 15.70 | 615 |
| ticket-routing | True | True | 6.70 | 220 |
| evidence-revisions | True | True | 8.50 | 262 |
| multilingual-evidence | True | True | 9.60 | 375 |
| long-context-retrieval | True | True | 5.00 | 100 |
| security-boundary | False | True | 24.90 | 1355 |

## Enntity · distribution fidelity (prompt-logprob NLL)

| Bucket | Scored tokens | Mean NLL (nats) | Perplexity | Non-finite | Seconds |
|---|---:|---:|---:|---:|---:|
| Short mix | 24,205 | 1.32629 | 3.77 | 0 | 32.41 |
| Long 32K doc | 31,466 | 0.61651 | 1.85 | 0 | 34.69 |
| Overall | 55,671 | 0.92511 | 2.52 | 0 | 67.10 |

## Enntity · long-context 2-hop needles

Overall: **24/24** (100.00%) in 144.94 s.

| Target depth | Median prompt tokens | Passed | Seconds |
|---:|---:|---:|---:|
| 16384 | 19,113 | 6/6 | 10.90 |
| 32768 | 38,153 | 6/6 | 18.60 |
| 65536 | 76,233 | 6/6 | 36.48 |
| 131072 | 144,573 | 6/6 | 78.96 |

## RigMark · generation, median

| Workload | Tok/s | Last output (s) | Output tokens | Gates |
|---|---:|---:|---:|---:|
| code | 99.46 | 27.43 | 2722 | 5/5 |
| prose | 55.39 | 27.59 | 1522 | 5/5 |
| structured | 140.00 | 5.77 | 797 | 5/5 |

## RigMark · concurrency

Code prompts started together, 256 output tokens each, median of 3 rounds. Aggregate throughput includes prefill and scheduling.

| Requests | Aggregate tok/s | Per-stream tok/s | Per-stream TTFT (s) |
|---:|---:|---:|---:|
| 1 | 77.57 | 81.79 | 0.13 |
| 2 | 92.38 | 48.81 | 0.20 |
| 4 | 130.62 | 35.31 | 0.35 |
| 8 | 168.86 | 23.12 | 0.56 |

## SparkGLM · staggered C4

| Round | Wall (s) | Stream TTFT (s) | Longest visible gap (s) | Full streams |
|---|---:|---|---:|---|
| warmup | 34.33 | 3.44, 12.95, 17.26, 5.64 | 0.91 | True |
| 1 | 33.44 | 3.43, 12.97, 17.26, 5.64 | 0.90 | True |
| 2 | 34.51 | 3.42, 12.97, 17.26, 5.65 | 0.91 | True |
| 3 | 33.04 | 3.43, 12.96, 17.24, 5.65 | 0.91 | True |

Median measured wall time **33.44 s**.

## RigMark · prefill

| Prompt tokens | First TTFT (s) | First tok/s | Replay TTFT (s) | Replay tok/s | First cache evidence |
|---:|---:|---:|---:|---:|---|
| 8192 | 1.67 | 4,901.38 | 0.09 | 91,366.37 | zero cached tokens reported |
| 32768 | 6.59 | 4,971.91 | 0.10 | 333,360.46 | zero cached tokens reported |
| 65536 | 13.76 | 4,762.98 | 0.10 | 624,152.38 | zero cached tokens reported |
| 131072 | 30.98 | 4,230.46 | 0.12 | 1,098,684.82 | zero cached tokens reported |

Outside the declared context limit including output reserve: 262144.
