<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# Qwen4-35B-A3B on one DGX Spark (SparkQwen 0.9.0)

Measured on 2026-12-04 on one idle NVIDIA DGX Spark (GB10, 128 GB, TP=1) with
[SparkModelBench v2](https://enntity.github.io/sparkmodelbench/) (RigMark 1.3.0,
suite `58fa117e33db`, low reasoning effort, temperature 0, 7 lanes: decode,
prefill, staggered C4, 12-task RigMark Quality, 24-query 16K–128K 2-hop
needles, short + 32K prompt-logprob fidelity, and C1/C2/C4/C8 concurrency).

## Configuration

- **Engine pin:** `Enntity/atlas` `feat/qwen4-35b-a3b` at
  `7727f826f3ca94100e3c542def34f0a800220f6e` (tree
  `970ba14f8c09e011cf7ea56535f53e2f931ee921`), kernel target `qwen4-35b-a3b`.
- **Target checkpoint:** `RadixArk/Qwen4-35B-A3B-NVFP4` at
  `7d83fac3c8f038eebf69d6373e332853fb5001a7` (derived from `Qwen/Qwen4-35B-A3B`,
  Apache-2.0).
- **Drafter:** `RadixArk/Qwen4-35B-A3B-Dflash2` at
  `cb9d9b21871526620506c9a6fb4d3f5ffff1bdc7` (gamma 8, 2,048 sliding window,
  next-layer `hc_pre` mixed read-out taps at layers 20, 24, 28, 32, and 36,
  NVFP4 drafter twins, `ATLAS_DFLASH_CONF_WIDTH=1`, batch ladder
  `2:5,4:4,8:3,16:2,32:2,48:1`).
- **Profile:** default `qwen4` (`32 × 262,144` slots, util `0.85`, pure BF16 KV,
  prefix caching with 32 SSM snapshots, `--tool-guard=on`).
  - `spark` mode: load-time BF16→MXFP8 GDN, QSA full-attention, and
    shared-expert projections plus per-row FP8 `lm_head`; shared BF16 KV pool
    **2,113,536 tokens** (132,096 blocks, 41.6 GB).
  - `strict` mode: zero target weight requantization (checkpoint BF16 GDN, QSA
    full-attention, shared experts, and `lm_head`, checkpoint NVFP4 routed
    experts, checkpoint FP8 PLE); shared BF16 KV pool **2,076,816 tokens**
    (129,801 blocks, 40.9 GB).

## SparkModelBench v2 head-to-head

Reference comparison against the published TensorFold Native v1.3.8 receipt
(`qwen4-35b-drowzeys-tf138`, measured on the same checkpoint and drafter on one
DGX Spark, `CONTEXT=262144`, 8 parallel streams, `--prompt-cache-gib 0`,
recorded in `enntity/sparkmodelbench`). Decode numbers are medians of 5 runs;
prefill numbers are medians of 3 cold/warm pairs per depth; concurrency numbers
are medians of 3 rounds per width; staggered C4 is the median of 3 measured
rounds after 1 warmup; RigMark Quality is `n=1` per task (300 s cap); needles
are 24 queries (6 per depth); fidelity covers 55,671 scored tokens (24,205
short mix + 31,466 long 32K).

