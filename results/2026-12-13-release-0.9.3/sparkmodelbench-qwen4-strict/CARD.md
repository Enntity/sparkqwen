# qwen4-35b-a3b-atlas · SparkModelBench

1x DGX Spark (GB10) · SparkQwen 0.9.3 (Strict)

Serving measurements and quality tasks by **Alex Ellis, OpenFaaS Ltd**. [RigMark](https://github.com/alexellis/rigmark) · [RigMark Quality](https://github.com/alexellis/rigmark-quality). Enntity adds staggered C4, prompt-logprob fidelity, and 2-hop long-context needles.

Comparison `sparkmodelbench-v1` · suite `f1d03aa74b62`

## RigMark Quality · task completion

| Task | Checks passed | Finished | Seconds | Output tokens |
|---|---|---|---:|---:|
| python-expiry | True | True | 19.90 | 830 |
| node-idempotency | True | True | 29.80 | 2606 |
| go-worker-pool | False | True | 81.90 | 3193 |
| go-transfer-ledger | True | True | 84.90 | 4045 |
| statement-redact | False | True | 67.00 | 4049 |
| stock-transfer | True | True | 11.00 | 464 |
| payment-recovery | True | True | 13.30 | 567 |
| ticket-routing | True | True | 7.70 | 344 |
| evidence-revisions | True | True | 6.00 | 290 |
| multilingual-evidence | True | True | 6.10 | 309 |
| long-context-retrieval | True | True | 9.70 | 135 |
| security-boundary | False | True | 14.90 | 845 |

## Enntity · distribution fidelity (prompt-logprob NLL)

| Bucket | Scored tokens | Mean NLL (nats) | Perplexity | Non-finite | Seconds |
|---|---:|---:|---:|---:|---:|
| Short mix | 24,205 | 1.31669 | 3.73 | 0 | 36.01 |
| Long 32K doc | 31,466 | 0.60714 | 1.84 | 0 | 35.09 |
| Overall | 55,671 | 0.91565 | 2.50 | 0 | 71.10 |

## Enntity · long-context 2-hop needles

Overall: **24/24** (100.00%) in 300.01 s.

| Target depth | Median prompt tokens | Passed | Seconds |
|---:|---:|---:|---:|
| 16384 | 19,113 | 6/6 | 17.20 |
| 32768 | 38,153 | 6/6 | 31.59 |
| 65536 | 76,233 | 6/6 | 62.59 |
| 131072 | 144,573 | 6/6 | 188.63 |

## RigMark · generation, median

| Workload | Tok/s | Last output (s) | Output tokens | Gates |
|---|---:|---:|---:|---:|
| code | 100.20 | 69.76 | 7202 | 5/5 |
| prose | 57.82 | 20.88 | 1183 | 5/5 |
| structured | 219.43 | 4.71 | 997 | 5/5 |

## RigMark · concurrency

Code prompts started together, 256 output tokens each, median of 3 rounds. Aggregate throughput includes prefill and scheduling.

| Requests | Aggregate tok/s | Per-stream tok/s | Per-stream TTFT (s) |
|---:|---:|---:|---:|
| 1 | 85.80 | 91.16 | 0.18 |
| 2 | 108.11 | 58.08 | 0.25 |
| 4 | 168.18 | 46.37 | 0.32 |
| 8 | 242.41 | 34.04 | 0.49 |

## SparkGLM · staggered C4

| Round | Wall (s) | Stream TTFT (s) | Longest visible gap (s) | Full streams |
|---|---:|---|---:|---|
| warmup | 28.28 | 3.49, 6.27, 9.14, 12.11 | 1.33 | True |
| 1 | 28.79 | 3.49, 6.27, 9.12, 12.02 | 1.31 | True |
| 2 | 28.89 | 3.47, 6.24, 9.10, 11.98 | 1.33 | True |
| 3 | 29.08 | 3.48, 6.25, 9.11, 12.05 | 1.38 | True |

Median measured wall time **28.89 s**.

## RigMark · prefill

| Prompt tokens | First TTFT (s) | First tok/s | Replay TTFT (s) | Replay tok/s | First cache evidence |
|---:|---:|---:|---:|---:|---|
| 8192 | 1.60 | 5,107.35 | 0.02 | 345,260.67 | zero cached tokens reported |
| 32768 | 6.23 | 5,257.11 | 0.03 | 1,253,605.72 | zero cached tokens reported |
| 65536 | 12.56 | 5,218.36 | 0.03 | 2,068,229.87 | zero cached tokens reported |
| 131072 | 25.84 | 5,073.35 | 0.04 | 3,089,280.66 | zero cached tokens reported |
| 262144 | 55.96 | 4,684.81 | 0.06 | 4,555,381.78 | zero cached tokens reported |
