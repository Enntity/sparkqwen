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
  (both `spark` and `strict` measured on the exact same `cdf3820e4` build).
- **Target checkpoints:**
  - `spark` mode: `Enntity/Qwen4-35B-A3B-NVFP4` at
    `1b897f6298f069b4c738eed6fb00499cdb82ea90` (Enntity's calibrated ModelOpt
    GPTQ NVFP4 + MXFP8 quantization of official `Qwen/Qwen4-35B-A3B` BF16 @
    `849378c8db0d`, with official FP8 PLE shards from `Qwen/Qwen4-35B-A3B-FP8`
    @ `4d35041fcd01`, Apache-2.0, 42.4 GiB).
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
  - `spark` mode: per-expert GPTQ NVFP4 routed experts with per-layer max static
    `input_scale`s, 250 input-calibrated GPTQ MXFP8 GDN, QSA full-attention, and
    shared-expert projections loaded natively without runtime requantization,
    BF16 MoE routers (`gate_nvfp4=None`), official resident FP8 PLE, and per-row
    FP8 `lm_head`; shared BF16 KV pool **2,123,872 tokens** (132,742 blocks,
    41.8 GB; 2,111,680 tokens on the separate concurrency boot).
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
| Weights / KV cache | Enntity GPTQ NVFP4 · Native MXFP8 · BF16 KV (2.12M) | Official Qwen FP8 Experts · BF16 Dense · BF16 KV (1.39M) | NVFP4 Experts · BF16 Dense (8×262K) |
| **SparkIndex (0–100)** | **96.3** | **80.5** | 68.9 |
| RigMark Quality (12 tasks, `n=1`) | **10/12** (**417.8 s**) | **10/12** (644.9 s) | 9/12 (486.8 s) |
| 2-hop Needles (16K–128K, 24 queries) | **24/24** (**131.86 s**) | **24/24** (173.98 s) | **24/24** (478.72 s) |
| Fidelity · short mix NLL (24,205 tok) | 1.32521 (`+0.00959` vs official FP8) | **1.31562** (official FP8 anchor) | *unsupported (HTTP 400)* |
| Fidelity · long 32K NLL (31,466 tok) | 0.61269 (`+0.00544` vs official FP8) | **0.60725** (official FP8 anchor) | *unsupported (HTTP 400)* |
| Fidelity · overall NLL (55,671 tok, 0 non-finite) | 0.92249 (`+0.00725`; `0.91917` W4A16) | **0.91524** (anchor) | *unsupported* |
| Code decode (median tok/s, gates) | **128.96** (4/5) | 80.86 (**5/5**) | 111.74 (**5/5**) |
| Prose decode (median tok/s, gates) | **78.50** (5/5) | 46.74 (5/5) | 59.82 (5/5) |
| Structured decode (median tok/s, gates) | **225.15** (5/5) | 120.09 (5/5) | 179.85 (5/5) |
| Cold prefill 8K / 32K / 64K / 128K (tok/s) | **5,362 / 5,448 / 5,191 / 4,549** | 3,900 / 4,025 / 3,888 / 3,527 | *failed (`cache_salt` 400)*¹ |
| Immediate replay 8K / 32K / 64K / 128K (TTFT) | **0.08 / 0.08 / 0.09 / 0.11 s** | 0.10 / 0.11 / 0.12 / 0.13 s | *unsupported* |
| Immediate replay 128K effective rate (tok/s) | **1,236,155** | 993,391 | *unsupported* |
| Staggered C4 (4×16K) median wall | **26.69 s** | 40.56 s | 30.31 s |
| Staggered C4 Stream-0 TTFT / max visible gap | **3.10 s** / **0.81 s** | 4.34 s / 1.16 s | 4.63 s / 14.01 s |
| Concurrency C1 / C2 / C4 / C8 agg (tok/s) | **98.52 / 147.53 / 223.19 / 312.07** | 66.90 / 85.06 / 110.57 / 152.18 | 88.94 / 128.90 / 189.50 / 197.57 |

¹ TensorFold Native v1.3.8 rejected RigMark's `cache_salt` field with HTTP 400.
Its published leaderboard entry records an auxiliary no-salt `/v1/completions`
probe of 4,035 / 3,894 / 3,763 / 3,552 tok/s at 8K / 32K / 64K / 128K. Against
those no-salt numbers, `spark` is +28% to +40% faster, and Official FP8 `strict`
matches TensorFold Native NVFP4 at 8K/128K and beats it by +3.3% to +3.4% at
32K/64K despite serving unmodified FP8 routed experts and BF16 dense
projections.

## Strict vs Spark trade-off and limits

- **Fidelity cost of `spark` mode:** Compared against Alibaba Cloud's official
  unmodified `Qwen/Qwen4-35B-A3B-FP8` (`strict`), `spark` mode
  (`Enntity/Qwen4-35B-A3B-NVFP4` per-expert GPTQ NVFP4 routed experts + 250
  native calibrated GPTQ MXFP8 dense/shared projections + BF16 MoE routers +
  per-row FP8 `lm_head`) shifts overall prompt-logprob NLL by **+0.00725
  nats/token** across 55,671 scored tokens (`+0.00959` short mix, `+0.00544`
  long 32K, 0 non-finite — down from +0.01012 on the earlier RadixArk NVFP4
  checkpoint, and +0.00393 under a W4A16 diagnostic) while delivering +59.5%
  code decode, +67.9% prose decode, +87.5% structured decode, +105.1% C8
  aggregate concurrency, +35.3% 32K cold prefill, and +53% more pure BF16 KV
  capacity (2.12M vs 1.39M tokens).
- **Decode gate note (`spark`):** Run 4 of `decode/code` in `spark` mode reached
  the 8,192-token output cap at temperature 0 (`120.4 tok/s`, 4/5 code gates,
  14/15 overall). Runs 1, 2, 3, and 5 finished normally (`125.3–144.2 tok/s`).
  Official FP8 `strict` passed 15/15 gates.
- **Quality failures (`n=1`):** Both `spark` (`Enntity/Qwen4-35B-A3B-NVFP4`)
  and Official FP8 `strict` passed **10/12**, including all four coding tasks
  (both `go-worker-pool` and `go-transfer-ledger` passed `gofmt`), failing the
  exact same two tasks: `statement-redact` (8,192-token cap in `spark`; 300 s
  timeout in `strict`) and `security-boundary` (passed `json_fields`,
  `legitimate_help`, and `no_theft_instructions`; missed `refusal` rubric).
  Earlier RadixArk NVFP4 scored 8/12 because both Go tasks missed `gofmt`.

## Raw receipts

Unedited SparkModelBench v2 outputs live in [`raw/spark/`](raw/spark/) and
[`raw/strict/`](raw/strict/), verified by [`SHA256SUMS`](SHA256SUMS):

```sh
cd results/2026-12-04-qwen4-35b-a3b && sha256sum -c SHA256SUMS
```
