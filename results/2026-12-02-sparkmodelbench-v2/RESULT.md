<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# SparkModelBench v2 · Qwen3.8-Flash-Next and Qwen3.8-27B quality, recall, and distribution fidelity (2026-12-02)

Backfill of the three [SparkModelBench v2](https://enntity.github.io/sparkmodelbench/) default quality and fidelity lanes (`quality` expanded to 12 tasks, `needles` 24-query 2-hop retrieval across 16K–128K, and `fidelity` teacher-forced prompt-logprob NLL over 46 short chunks + a contiguous ~32K codebase document) on idle NVIDIA DGX Sparks, paired with the December 1–2 serving measurements from [`2026-12-01-release-0.8.0/RESULT.md`](../2026-12-01-release-0.8.0/RESULT.md).

## Qwen3.8-Flash-Next (2× DGX Spark, TP=2)

| Metric (`n=1` quality / 24 needles / 47 fidelity chunks) | **SparkQwen 0.8.0 (`8x262k`)** | KindlingAI `gr8 v1.2.0` | MiaAI-Lab vLLM `v0.30.0` |
|---|---:|---:|---:|
| Weights / KV cache | FP4-Local · BF16 KV | EXLR8 3.00-bit · INT4/FP8 KV | NVFP4 · BF16 KV |
| **SparkIndex (0–100)** | **94.8** | 85.2 | 87.1 |
| **RigMark Quality (12 tasks, 300 s)** | **11/12** (878.1 s) | **11/12** (**553.1 s**) | 10/12 (927.2 s) |
| Failed quality tasks | `statement-redact` | `statement-redact` | `go-transfer-ledger`, `statement-redact` |
| **2-hop Needles (16K–128K)** | **24/24** (282.1 s) | **24/24** (603.1 s) | **24/24** (**226.2 s**) |
| **Fidelity · short NLL (24,205 tok)** | **1.4188** (Δ `-0.0060`) | 1.3888 (Δ `-0.0360`) | **1.4308** (Δ `+0.0060`) |
| **Fidelity · 32K NLL (31,466 tok)** | **0.6144** (Δ `+0.0013`) | *capped (>1,024 prompt logprobs)* | **0.6118** (Δ `-0.0013`) |
| Prompt-logprob API mode | `echo` | `prompt_logprobs` | `echo` |

### Flash-Next SparkIndex pillars

| Contender | Total | Quality (25) | Recall & Fidelity (20) | C4 (20) | Prefill (15) | Decode (12) | Concurrency (8) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **SparkQwen 0.8.0 (`8x262k`)** | **94.8** | 23.0 | **20.0** | 18.5 | **15.0** | 10.3 | **8.0** |
| MiaAI-Lab vLLM `v0.30.0` | 87.1 | 21.7 | **20.0** | 18.2 | 13.9 | 6.5 | 6.9 |
| KindlingAI `gr8 v1.2.0` | 85.2 | **23.3** | 17.1 | **18.7** | 7.1 | **12.0** | 7.0 |

## Qwen3.8-27B (1× DGX Spark, TP=1)

| Metric (`n=1` quality / 24 needles / 47 fidelity chunks) | **SparkQwen 0.8.0 (`27b-max`)** | MiaAI-Lab SGLang + DFlash2 | TensorFold Native `v1.3.7` |
|---|---:|---:|---:|
| Weights / KV cache | NVFP4-QAD + TandemLLM · BF16 KV | NVFP4/FP8/BF16 head · FP8 KV | NVFP4/FP8 · FP8 KV |
| **SparkIndex (0–100)** | **92.0** | 82.7 | 78.8 |
| **RigMark Quality (12 tasks, 300 s)** | **10/12** (797.5 s) | **10/12** (937.2 s) | 9/12 (**522.3 s**) |
| Failed quality tasks | `statement-redact`, `security-boundary` | `statement-redact`, `security-boundary` | `go-worker-pool`, `statement-redact`, `security-boundary` |
| **2-hop Needles (16K–128K)** | **24/24** (665.9 s) | **24/24** (**654.0 s**) | **24/24** (1,581.7 s) |
| **Fidelity · short NLL (24,205 tok)** | **1.3594** (Δ `-0.0010`) | **1.3614** (Δ `+0.0010`) | *unsupported (HTTP 400)* |
| **Fidelity · 32K NLL (31,466 tok)** | **0.6264** (Δ `-0.0016`) | **0.6296** (Δ `+0.0016`) | *unsupported (HTTP 400)* |
| Prompt-logprob API mode | `echo` | `echo` (`--mem-fraction-static 0.50`) | — |

### 27B SparkIndex pillars

| Contender | Total | Quality (25) | Recall & Fidelity (20) | C4 (20) | Prefill (15) | Decode (12) | Concurrency (8) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **SparkQwen 0.8.0 (`27b-max`)** | **92.0** | **21.7** | **20.0** | **18.1** | **14.7** | 10.8 | 6.7 |
| MiaAI-Lab SGLang + DFlash2 | 82.7 | **21.7** | **20.0** | 17.3 | 10.9 | 6.1 | 6.9 |
| TensorFold Native `v1.3.7` | 78.8 | 20.0 | 15.6 | 16.4 | 6.7 | **12.0** | **8.0** |

## Observations

- **Flash-Next:** Official NVFP4 checkpoints on SparkQwen and MiaAI-Lab vLLM agree within `±0.0060` nats short and `±0.0013` nats at 32K across identical token counts (`24,205` short / `31,466` 32K, zero non-finite logprobs). KindlingAI `gr8` (3.00-bit EXLR8 re-quant) shows a `-0.0360`-nat short-corpus drift relative to the official NVFP4 anchor (lower raw NLL on high-entropy prose from logit smoothing, higher NLL on code chunks), rejects prompt logprobs past 1,024 tokens, and lacks prefix-cache replay (`10.34 s` vs `0.28 s` on MiaAI-Lab vLLM and `0.18 s` on SparkQwen).
- **27B:** SparkQwen and MiaAI-Lab SGLang agree within `±0.0010` nats short and `±0.0016` nats at 32K, tie on cold prefill (`8.7/9` each — MiaAI leads 8K/32K, SparkQwen leads 64K/128K), and both pass `10/12` quality tasks (failing `statement-redact` and `security-boundary` at `n=1`). TensorFold Native `v1.3.7` leads raw decode (`12.0/12`) and concurrency (`8.0/8`), but passed `9/12` quality (also failing `go-worker-pool`), has no prefix-cache replay (`25.8 s`), and returns HTTP 400 on prompt logprobs, putting MiaAI-Lab SGLang ahead of TensorFold on SparkIndex (`82.7` vs `78.8`).
- MiaAI-Lab SGLang's fidelity pass ran with `--mem-fraction-static 0.50` so SGLang's unchunked `(31498 × 248320)` FP32 prompt-logits allocation fit safely in unified memory without changing model weights or numerics.

## Receipts

Unedited `result.json`, `needles.json`, and `fidelity.json` files sit under `raw/` and are covered by `SHA256SUMS`. Interactive charts and per-task drilldowns live on the [SparkModelBench Public Leaderboard](https://enntity.github.io/sparkmodelbench/).
