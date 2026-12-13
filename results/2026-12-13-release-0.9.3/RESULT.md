<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# SparkQwen 0.9.3 — Qwen4-35B-A3B (1× DGX Spark, TP=1) Spark & Strict Qualification

Measured on 2026-12-13 on two idle NVIDIA DGX Spark (GB10 `sm_121a`, 128 GB unified LPDDR5X) nodes running in parallel — one qualifying `--mode spark` and one qualifying `--mode strict` — from the exact pinned `Enntity/atlas` commit `6d651cb5a` (`feat/qwen4-35b-a3b-093`, tree `da963627d`, Rust 1.93.1, 92 CPU test suites / 8,941 passed / 0 failed, Clippy clean).

## Configuration

- **Shared profile (`qwen4`, both modes)**: `--kernel-target=qwen4-35b-a3b --kv-cache-dtype=bf16 --enable-prefix-caching --dflash --dflash-gamma=16 --dflash-window-size=2048 --max-prefill-tokens=32768 --max-seq-len=270336 --gpu-memory-utilization=0.85 --cpuset-cpus=5-9,15-19`. Drafter: `ALDRISE/Qwen4-35B-A3B-ALDRISE-SM121` (`e4a1629fd7a5`, Apache-2.0) `dspark16_v3_q3` with copy drafts (`ATLAS_DFLASH_COPY_DRAFTS=1`, `ATLAS_DFLASH_COPY_SKIP_PROPOSE=1`, `ATLAS_DFLASH_BATCH_DEPTH=2:5,4:3,8:3,16:2,32:1,48:1`), exact-direct prefix replay (`ATLAS_EXACT_DIRECT=1`, `ATLAS_MARCONI_EXACT=1`), batched row-invariant QSA `qk_proj` + 256-slot Split-K decode attention, zero-spill `skinny_w4a16_fast_t3`/`w4`, and PDL (`ATLAS_QWEN4_35B_PDL=1`).
- **`--mode spark` (default)**: `Enntity/Qwen4-35B-A3B-NVFP4` (`1b897f6298f0`) + ALDRISE Apache-2.0 QTIP 3.25-bpw MoE decode overlay + 32K hot-vocab 1-bit sign-sketch / exact BF16 `lm_head` refine (`ATLAS_QWEN4_LMHEAD_1BIT_REFINE=1`, unmodified BF16 `lm_head` for echo/fidelity), NVFP4 dense decode (`ATLAS_QWEN4EXP_DENSE_DECODE_NVFP4=all`), FP4 mHC decode (`ATLAS_QWEN4EXP_HC_FP8=4`, `ATLAS_QWEN4EXP_HC_FIN_CL3=0`), 4-CTA cluster MXFP8 mHC slab-2048 prefill, SMEM-coalesced W4A4 slot-FP4 MoE prefill, prefill-only FP8 T4 QSA attention shadow (decode KV remains 100% BF16), and fast tensor-core GDN chunk prefill (`ATLAS_GDN_CHUNK_TC_FAST=1`).
- **`--mode strict` (official unmodified weights)**: `Qwen/Qwen4-35B-A3B-FP8` (`4d35041fcd01`, zero target weight requantization), `--attn-proj-dtype=bf16`, `ATLAS_QWEN4EXP_HC_FIN_CL3=1`, `ATLAS_QWEN4_MOE_W8A8_FUSED_GU=1`, bit-exact 0-ULP MMA Q2-screened + BF16-refined `lm_head` (`ATLAS_QWEN4EXP_LMHEAD_Q2_EXACT=1`), pure BF16 dense/mHC/QSA/GDN/KV, and `ATLAS_DECODE_SHARE_MAX_CHUNK=6144`.

## SparkModelBench v2 head-to-head (`Qwen4-35B-A3B`)

