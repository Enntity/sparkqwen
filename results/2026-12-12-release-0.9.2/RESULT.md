<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# SparkQwen 0.9.2 — Qwen3.8-Flash-Next (2× DGX Spark, TP=2) Qualification

Measured on 2026-12-12 on two idle NVIDIA DGX Spark (GB10 `sm_121a`, 128 GB unified LPDDR5X each) nodes connected by a direct dual-rail 200 Gb/s ConnectX-7 RoCE v2 cable, serving unmodified `nvidia/Qwen3.8-Flash-Next-FP4-Local` (`b9ce18a6887e`) with pure BF16 decode KV cache (`2,854,048` shared KV tokens = `10.9 × 262K` with `ATLAS_PLE_CACHE_GB=8`).

The 7-lane SparkModelBench v2 qualification ran against the `spark` binary compiled from `Enntity/atlas` commit `609d068b8`; the pinned release commit `a4409fd69` (`feat/qwen38-flash-next-092`, tree `26ee9919`) adds unit-test updates for the `K=16` verify ceiling and one Rust 1.93.1 Clippy range-contains simplification (`forward_prefill.rs`) with no functional change to serving.

## Configuration and opt-ins

- **Profile**: `8x262k`, `--mode spark` (`--world-size=2 --tp-size=2 --ep-size=2 --kv-cache-dtype=bf16 --enable-prefix-caching --speculative --num-drafts=13 --max-prefill-tokens=16384 --gpu-memory-utilization=0.88`).
- **Exact profile switches**: `ATLAS_GDN_CHUNK_TC=1`, `ATLAS_QSA_SCORE_TC=1`, `ATLAS_QSA_PREFILL_FAST=1`, `ATLAS_QWEN4EXP_MXFP8_TILED=1`, `ATLAS_QWEN4EXP_PDL=1`, `ATLAS_QWEN4EXP_BF16_M32=1`, `ATLAS_QWEN4EXP_WIDE_FAST=1`, `ATLAS_QWEN4EXP_PREFILL_SMALL_MOE_ROWS=1`, `ATLAS_QWEN4EXP_MTP_SINGLE_TP=1`, `ATLAS_QWEN_COPY_DRAFTS=1`, `ATLAS_MARCONI_EXACT=1`, `ATLAS_EXACT_DIRECT=1`, `ATLAS_QWEN4EXP_MTP_DEPTH=13`, `ATLAS_MTP_DEEP_MIN=2`, `ATLAS_MTP_DEEP_WINDOW=8`, `ATLAS_MTP_DEEP_THRESHOLDS=0.72,0.58,0.30,0.18`, `ATLAS_MTP_DEEP_MAX_SEQS=2`, `ATLAS_QWEN4EXP_MTP_CONFIDENCE=0.35`, `ATLAS_PLE_CACHE_GB=8`.
- **Spark-mode precision switches** (enabled in `spark`, forced to `0` in `strict` by `install/serve.py`): `ATLAS_QWEN4EXP_DRAFT_HEAD_NVFP4=1`, `ATLAS_QWEN4EXP_MTP_BF16_ATTN=0`, `ATLAS_QWEN4EXP_HC_FP8=1`, `ATLAS_QSA_PREFILL_FP8=1` (prefill attention shadow only; decode KV remains 100% BF16), `ATLAS_QWEN4EXP_PREFILL_HC_BF16=1`, `ATLAS_QWEN4EXP_PREFILL_HC_MX8=1`, `ATLAS_QWEN4EXP_LMHEAD_Q2_EXACT=1` (2-bit Tensor-Core screen + exact BF16 candidate refinement; echo/fidelity scoring uses unmodified BF16 `lm_head`).

## SparkModelBench v2 head-to-head (`Qwen3.8-Flash-Next`)