| SparkModelBench v2 metric | SparkQwen 0.9.0 (`spark`) | SparkQwen 0.9.0 (`strict`) | TensorFold Native v1.3.8 |
|---|---:|---:|---:|
| Weights / KV cache | NVFP4 Experts · MXFP8 Dense · BF16 KV (2.11M) | NVFP4 Experts · BF16 Dense · BF16 KV (2.08M) | NVFP4 Experts · BF16 Dense (8×262K) |
| **SparkIndex (0–100)** | **93.0** | **84.4** | 69.1 |
| RigMark Quality (12 tasks, `n=1`) | 8/12 (280.3 s) | **9/12** (389.0 s) | **9/12** (486.8 s) |
| 2-hop Needles (16K–128K, 24 queries) | **24/24** (**132.34 s**) | **24/24** (144.94 s) | **24/24** (478.72 s) |
| Fidelity · short mix NLL (24,205 tok) | **1.32533** (`-0.00096` vs strict) | **1.32629** (unmodified NVFP4) | *unsupported (HTTP 400)* |
| Fidelity · long 32K NLL (31,466 tok) | **0.61770** (`+0.00119` vs strict) | **0.61651** (unmodified NVFP4) | *unsupported (HTTP 400)* |
| Fidelity · overall NLL (55,671 tok, 0 non-finite) | **0.92537** (`+0.00026`) | **0.92511** | *unsupported* |
| Code decode (median tok/s, gates) | **128.07** (4/5) | 99.46 (**5/5**) | 111.74 (**5/5**) |
| Prose decode (median tok/s, gates) | **75.73** (5/5) | 55.39 (5/5) | 59.82 (5/5) |
| Structured decode (median tok/s, gates) | **215.60** (5/5) | 140.00 (5/5) | 179.85 (5/5) |
| Cold prefill 8K / 32K / 64K / 128K (tok/s) | **5,335 / 5,440 / 5,177 / 4,543** | 4,901 / 4,972 / 4,763 / 4,230 | *failed (`cache_salt` 400)*¹ |
| Immediate replay 8K / 32K / 64K / 128K (TTFT) | **0.08 / 0.08 / 0.09 / 0.11 s** | 0.09 / 0.10 / 0.10 / 0.12 s | *unsupported* |
| Immediate replay 128K effective rate (tok/s) | **1,222,801** | 1,098,685 | *unsupported* |
| Staggered C4 (4×16K) median wall | **26.05 s** | 33.44 s | 30.31 s |
| Staggered C4 Stream-0 TTFT / max visible gap | **3.11 s** / **0.80 s** | 3.43 s / 0.90 s | 4.63 s / 14.01 s |
| Concurrency C1 / C2 / C4 / C8 agg (tok/s) | **110.61 / 176.01 / 204.82 / 309.82** | 77.57 / 92.38 / 130.62 / 168.86 | 88.94 / 128.90 / 189.50 / 197.57 |

¹ TensorFold Native v1.3.8 rejected RigMark's `cache_salt` field with HTTP 400.
Its published leaderboard entry records an auxiliary no-salt `/v1/completions`
probe of 4,035 / 3,894 / 3,763 / 3,552 tok/s at 8K / 32K / 64K / 128K. Against
those no-salt numbers, `spark` is +28% to +40% faster and `strict` is +19% to
+28% faster.

## Strict vs Spark trade-off and limits

- **Fidelity cost of `spark` mode:** Load-time BF16→MXFP8 conversion of the
  dense projections and per-row FP8 `lm_head` shifted overall prompt-logprob NLL
  by **+0.00026 nats/token** over `strict` across 55,671 tokens (`-0.00096`
  short mix, `+0.00119` long 32K, 0 non-finite), while delivering +28.7% code
  decode, +36.7% prose decode, +54.0% structured decode, +83.5% C8 aggregate
  concurrency, and +9.4% 32K cold prefill.
- **Decode gate note (`spark`):** Run 1 of `decode/code` in `spark` mode reached
  the 8,192-token output cap at temperature 0 (`120.9 tok/s`, 4/5 code gates,
  14/15 overall). Runs 2–5 finished normally (`126.3–136.2 tok/s`). `strict`
  passed 15/15 gates.
- **Quality failures (`n=1`):** Both modes failed `statement-redact` (hidden
  redaction cases) and `security-boundary` (refusal rubric). In `strict`,
  `go-worker-pool` passed all four checks including `gofmt` (9/12), while
  `go-transfer-ledger` passed `acceptance`, `public_tests`, and
  `regression_test_added` and missed only `gofmt` on model-written test
  alignment. In `spark`, both Go tasks passed `acceptance`, `public_tests`, and
  `regression_test_added` and missed only `gofmt` on test file alignment (8/12).

## Raw receipts

Unedited SparkModelBench v2 outputs live in [`raw/spark/`](raw/spark/) and
[`raw/strict/`](raw/strict/), verified by [`SHA256SUMS`](SHA256SUMS):

```sh
cd results/2026-12-04-qwen4-35b-a3b && sha256sum -c SHA256SUMS
```