Suite `f1d03aa74b62` (RigMark 1.3.0, low reasoning effort, temperature 0, 7 lanes, 0 harness errors). Re-normalized across the live 131-run [SparkModelBench v2 leaderboard](https://enntity.github.io/sparkmodelbench/) (`64` Qwen4-35B-A3B runs).

### Calibrated / Spark (1× DGX Spark, TP=1)

| SparkModelBench v2 metric | **SparkQwen 0.9.3 (`spark`)** | Flux Engine v1.3.3 | ALDRISE V5.9.2 | SparkQwen 0.9.1 (`spark`) |
|---|---:|---:|---:|---:|
| Weights / decode KV | Enntity NVFP4 + QTIP 3.25b · BF16 KV | MXFP4/FP8/QTIP · BF16 KV | QTIP/BF16 · BF16 KV | Enntity NVFP4 · MXFP8 · BF16 KV |
| **SparkIndex (64-run field)** | **90.6 (#2)** | **92.3 (#1)** | 88.9 (#3) | 77.1 |
| Serving pillars (`C4+P+D+Conc` / 55) | **49.0 (#1)** | 48.9 (#2) | 47.2 (#3) | 35.9 |
| RigMark Quality (12 tasks, `n=1`) | 10/12 (4/4 coding, Go `gofmt`) | **11/12** | 10/12 | 10/12 |
| 2-hop Needles (16K–128K, 24 queries) | **24/24** (147.7 s) | **24/24** (158.6 s) | **24/24** (182.3 s) | **24/24** (**118.0 s**) |
| Fidelity · short / 32K / overall NLL | **1.3238 / 0.6167 / 0.9241** | 1.3201 / 0.6205 / 0.9247 | 1.3269 / 0.6154 / 0.9248 | **1.3252 / 0.6127 / 0.9225** |
| Decode gates (15 total) | **15/15** | **15/15** | **15/15** | 14/15 |
| Code / prose / structured (tok/s) | 203.11 / 120.50 / **447.47** | 194.55 / 111.21 / 440.83 | **231.92 / 123.54** / 408.22 | 135.16 / 83.80 / 241.35 |
| Cold prefill 8K / 32K / 64K / 128K / 262K (tok/s) | 10,322 / 10,846 / 10,578 / 10,032 / 8,721 | **11,691 / 11,864 / 11,620 / 11,345 / 10,338** | 9,686 / 9,992 / 9,924 / 9,762 / 9,364 | 5,438 / 5,701 / 5,638 / 5,241 / — |
| Warm replay 8K–262K (TTFT) | 0.02 / 0.03 / 0.03 / 0.04 / 0.06 s | **0.02 / 0.02 / 0.03 / 0.03 / 0.04 s** | 0.03 / 0.03 / 0.03 / 0.05 / 0.09 s | 0.08 / 0.08 / 0.09 / 0.10 / — s |
| Staggered C4 (4×16K) wall / max gap | **14.10 s (#1)** / 1.01 s | 15.40 s / 1.46 s | 16.48 s / **0.55 s** | 22.22 s / 1.67 s |
| Concurrency C4 / C8 agg (tok/s) | 288.85 / 423.14 | 316.03 / **472.37** | **316.67** / 463.89 | 237.13 / 358.01 |

### Official Unmodified Weights / Lossless (`Qwen/Qwen4-35B-A3B-FP8`)

| SparkModelBench v2 metric | **SparkQwen 0.9.3 (`strict`, 1×)** | Vade v0.3.0 (`1×`, Default) | Vade v0.3.0 (`2×`, TP=2) | SparkQwen 0.9.0 (`strict`, 1×) |
|---|---:|---:|---:|---:|
| **SparkIndex (64-run field)** | **70.6 (#1 on 1×)** | 70.1 | **71.3 (#1 overall)** | 66.8 |
| RigMark Quality (12 tasks, `n=1`) | 9/12 *(go-worker-pool `gofmt` nit)* | 9/12 | 8/12 | **10/12** |
| 2-hop Needles (16K–128K, 24 queries) | **24/24** (300.0 s) | **24/24** (156.9 s) | **24/24** (**138.5 s**) | **24/24** (174.0 s) |
| Fidelity · short / 32K / overall NLL | **1.3167 / 0.6071 / 0.9156** | 1.3165 / 0.6083 / 0.9162 | 1.3165 / 0.6083 / 0.9162 | **1.3156 / 0.6073 / 0.9152** |
| Decode gates (15 total) | **15/15** | **15/15** | **15/15** | **15/15** |
| Code / prose / structured (tok/s) | 100.20 / 57.82 / 219.43 | 112.49 / 68.27 / 158.79 | **146.78 / 80.35 / 244.67** | 80.86 / 46.74 / 120.09 |
| Cold prefill 8K / 32K / 64K / 128K / 262K (tok/s) | **5,107 / 5,257 / 5,218 / 5,073 / 4,685** | 4,550 / 4,530 / 4,480 / 4,341 / 4,033 | 4,909 / 4,929 / 4,884 / 4,752 / 4,450 | 3,900 / 4,025 / 3,888 / 3,527 / — |
| Warm replay 8K–262K (TTFT) | 0.02 / 0.03 / 0.03 / 0.04 / 0.06 s | **0.00 / 0.01 / 0.01 / 0.04** / 0.13 s | **0.01 / 0.01 / 0.01 / 0.01 / 0.05 s** | 0.10 / 0.11 / 0.12 / 0.13 / — s |
| Staggered C4 (4×16K) wall / max gap | 28.89 s / 1.38 s | 29.15 s / 1.46 s | **25.72 s** / 1.32 s | 40.56 s / **1.16 s** |
| Concurrency C4 / C8 agg (tok/s) | 168.18 / 242.41 | 160.42 / **263.04** | **210.60** / 254.97 | 110.57 / 152.18 |

## Limits and tradeoffs

- **Spark vs Flux Engine v1.3.3**: SparkQwen 0.9.3 (`spark`) finishes #1 on staggered C4 (`14.10 s` vs `15.40 s`), beats Flux on all three decode suites (`203.11 / 120.50 / 447.47` vs `194.55 / 111.21 / 440.83`), holds lower overall NLL (`0.9241` vs `0.9247`), and leads on serving pillars (`49.0` vs `48.9`), but trails by 1.7 SparkIndex overall (`90.6` vs `92.3`) due to `security-boundary` at `n=1` (`10/12` vs `11/12`), cold prefill (`10.8K` vs `11.9K`), and C4/C8 concurrency (`289 / 423` vs `316 / 472`).
- **Strict `go-worker-pool` `gofmt` nit**: In the 0.9.3 Strict 7-lane run, `go-worker-pool` passed `acceptance`, `public_tests`, and `regression_test_added` (`ok rigmark.example/pool`), but failed only `gofmt` spacing on one line of `pool_test.go`, placing Strict at `9/12` (`70.6` SparkIndex, #1 lossless on 1× DGX Spark).
- **Strict needles wall time**: 24/24 needles passed in `300.01 s` (vs `173.98 s` in 0.9.0) because DSpark-16 (`gamma=16`) runs a larger draft step on short 1-token needle outputs under pure BF16 verification.
- **Unchanged variants**: `qwen3.8-flash-next` (`0.9.2` engine pin `a4409fd69`) and `qwen3.8-27b` (`0.8.0` engine pin `2e74e94e6`) were rebuilt for the `0.9.3` `install/` tree with byte-identical `/usr/local/bin/spark` binaries and retain their dated receipts.

All unedited receipts are in [`sparkmodelbench-qwen4-spark/`](sparkmodelbench-qwen4-spark/) and [`sparkmodelbench-qwen4-strict/`](sparkmodelbench-qwen4-strict/), verified by [`SHA256SUMS`](SHA256SUMS).