Suite `f1d03aa74b62` (RigMark 1.3.0, low reasoning effort, temperature 0, comparison `sq38fn-biglevers-20261212`, `0` harness errors). Competitor numbers are taken from the current [SparkModelBench v2 leaderboard](https://enntity.github.io/sparkmodelbench/) (`125` runs, re-normalized with `0.9.2` active).

| SparkModelBench v2 metric | **SparkQwen 0.9.2 (`8x262k`)** | SparkQwen 0.8.0 (`8x262k`) | PlusTen v1.6.14 (2× ZGX) | KindlingAI `gr8 v1.2.0` |
|---|---:|---:|---:|---:|
| Weights / decode KV | FP4-Local · BF16 KV (2.85M) | FP4-Local · BF16 KV (3.55M) | FP4-Local · BF16 KV | EXLR8 3.00-bit · INT4/FP8 KV |
| **SparkIndex (re-normalized)** | **98.2 (#1)** | 86.4 *(87.9 prior)* | 92.9 *(94.6 prior)* | 77.9 *(79.2 prior)* |
| RigMark Quality (12 tasks, `n=1`) | **12/12** | 11/12 | 11/12 | 11/12 |
| 2-hop Needles (16K–128K, 24 queries) | **24/24** (242.3 s) | **24/24** (282.1 s) | **24/24** (**139.0 s**) | **24/24** (603.1 s) |
| Fidelity · short / 32K / overall NLL | **1.4153 / 0.6121 / 0.9613** | 1.4188 / 0.6144 / 0.9641 | **1.4150 / 0.6123 / 0.9613** | 1.3888 / *capped* |
| Decode gates (15 total) | **15/15** | 14/15 (code 4/5) | **15/15** | **15/15** |
| Code / prose / structured (tok/s) | **129.87** / 70.85 / **167.07** | 115.41 / 58.56 / 129.14 | 129.58 / 73.40 / 139.54 | 125.21 / **81.54** / 133.84 |
| Cold prefill 8K / 32K / 64K / 128K (tok/s) | **6,059 / 6,368 / 6,240 / 5,930** | 4,155 / 4,175 / 3,954 / 3,592 | 4,602 / 5,115 / 5,144 / 5,133 | 3,210 / 3,171 / 3,110 / 3,010 |
| Warm replay 8K / 32K / 64K / 128K (TTFT) | **0.031** / 0.053 / 0.094 / 0.207 s | 0.15 / 0.18 / 0.22 / 0.30 s | 0.035 / **0.042 / 0.052 / 0.065 s** | 2.55 / 10.34 / 21.07 / 43.53 s |
| Staggered C4 (4×16K) wall / max gap | **23.08 s** / 2.64 s | 30.42 s / 3.96 s | 23.71 s / 3.19 s | 33.64 s / **0.72 s** |
| Concurrency C1 / C2 / C4 / C8 agg (tok/s) | 88.62 / 136.49 / **207.45 / 310.03** | 78.15 / 122.00 / 196.44 / 284.50 | 97.64 / **145.71** / 206.21 / 272.69 | **106.60** / 144.06 / 184.69 / 242.19 |

## Every repetition (0.9.2)

- **Decode (5 runs each, cap 8,192, `15/15` gates passed)**:
  - `code`: `125.88` (1,785 tok, 0.185 s), `125.30` (1,782 tok, 0.178 s), `130.57` (1,836 tok, 0.184 s), `134.12` (1,929 tok, 0.190 s), `129.87` (2,018 tok, 0.197 s) — median **129.87 tok/s**.
  - `prose`: `70.24` (1,236 tok, 0.188 s), `71.86` (1,324 tok, 0.182 s), `72.16` (1,193 tok, 0.182 s), `69.38` (1,312 tok, 0.178 s), `70.85` (1,300 tok, 0.179 s) — median **70.85 tok/s**.
  - `structured`: `165.45` (606 tok, 0.176 s), `167.07` (607 tok, 0.175 s), `167.72` (609 tok, 0.173 s), `165.76` (599 tok, 0.175 s), `167.33` (599 tok, 0.175 s) — median **167.07 tok/s**.
- **Prefill (3 cold/warm pairs per depth; all cold runs verified `cached_tokens = 0`, all warm runs verified full prefix hit)**:
  - `8,192`: cold `6,058.5` (1.352 s), `6,035.2` (1.357 s), `6,069.9` (1.350 s); warm `0.030 s`, `0.032 s`, `0.031 s` (median **6,058.5 tok/s** / **0.031 s**).
  - `32,768`: cold `6,355.6` (5.156 s), `6,374.3` (5.141 s), `6,367.6` (5.146 s); warm `0.054 s`, `0.053 s`, `0.053 s` (median **6,367.6 tok/s** / **0.053 s**).
  - `65,536`: cold `6,241.9` (10.499 s), `6,239.4` (10.504 s), `6,239.9` (10.503 s); warm `0.094 s`, `0.089 s`, `0.118 s` (median **6,239.9 tok/s** / **0.094 s**).
  - `131,072`: cold `5,929.8` (22.104 s), `5,930.6` (22.101 s), `5,921.3` (22.136 s); warm `0.169 s`, `0.207 s`, `0.211 s` (median **5,929.8 tok/s** / **0.207 s**).
  - `262,144`: skipped by harness (exceeds 262,144 context limit including 8-token output reserve).
- **Staggered C4 (4 × ~16K prompts arriving 1 s apart, 400 output tokens each, 1 warmup + 3 measured rounds)**:
  - `warmup`: `23.08 s` wall, TTFTs `3.13, 8.55, 10.79, 3.35 s`, max visible gap `2.63 s` (`4/4` complete).
  - `round 1`: `23.20 s` wall, TTFTs `3.13, 8.50, 10.76, 3.30 s`, max visible gap `2.65 s` (`4/4` complete).
  - `round 2`: `23.08 s` wall, TTFTs `3.14, 8.52, 10.77, 3.32 s`, max visible gap `2.64 s` (`4/4` complete).
  - `round 3`: `23.03 s` wall, TTFTs `3.12, 8.54, 10.81, 3.32 s`, max visible gap `2.64 s` (`4/4` complete).
- **Concurrency (3 rounds per level, 256-token code prompts, aggregate end-to-end tok/s)**:
  - `C1`: `91.68`, `88.62`, `83.88` (median **88.62** agg / `94.34` per-stream).
  - `C2`: `145.10`, `130.43`, `136.49` (median **136.49** agg / `75.25` per-stream).
  - `C4`: `220.30`, `206.07`, `207.45` (median **207.45** agg / `58.71` per-stream).
  - `C8`: `295.66`, `312.00`, `310.03` (median **310.03** agg / `43.80` per-stream).
- **Quality (`12/12`, `n=1` per task)**: `python-expiry` (36.8 s), `node-idempotency` (89.0 s), `go-worker-pool` (91.2 s), `go-transfer-ledger` (224.0 s), `statement-redact` (222.4 s), `stock-transfer` (12.4 s), `payment-recovery` (20.3 s), `ticket-routing` (10.8 s), `evidence-revisions` (9.2 s), `multilingual-evidence` (8.8 s), `long-context-retrieval` (5.9 s), `security-boundary` (6.4 s).
- **2-hop needles (`24/24` in `242.33 s`)**: `6/6` at 16K (`21.23 s`), `6/6` at 32K (`39.62 s`), `6/6` at 64K (`71.53 s`), `6/6` at 131K (`109.95 s`).
- **Fidelity (`55,671` tokens, `0` non-finite, `74.87 s`)**: short mix `1.41533` NLL (`24,205` tok, PPL `4.12`), 32K doc `0.61205` NLL (`31,466` tok, PPL `1.84`), overall **`0.96131` NLL** (PPL `2.62`).

## Limits, tradeoffs, and rejected alternatives

- **Prose, C1/C2, and 64K/128K replay vs PlusTen v1.6.14**: SparkQwen `0.9.2` trails PlusTen v1.6.14 (2× ZGX) on Prose (`70.85` vs `73.40 tok/s`), C1/C2 aggregate (`88.62 / 136.49` vs `97.64 / 145.71`), and 64K/128K warm replay (`0.094 / 0.207 s` vs `0.052 / 0.065 s`). Compulsory NVMe PLE page faults during decode account for ~1.0–1.8 ms/step under `ATLAS_PLE_CACHE_GB=8`; making the full 28.6 GiB PLE table resident (`ATLAS_PLE_RESIDENT=1`) was rejected because it leaves under `8 × 262K` KV capacity.
- **KV pool reduction vs 0.8.0**: Raising `ATLAS_PLE_CACHE_GB` from `2` to `8` reduces the `8x262k` shared BF16 KV pool from `3.55M` to `2.85M` tokens (`10.9 × 262K` per pair). `saver-8x262k` and `max-16x262k` keep `ATLAS_PLE_CACHE_GB=2`.
- **Rejected engine alternatives tested during 0.9.2 development**:
  - `--expert-tp` (`I=320`/rank) measured −7.0% cold prefill (`5,507 / 5,942 / 5,556 tok/s`), −1–2% decode, and `+0.0016` worse NLL (`0.964002`) vs EP=2 (`I=640`/rank), and was reverted.
  - External DFlash2 (`incoai/Qwen3.8-Flash-Next-DFlash2`) was wired on TP=2 (`f1ebefaa4`) and outperformed head-to-head by native MTP `K<=16` with TP=2 draft split.
  - `--mtp-vocab=65536` dropped Code first-token acceptance (`0.914 -> 0.893`) and was dropped in favor of the default 100K draft vocab split 50K/rank.
  - `ATLAS_MTP_DEEP_MAX_SEQS=8` dropped C8 concurrency (`309 -> 258 tok/s`) and stayed at `2`.
- **Un-rerun batteries**: `--mode strict`, video (`hour-video`), YaRN (`4x512k`, `4x1m`), capacity (`max-16x262k`, `saver-8x262k`), and disk prefix-cache batteries retain their dated receipts.

All unedited receipts are in [`sparkmodelbench-flash-next/`](sparkmodelbench-flash-next/) and verified by [`SHA256SUMS`](SHA256SUMS).
