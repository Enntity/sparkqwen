<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# Qwen4-35B-A3B on one DGX Spark (SparkQwen 0.9.0)

Measured on 2026-12-04 on one idle NVIDIA DGX Spark (GB10, 128 GB, TP=1) with
[SparkModelBench v2](https://enntity.github.io/sparkmodelbench/) (RigMark 1.3.0,
suite `58fa117e33db`, low reasoning effort, temperature 0, 7 lanes: decode,
prefill, staggered C4, 12-task RigMark Quality, 24-query 16K–128K 2-hop
needles, short + 32K prompt-logprob fidelity, and C1/C2/C4/C8 concurrency).

## Configuration

- **Engine pin:** `Enntity/atlas` `feat/qwen4-35b-a3b` at
  `cdf3820e49a3b49a1bf2072a12820b962a1a0374` (tree
  `4e72b3e8ab1baa0aaa1abde5e794a43502b3e605`), kernel target `qwen4-35b-a3b`
  (`strict` measured on `cdf3820e4`, with NVFP4 `spark` zero-regression smoke
  verified on `cdf3820e4`; `spark` benchmark receipts collected at parent commit
  `7727f826f3ca94100e3c542def34f0a800220f6e`, tree
  `970ba14f8c09e011cf7ea56535f53e2f931ee921`).
- **Target checkpoints:**
  - `spark` mode: `RadixArk/Qwen4-35B-A3B-NVFP4` at
    `7d83fac3c8f038eebf69d6373e332853fb5001a7` (derived from `Qwen/Qwen4-35B-A3B`,
    Apache-2.0).
  - `strict` mode (Official Weights): `Qwen/Qwen4-35B-A3B-FP8` at
    `4d35041fcd017a5608bd83bb65388757919d029c` (official Alibaba Cloud Qwen
    release, Apache-2.0, 56.1 GiB — the largest official Qwen4-35B-A3B
    checkpoint that fits natively on one 128 GB DGX Spark; official BF16 is
    113.65 GB).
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
  - `strict` mode: zero target weight requantization of official
    `Qwen/Qwen4-35B-A3B-FP8` (official block-128 FP8 E4M3 routed experts via
    persistent FP8 TC3 decode/verify/replay rows `qwen4_moe_fp8_tc3` + native
    SM120 `m16n8k32` W8A8 grouped prefill `qwen4_moe_w8a8_sm120` + fused
    unpermute/blend, official resident FP8 PLE, and unmodified checkpoint BF16
    GDN, QSA full-attention, shared experts via row-invariant `bf16_gemv_m32`,
    and `lm_head`); shared BF16 KV pool **1,386,816 tokens** (86,676 blocks,
    27.3 GB).

## SparkModelBench v2 head-to-head

Reference comparison against the published TensorFold Native v1.3.8 receipt
(`qwen4-35b-drowzeys-tf138`, measured on `RadixArk/Qwen4-35B-A3B-NVFP4` and the
same DFlash2 drafter on one DGX Spark, `CONTEXT=262144`, 8 parallel streams,
`--prompt-cache-gib 0`, recorded in `enntity/sparkmodelbench`). Decode numbers
are medians of 5 runs; prefill numbers are medians of 3 cold/warm pairs per
depth; concurrency numbers are medians of 3 rounds per width; staggered C4 is
the median of 3 measured rounds after 1 warmup; RigMark Quality is `n=1` per
task (300 s cap); needles are 24 queries (6 per depth); fidelity covers 55,671
scored tokens (24,205 short mix + 31,466 long 32K).

