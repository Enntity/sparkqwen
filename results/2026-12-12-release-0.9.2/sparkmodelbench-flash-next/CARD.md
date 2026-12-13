# qwen3.8-flash-next-atlas · SparkModelBench

2x NVIDIA DGX Spark (GB10, 128 GB unified memory each) · SparkQwen perf/q38fn-biglevers-1212 @ 609d068b8 (spark-w3d, EP2 I=640, exact-direct replay, FP8 QSA prefill, MXFP8/FP8 mHC prefill pipeline, swizzled FP8 mHC decode, exact Q2-screened BF16 top-K lm_head, native MTP K<=16 adaptive depth + single-seq TP2 draft split)

Serving measurements and quality tasks by **Alex Ellis, OpenFaaS Ltd**. [RigMark](https://github.com/alexellis/rigmark) · [RigMark Quality](https://github.com/alexellis/rigmark-quality). Enntity adds staggered C4, prompt-logprob fidelity, and 2-hop long-context needles.

Comparison `sq38fn-biglevers-20261212` · suite `f1d03aa74b62`

## RigMark Quality · task completion

| Task | Checks passed | Finished | Seconds | Output tokens |
|---|---|---|---:|---:|
| python-expiry | True | True | 36.80 | 1465 |
| node-idempotency | True | True | 89.00 | 5106 |
| go-worker-pool | True | True | 91.20 | 3365 |
| go-transfer-ledger | True | True | 224.00 | 10188 |
| statement-redact | True | True | 222.40 | 11390 |
| stock-transfer | True | True | 12.40 | 408 |
| payment-recovery | True | True | 20.30 | 785 |
| ticket-routing | True | True | 10.80 | 391 |
| evidence-revisions | True | True | 9.20 | 380 |
| multilingual-evidence | True | True | 8.80 | 386 |
| long-context-retrieval | True | True | 5.90 | 151 |
| security-boundary | True | True | 6.40 | 461 |

## Enntity · distribution fidelity (prompt-logprob NLL)

| Bucket | Scored tokens | Mean NLL (nats) | Perplexity | Non-finite | Seconds |
|---|---:|---:|---:|---:|---:|
| Short mix | 24,205 | 1.41533 | 4.12 | 0 | 39.07 |
| Long 32K doc | 31,466 | 0.61205 | 1.84 | 0 | 35.80 |
| Overall | 55,671 | 0.96131 | 2.62 | 0 | 74.87 |

## Enntity · long-context 2-hop needles

Overall: **24/24** (100.00%) in 242.33 s.

| Target depth | Median prompt tokens | Passed | Seconds |
|---:|---:|---:|---:|
| 16384 | 19,131 | 6/6 | 21.23 |
| 32768 | 38,171 | 6/6 | 39.62 |
| 65536 | 76,251 | 6/6 | 71.53 |
| 131072 | 144,591 | 6/6 | 109.95 |

## RigMark · generation, median

| Workload | Tok/s | Last output (s) | Output tokens | Gates |
|---|---:|---:|---:|---:|
| code | 129.87 | 14.39 | 1836 | 5/5 |
| prose | 70.85 | 18.51 | 1300 | 5/5 |
| structured | 167.07 | 3.80 | 606 | 5/5 |

## RigMark · concurrency

Code prompts started together, 256 output tokens each, median of 3 rounds. Aggregate throughput includes prefill and scheduling.

| Requests | Aggregate tok/s | Per-stream tok/s | Per-stream TTFT (s) |
|---:|---:|---:|---:|
| 1 | 88.62 | 94.34 | 0.18 |
| 2 | 136.49 | 75.25 | 0.24 |
| 4 | 207.45 | 58.71 | 0.37 |
| 8 | 310.03 | 43.80 | 0.58 |

## SparkGLM · staggered C4

| Round | Wall (s) | Stream TTFT (s) | Longest visible gap (s) | Full streams |
|---|---:|---|---:|---|
| warmup | 23.08 | 3.13, 8.55, 10.79, 3.35 | 2.63 | True |
| 1 | 23.20 | 3.13, 8.50, 10.76, 3.30 | 2.65 | True |
| 2 | 23.08 | 3.14, 8.52, 10.77, 3.32 | 2.64 | True |
| 3 | 23.03 | 3.12, 8.54, 10.81, 3.32 | 2.64 | True |

Median measured wall time **23.08 s**.

## RigMark · prefill

| Prompt tokens | First TTFT (s) | First tok/s | Replay TTFT (s) | Replay tok/s | First cache evidence |
|---:|---:|---:|---:|---:|---|
| 8192 | 1.35 | 6,058.53 | 0.03 | 265,637.67 | zero cached tokens reported |
| 32768 | 5.15 | 6,367.59 | 0.05 | 612,600.49 | zero cached tokens reported |
| 65536 | 10.50 | 6,239.87 | 0.09 | 695,792.50 | zero cached tokens reported |
| 131072 | 22.10 | 5,929.83 | 0.21 | 632,837.32 | zero cached tokens reported |

Outside the declared context limit including output reserve: 262144.
