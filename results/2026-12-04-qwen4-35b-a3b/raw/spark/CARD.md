# qwen4-35b-a3b-atlas · SparkModelBench

1x NVIDIA DGX Spark (GB10, 128 GB) · SparkQwen 0.9.0 (Atlas, Enntity/atlas feat/qwen4-35b-a3b @ 7727f826f)

Serving measurements and quality tasks by **Alex Ellis, OpenFaaS Ltd**. [RigMark](https://github.com/alexellis/rigmark) · [RigMark Quality](https://github.com/alexellis/rigmark-quality). Enntity adds staggered C4, prompt-logprob fidelity, and 2-hop long-context needles.

Comparison `qwen4-35b-a3b-sparkqwen` · suite `58fa117e33db`

## RigMark Quality · task completion

| Task | Checks passed | Finished | Seconds | Output tokens |
|---|---|---|---:|---:|
| python-expiry | True | True | 24.30 | 911 |
| node-idempotency | True | True | 20.60 | 1856 |
| go-worker-pool | False | True | 51.30 | 2294 |
| go-transfer-ledger | False | True | 93.30 | 3820 |
| statement-redact | False | True | 33.10 | 2148 |
| stock-transfer | True | True | 11.20 | 458 |
| payment-recovery | True | True | 13.00 | 565 |
| ticket-routing | True | True | 5.70 | 199 |
| evidence-revisions | True | True | 7.30 | 278 |
| multilingual-evidence | True | True | 6.60 | 337 |
| long-context-retrieval | True | True | 4.10 | 83 |
| security-boundary | False | True | 9.80 | 682 |

## Enntity · distribution fidelity (prompt-logprob NLL)

| Bucket | Scored tokens | Mean NLL (nats) | Perplexity | Non-finite | Seconds |
|---|---:|---:|---:|---:|---:|
| Short mix | 24,205 | 1.32533 | 3.76 | 0 | 30.54 |
| Long 32K doc | 31,466 | 0.61770 | 1.85 | 0 | 32.77 |
| Overall | 55,671 | 0.92537 | 2.52 | 0 | 63.32 |

## Enntity · long-context 2-hop needles

Overall: **24/24** (100.00%) in 132.34 s.

| Target depth | Median prompt tokens | Passed | Seconds |
|---:|---:|---:|---:|
| 16384 | 19,113 | 6/6 | 9.27 |
| 32768 | 38,153 | 6/6 | 16.37 |
| 65536 | 76,233 | 6/6 | 33.22 |
| 131072 | 144,573 | 6/6 | 73.48 |

## RigMark · generation, median

| Workload | Tok/s | Last output (s) | Output tokens | Gates |
|---|---:|---:|---:|---:|
| code | 128.07 | 38.48 | 5047 | 4/5 |
| prose | 75.73 | 18.42 | 1411 | 5/5 |
| structured | 215.60 | 3.84 | 798 | 5/5 |

## RigMark · concurrency

Code prompts started together, 256 output tokens each, median of 3 rounds. Aggregate throughput includes prefill and scheduling.

| Requests | Aggregate tok/s | Per-stream tok/s | Per-stream TTFT (s) |
|---:|---:|---:|---:|
| 1 | 110.61 | 117.66 | 0.11 |
| 2 | 176.01 | 94.80 | 0.15 |
| 4 | 204.82 | 58.19 | 0.28 |
| 8 | 309.82 | 43.49 | 0.45 |

## SparkGLM · staggered C4

| Round | Wall (s) | Stream TTFT (s) | Longest visible gap (s) | Full streams |
|---|---:|---|---:|---|
| warmup | 26.52 | 3.10, 11.62, 15.45, 4.85 | 0.80 | True |
| 1 | 26.05 | 3.11, 11.66, 15.49, 4.87 | 0.81 | True |
| 2 | 26.06 | 3.11, 11.63, 15.49, 4.86 | 0.80 | True |
| 3 | 25.69 | 3.12, 11.61, 15.44, 4.84 | 0.80 | True |

Median measured wall time **26.05 s**.

## RigMark · prefill

| Prompt tokens | First TTFT (s) | First tok/s | Replay TTFT (s) | Replay tok/s | First cache evidence |
|---:|---:|---:|---:|---:|---|
| 8192 | 1.54 | 5,334.85 | 0.08 | 106,408.96 | zero cached tokens reported |
| 32768 | 6.02 | 5,439.69 | 0.08 | 388,545.68 | zero cached tokens reported |
| 65536 | 12.66 | 5,177.48 | 0.09 | 714,849.80 | zero cached tokens reported |
| 131072 | 28.85 | 4,543.45 | 0.11 | 1,222,800.63 | zero cached tokens reported |

Outside the declared context limit including output reserve: 262144.