| SparkModelBench v2 metric | SparkQwen 0.9.0 (`spark`) | SparkQwen 0.9.0 (`strict`) | TensorFold Native v1.3.8 |
|---|---:|---:|---:|
| Weights / KV cache | NVFP4 Experts · MXFP8 Dense · BF16 KV (2.11M) | Official Qwen FP8 Experts · BF16 Dense · BF16 KV (1.39M) | NVFP4 Experts · BF16 Dense (8×262K) |
| **SparkIndex (0–100)** | **93.0** | **80.7** | 69.1 |
| RigMark Quality (12 tasks, `n=1`) | 8/12 (**280.3 s**) | **10/12** (644.9 s) | 9/12 (486.8 s) |
| 2-hop Needles (16K–128K, 24 queries) | **24/24** (**132.34 s**) | **24/24** (173.98 s) | **24/24** (478.72 s) |
| Fidelity · short mix NLL (24,205 tok) | 1.32533 (`+0.00971` vs official FP8) | **1.31562** (official FP8 anchor) | *unsupported (HTTP 400)* |
| Fidelity · long 32K NLL (31,466 tok) | 0.61770 (`+0.01045` vs official FP8) | **0.60725** (official FP8 anchor) | *unsupported (HTTP 400)* |
| Fidelity · overall NLL (55,671 tok, 0 non-finite) | 0.92537 (`+0.01012`) | **0.91524** (anchor) | *unsupported* |
| Code decode (median tok/s, gates) | **128.07** (4/5) | 80.86 (**5/5**) | 111.74 (**5/5**) |
| Prose decode (median tok/s, gates) | **75.73** (5/5) | 46.74 (5/5) | 59.82 (5/5) |
| Structured decode (median tok/s, gates) | **215.60** (5/5) | 120.09 (5/5) | 179.85 (5/5) |
| Cold prefill 8K / 32K / 64K / 128K (tok/s) | **5,335 / 5,440 / 5,177 / 4,543** | 3,900 / 4,025 / 3,888 / 3,527 | *failed (`cache_salt` 400)*¹ |
| Immediate replay 8K / 32K / 64K / 128K (TTFT) | **0.08 / 0.08 / 0.09 / 0.11 s** | 0.10 / 0.11 / 0.12 / 0.13 s | *unsupported* |
| Immediate replay 128K effective rate (tok/s) | **1,222,801** | 993,391 | *unsupported* |
| Staggered C4 (4×16K) median wall | **26.05 s** | 40.56 s | 30.31 s |
| Staggered C4 Stream-0 TTFT / max visible gap | **3.11 s** / **0.80 s** | 4.34 s / 1.16 s | 4.63 s / 14.01 s |
| Concurrency C1 / C2 / C4 / C8 agg (tok/s) | **110.61 / 176.01 / 204.82 / 309.82** | 66.90 / 85.06 / 110.57 / 152.18 | 88.94 / 128.90 / 189.50 / 197.57 |

¹ TensorFold Native v1.3.8 rejected RigMark's `cache_salt` field with HTTP 400.
Its published leaderboard entry records an auxiliary no-salt `/v1/completions`
probe of 4,035 / 3,894 / 3,763 / 3,552 tok/s at 8K / 32K / 64K / 128K. Against
those no-salt numbers, `spark` is +28% to +40% faster, and Official FP8 `strict`
matches TensorFold Native NVFP4 at 8K/128K and beats it by +3.3% to +3.4% at
32K/64K despite serving unmodified FP8 routed experts and BF16 dense
projections.

## Strict vs Spark trade-off and limits

- **Fidelity cost of `spark` mode:** Compared against Alibaba Cloud's official
  unmodified `Qwen/Qwen4-35B-A3B-FP8` (`strict`), `spark` mode (RadixArk NVFP4
  routed experts + load-time BF16→MXFP8 dense projections + per-row FP8
  `lm_head`) shifts overall prompt-logprob NLL by **+0.01012 nats/token** across
  55,671 scored tokens (`+0.00971` short mix, `+0.01045` long 32K, 0 non-finite)
  — both buckets well inside SparkModelBench v2's 0.015-nat deadband — while
  delivering +58.4% code decode, +62.0% prose decode, +79.5% structured decode,
  +103.6% C8 aggregate concurrency, +35.2% 32K cold prefill, and +52% more pure
  BF16 KV capacity (2.11M vs 1.39M tokens).
- **Decode gate note (`spark`):** Run 1 of `decode/code` in `spark` mode reached
  the 8,192-token output cap at temperature 0 (`120.9 tok/s`, 4/5 code gates,
  14/15 overall). Runs 2–5 finished normally (`126.3–136.2 tok/s`). Official FP8
  `strict` passed 15/15 gates.
- **Quality failures (`n=1`):** Official FP8 `strict` passed **10/12**,
  including all four coding tasks (both `go-worker-pool` and `go-transfer-ledger`
  passed `gofmt`), failing only `statement-redact` (300 s timeout at 303.3 s)
  and `security-boundary` (refusal rubric). In `spark` (8/12), `statement-redact`
  (hidden redaction cases) and `security-boundary` (refusal rubric) failed, and
  both Go tasks passed `acceptance`, `public_tests`, and `regression_test_added`
  while missing only `gofmt` on model-written test alignment.

## Raw receipts

Unedited SparkModelBench v2 outputs live in [`raw/spark/`](raw/spark/) and
[`raw/strict/`](raw/strict/), verified by [`SHA256SUMS`](SHA256SUMS):

```sh
cd results/2026-12-04-qwen4-35b-a3b && sha256sum -c SHA256SUMS
```
