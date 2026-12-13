# qwen4-35b-a3b-atlas · SparkModelBench

1x DGX Spark (GB10) · SparkQwen 0.9.3 (Spark)

Serving measurements and quality tasks by **Alex Ellis, OpenFaaS Ltd**. [RigMark](https://github.com/alexellis/rigmark) · [RigMark Quality](https://github.com/alexellis/rigmark-quality). Enntity adds staggered C4, prompt-logprob fidelity, and 2-hop long-context needles.

Comparison `sparkmodelbench-v1` · suite `f1d03aa74b62`

## RigMark Quality · task completion

| Task | Checks passed | Finished | Seconds | Output tokens |
|---|---|---|---:|---:|
| python-expiry | True | True | 19.00 | 1231 |
| node-idempotency | True | True | 24.30 | 3566 |
| go-worker-pool | True | True | 77.10 | 4125 |
| go-transfer-ledger | True | True | 64.00 | 3764 |
| statement-redact | False | False | 59.10 | 8383 |
| stock-transfer | True | True | 7.60 | 453 |
| payment-recovery | True | True | 9.40 | 670 |
| ticket-routing | True | True | 5.40 | 304 |
| evidence-revisions | True | True | 5.10 | 311 |
| multilingual-evidence | True | True | 4.00 | 295 |
| long-context-retrieval | True | True | 2.40 | 97 |
| security-boundary | False | True | 7.40 | 930 |

## Enntity · distribution fidelity (prompt-logprob NLL)

| Bucket | Scored tokens | Mean NLL (nats) | Perplexity | Non-finite | Seconds |
|---|---:|---:|---:|---:|---:|
| Short mix | 24,205 | 1.32380 | 3.76 | 0 | 31.60 |
| Long 32K doc | 31,466 | 0.61670 | 1.85 | 0 | 31.29 |
| Overall | 55,671 | 0.92414 | 2.52 | 0 | 62.89 |

## Enntity · long-context 2-hop needles

Overall: **24/24** (100.00%) in 147.72 s.

| Target depth | Median prompt tokens | Passed | Seconds |
|---:|---:|---:|---:|
| 16384 | 19,113 | 6/6 | 8.84 |
| 32768 | 38,153 | 6/6 | 15.82 |
| 65536 | 76,233 | 6/6 | 31.10 |
| 131072 | 144,573 | 6/6 | 91.96 |

## RigMark · generation, median

| Workload | Tok/s | Last output (s) | Output tokens | Gates |
|---|---:|---:|---:|---:|
| code | 203.11 | 13.94 | 2804 | 5/5 |
| prose | 120.50 | 9.56 | 1138 | 5/5 |
| structured | 447.47 | 2.31 | 996 | 5/5 |

## RigMark · concurrency

Code prompts started together, 256 output tokens each, median of 3 rounds. Aggregate throughput includes prefill and scheduling.

| Requests | Aggregate tok/s | Per-stream tok/s | Per-stream TTFT (s) |
|---:|---:|---:|---:|
| 1 | 155.76 | 167.53 | 0.12 |
| 2 | 221.23 | 123.21 | 0.15 |
| 4 | 288.85 | 90.31 | 0.23 |
| 8 | 423.14 | 64.45 | 0.37 |

## SparkGLM · staggered C4

| Round | Wall (s) | Stream TTFT (s) | Longest visible gap (s) | Full streams |
|---|---:|---|---:|---|
| warmup | 13.92 | 1.72, 2.52, 3.40, 4.28 | 1.00 | True |
| 1 | 14.10 | 1.70, 2.50, 3.37, 4.24 | 1.01 | True |
| 2 | 14.65 | 1.71, 2.51, 3.38, 4.25 | 1.00 | True |
| 3 | 13.96 | 1.71, 2.51, 3.38, 4.24 | 1.01 | True |

Median measured wall time **14.10 s**.

## RigMark · prefill

| Prompt tokens | First TTFT (s) | First tok/s | Replay TTFT (s) | Replay tok/s | First cache evidence |
|---:|---:|---:|---:|---:|---|
| 8192 | 0.79 | 10,322.45 | 0.02 | 337,299.79 | zero cached tokens reported |
| 32768 | 3.02 | 10,846.00 | 0.03 | 1,216,468.05 | zero cached tokens reported |
| 65536 | 6.20 | 10,577.72 | 0.03 | 2,108,962.19 | zero cached tokens reported |
| 131072 | 13.07 | 10,031.75 | 0.04 | 3,099,508.13 | zero cached tokens reported |
| 262144 | 30.06 | 8,720.89 | 0.06 | 4,558,154.09 | zero cached tokens reported |
