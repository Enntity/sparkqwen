<!-- SPDX-License-Identifier: AGPL-3.0-only -->
<p align="center">
  <img src="docs/assets/banner.png" alt="SparkQwen 0.9.3: one repo, three models, switched with --model. Qwen4-35B-A3B on one DGX Spark (./start.sh --model qwen4; NVFP4+QTIP, DSpark-16, 1M native; 203.1 tok/s code, 423.1 C8, 10,846 prefill), Qwen3.8-Flash-Next on two DGX Sparks at TP=2 (./start.sh --model flash-next; FP4-Local, native MTP, 262K; 129.9 tok/s code, 310.0 C8, 6,368 prefill), and Qwen3.8-27B on one DGX Spark (./start.sh --model 27b; NVFP4-QAD, DFlash2, 262K; 82.5 tok/s code, 157.9 C8, 1,808 prefill). Atlas engine, prefix cache, tool-call guard on by default. SparkModelBench v2 (tok/s)." width="100%">
</p>

# SparkQwen

**SparkQwen 0.9.3** · [Versioning](docs/VERSIONING.md). Run `./start.sh --version`
for this checkout, or `./start.sh status` for the version and image IDs.
[Spark mode](docs/MODES.md) is the default.

Version 0.9.3 upgrades **Qwen4-35B-A3B on one DGX Spark (TP=1)** in both
`--mode spark` and `--mode strict` (`Enntity/atlas` `feat/qwen4-35b-a3b-093` at
`6d651cb5a`, tree `da963627d`) while keeping `qwen3.8-flash-next` (`a4409fd69`)
and `qwen3.8-27b` (`2e74e94e6`) byte-identical. Both modes switch speculation to
ALDRISE's Apache-2.0 `dspark16_v3_q3` drafter (`gamma=16`, copy drafts, batch
depth ladder `2:5,4:3,8:3,16:2,32:1,48:1`) and add exact-direct prefix replay,
batched row-invariant QSA `qk_proj` + 256-slot Split-K decode attention,
zero-spill double-buffered `skinny_w4a16_fast_t3`/`w4` (`m=17..32`), and
zero-spill chunked `hc_mma_down_m64`. `--mode spark` keeps
`Enntity/Qwen4-35B-A3B-NVFP4` and pure BF16 decode KV while adding the
Apache-2.0 ALDRISE QTIP 3.25-bpw MoE decode overlay + 32K hot-vocab 1-bit/BF16
`lm_head` refine, NVFP4 dense decode, FP4 mHC decode (`HC_FP8=4`, default-off
`cl3`), 4-CTA cluster MXFP8 mHC slab-2048 prefill, SMEM-coalesced W4A4 slot-FP4
MoE prefill, prefill-only FP8 T4 QSA attention, and fast tensor-core GDN chunk
prefill. `--mode strict` keeps unmodified official `Qwen/Qwen4-35B-A3B-FP8`
with zero target weight requantization and adds fused W8A8 FP8 MoE gate+up
prefill plus bit-exact 0-ULP MMA Q2-screened BF16 `lm_head`.

Qwen4 Strict processes each prompt independently, including cache hits. It
uses DSpark for a single active sequence and ordinary batched target decode
when multiple sequences are active. This keeps the configured concurrency
and context limits. Throughput under load can decrease. The change addresses
concurrent requests that exhausted their output budgets before answering.
The 0.9.3 measurements below used the earlier scheduling policy.

On the live 131-run [SparkModelBench v2](https://enntity.github.io/sparkmodelbench/)
leaderboard (`64` Qwen4-35B-A3B runs, 7 lanes, `0` errors):
- **SparkQwen 0.9.3 (`spark`)** reaches **90.6 SparkIndex (#2 overall, +13.5 vs
  0.9.1's re-normalized 77.1)** and **#1 on serving pillars (49.0 / 55.0)**
  ahead of Flux Engine v1.3.3 (48.9) and ALDRISE V5.9.2 (47.2): **#1 staggered
  C4 at 14.10 s** (1.01 s max gap, 1.30 s faster than Flux v1.3.3),
  **203.11** code / **120.50** prose / **447.47** structured tok/s (**15/15**
  gates, ahead of Flux on all three), **10,322 / 10,846 / 10,578 / 10,032 /
  8,721** tok/s cold prefill (8K–262K) with **0.02–0.06 s** warm replay (4.56M
  tok/s at 262K), **288.85** C4 / **423.14** C8 aggregate, **24/24** 2-hop
  needles (147.7 s), **10/12** RigMark Quality (4/4 coding incl. both Go
  `gofmt`), and **0.9241** overall NLL (`0` non-finite, lower than Flux
  `0.9247` and ALDRISE `0.9248`).
- **SparkQwen 0.9.3 (`strict`)** reaches **70.6 SparkIndex (#1 lossless on 1×
  DGX Spark, +3.8 vs 0.9.0 Strict's 66.8)** — beating 1× Spark Vade v0.3.0
  Default (70.1) and tying 2× Spark Vade v0.4.0 (70.6) on one Spark: exact
  **0.9156** overall NLL (`0` non-finite), **24/24** needles, **15/15** decode
  gates at **100.20 / 57.82 / 219.43** tok/s (+24% / +24% / +83%), **5,107 /
  5,257 / 5,218 / 5,073 / 4,685** tok/s cold prefill (+31% to +44%, faster than
  both 1× and 2× Spark Vade v0.3.0) with **0.02–0.06 s** replay, **28.89 s**
  staggered C4 (-11.67 s vs 0.9.0 Strict), **168.18** C4 / **242.41** C8
  aggregate (+59% C8), and **9/12** Quality at `n=1` (`go-worker-pool` passed
  acceptance and public tests, failing only `gofmt` spacing on one line):
  [0.9.3 Qwen4 receipts](results/2026-12-13-release-0.9.3/RESULT.md) ·
  [0.9.3 Spark card](https://github.com/Enntity/sparkmodelbench/blob/main/leaderboard/runs/qwen4-35b-a3b-sparkqwen-spark-093/CARD.md) ·
  [0.9.3 Strict card](https://github.com/Enntity/sparkmodelbench/blob/main/leaderboard/runs/qwen4-35b-a3b-sparkqwen-strict-093/CARD.md).

Version 0.9.2 upgraded **Qwen3.8-Flash-Next on two DGX Sparks (TP=2)**
(`Enntity/atlas` `feat/qwen38-flash-next-092` at `a4409fd69`, tree `26ee9919`,
built on top of `feat/qwen4-35b-a3b` `5392f5738`) while keeping unmodified
`nvidia/Qwen3.8-Flash-Next-FP4-Local` weights and a pure BF16 decode KV cache
(`2.85M` shared KV tokens = `10.9×262K` with `ATLAS_PLE_CACHE_GB=8`). It adds
segmented tensor-core GDN prefill (`gdn_chunk_tc`), SP-pipelined fused MXFP8
epilogues, exact FP32 fast QSA scoring and radix top-k, exact-direct prefix
replay (`ATLAS_EXACT_DIRECT=1`), small-M prefill MoE rows routing, PDL, native
MTP exact verification lifted from `K=8` to `K=16` (`--num-drafts=13`,
`ATLAS_MTP_DEEP_THRESHOLDS=0.72,0.58,0.30,0.18`, copy drafts, single-sequence
TP=2 draft split), plus Spark-mode prefill-only FP8 QSA attention, an
MXFP8/FP8 mHC prefill pipeline, 128B warp-coalesced FP8 mHC decode, and a
Tensor-Core Q2-screened + exact BF16 top-K `lm_head` (keeping unmodified BF16
`lm_head` weights for echo/fidelity scoring and candidate refinement). On
[SparkModelBench v2](https://enntity.github.io/sparkmodelbench/) (`125` runs,
7 lanes, `0` errors), Flash-Next reaches **98.2 SparkIndex (#1)** — up from
87.9 in 0.8.0 (86.4 re-normalized) and ahead of PlusTen v1.6.14 (92.9
re-normalized on 2× ZGX): **12/12** RigMark Quality, **24/24** 2-hop needles
(242.3 s), **0.96131** overall NLL (`0` non-finite, matching PlusTen `0.9613`
and `-0.0028` lower than 0.8.0's `0.9641`), **129.87** code / **70.85** prose /
**167.07** structured tok/s (`15/15` gates), **6,059 / 6,368 / 6,240 / 5,930**
tok/s cold prefill (+46–65% vs 0.8.0) with **0.031 / 0.053 / 0.094 / 0.207 s**
warm replay, **23.08 s** staggered C4 (2.64 s max gap), and **207.45** C4 /
**310.03** C8 aggregate concurrency. Tradeoffs vs PlusTen v1.6.14: Prose decode
(`70.85` vs `73.40`), C1/C2 aggregate (`88.62 / 136.49` vs `97.64 / 145.71`),
and 64K/128K warm replay (`0.094 / 0.207 s` vs `0.052 / 0.065 s`) remain slower
due to compulsory NVMe PLE decode faults and host prefix-table setup:
[0.9.2 Flash-Next receipts](results/2026-12-12-release-0.9.2/RESULT.md) ·
[0.9.2 SparkModelBench card](https://github.com/Enntity/sparkmodelbench/blob/main/leaderboard/runs/qwen38-flash-next-sparkqwen-v092/CARD.md).

Version 0.9.1 upgrades **Qwen4-35B-A3B on one DGX Spark (TP=1)** (`Enntity/atlas`
`feat/qwen4-35b-a3b` at `5392f5738`, tree `b56ebd16`) with exact FP32 fast QSA
prefill (`ATLAS_QSA_PREFILL_FAST=1`), host-tracked text-only RoPE
(`ATLAS_QWEN4EXP_PREFILL_HOST_IDS=1`), block-32/128 FP16-MMA FP8 mHC in Spark
mode (`ATLAS_QWEN4EXP_HC_FP8=1`, 0.00000 ΔNLL), a 65,536-row hot-vocab DFlash2
draft head (`ATLAS_DFLASH_HOT_VOCAB=65536`, `ATLAS_DFLASH_SKINNY_MAX_M=64`),
fused 3-way QKV MXFP8 + deinterleave/pack and batched QSA key staging
(`qwen4_qkv_qsa_fast`), K2 verify penalty opt-out (`2:5,4:3,8:3,16:2,32:2,48:1`),
FIFO + 10K decode-share scheduling, and automatic GB10 Cortex-X925 P-core
pinning in `install/start-qwen4.sh`. On the expanded
[SparkModelBench v2](https://enntity.github.io/sparkmodelbench/) `Qwen4-35B-A3B`
field, `qwen4` Spark mode climbs **+3.9 SparkIndex** from 86.0 to **89.9 (#2
overall)** while holding **10/12** RigMark Quality (4/4 coding incl. Go `gofmt`),
**24/24** 2-hop needles in **117.95 s**, and bit-identical **0.92249** overall
NLL (`+0.00725` nats vs Official FP8, 0 non-finite): **135.16** code / **83.80**
prose / **241.35** structured tok/s (14/15 gates), **237.13** C4 / **358.01** C8
aggregate (+14.7% C8), **5,438 / 5,701 / 5,638 / 5,241** tok/s cold prefill
(+15.2% at 128K) with **0.08–0.10 s** replay (1.30M tok/s at 128K), and
**22.22 s** staggered C4 (-4.47 s vs 0.9.0, **1.66 s** max visible gap):
[0.9.1 SparkModelBench card](https://github.com/Enntity/sparkmodelbench/blob/main/leaderboard/runs/qwen4-35b-a3b-sparkqwen-spark-091/CARD.md).

Version 0.9.0 introduced **Qwen4-35B-A3B on one DGX Spark (TP=1)** behind
`./start.sh --model qwen4-35b-a3b` (`Enntity/atlas` `feat/qwen4-35b-a3b` at
`cdf3820e4`, tree `4e72b3e8`), serving
[Enntity/Qwen4-35B-A3B-NVFP4](https://huggingface.co/Enntity/Qwen4-35B-A3B-NVFP4)
(Enntity's calibrated GPTQ NVFP4 + MXFP8 quantization of
[Qwen/Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B), Apache-2.0) in
Spark mode and Alibaba Cloud's official unmodified
[Qwen/Qwen4-35B-A3B-FP8](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8)
(Apache-2.0) in `--mode strict`, both with
[RadixArk/Qwen4-35B-A3B-Dflash2](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2)
and four validated profiles (`qwen4`, `qwen4-swarm`, `qwen4-max`, and
`qwen4-saver`):
[0.9.0 Qwen4-35B-A3B receipts](results/2026-12-04-qwen4-35b-a3b/RESULT.md).

Version 0.8.0 unified **Qwen3.8-Flash-Next (TP=2)** and **Qwen3.8-27B (TP=1)**
onto one `Enntity/atlas` `spark` commit (`2e74e94e6`, tree `1ca717fe`, carrying
SparkGLM 0.3.7 Phases 1–4 and the SparkQwen 0.8.0 engine and scheduler fixes),
fixed zero-parameter Qwen3-Coder XML tool grammar (**11/12** Flash-Next and
**10/12** 27B on the expanded 12-task RigMark Quality suite, plus **24/24**
16K–128K 2-hop needles on both models), added CUTLASS SM120 W4A4 dense-FFN
prefill, queued-first-chunk single-GPU prefill, and hybrid wide-batch verify on
27B, added dual-rail ConnectX-7 auto-pairing (`fabric.py`), `gpu-clock-cap.sh`,
`--tool-guard stream`, and 27B display carveout + disk prefix caching, and
published full head-to-head [SparkModelBench v2](https://enntity.github.io/sparkmodelbench/)
receipts against two competing Spark stacks per model:
[0.8.0 serving receipts](results/2026-12-01-release-0.8.0/RESULT.md) ·
[v2 quality, needles & fidelity report](results/2026-12-02-sparkmodelbench-v2/RESULT.md).

Earlier releases: 0.7.0 added the [prefix cache on disk](#prefix-cache-on-disk)
for Flash-Next, made Spark mode and `8x262k` the defaults, and turned off two
engine loop guards that cut 27B answers short
([0.7.0 results](results/2026-11-10-release-0.7.0/RESULT.md)); 0.6.0/0.6.1
introduced Qwen3.8-27B on one Spark behind `--model qwen3.8-27b`.

## Three models, one entry point

SparkQwen serves three Qwen models on NVIDIA DGX Spark. Pick one with
`--model` (or `SPARKQWEN_MODEL` in `.env`). The values are the models' own
names, the served ids without `-atlas`; the shorter `flash-next`, `27b`,
`qwen4`, and `35b` aliases still work:

| | Qwen3.8-Flash-Next | Qwen3.8-27B | Qwen4-35B-A3B |
|---|---|---|---|
| DGX Sparks | two (TP=2; the second is driven over ssh) | one | one |
| Start | `./start.sh` (`--model qwen3.8-flash-next`, default) | `./start.sh --model qwen3.8-27b` | `./start.sh --model qwen4-35b-a3b` |
| Checkpoint | [nvidia/Qwen3.8-Flash-Next-FP4-Local](https://huggingface.co/nvidia/Qwen3.8-Flash-Next-FP4-Local) | [nvidia/Qwen3.8-27B-NVFP4-QAD](https://huggingface.co/nvidia/Qwen3.8-27B-NVFP4-QAD) | [Enntity/Qwen4-35B-A3B-NVFP4](https://huggingface.co/Enntity/Qwen4-35B-A3B-NVFP4) + ALDRISE QTIP MoE decode (`spark`) / [Qwen/Qwen4-35B-A3B-FP8](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8) (`strict`) |
| Speculation | the model's native MTP head (adaptive up to depth 13) | DFlash2 (`27b`) or DFlash2 + DSpine (`27b-max`) | [ALDRISE/Qwen4-35B-A3B-ALDRISE-SM121](https://huggingface.co/ALDRISE/Qwen4-35B-A3B-ALDRISE-SM121) DSpark-16 (`gamma=16`, copy drafts) |
| Context per request | 32K to 262K by profile; 512K and 1M opt-in | 262,144 tokens in every profile | 270,336 (`qwen4`/`qwen4-swarm`/`qwen4-saver`) or 1,048,576 native (`qwen4-max`) |
| Shared BF16 KV pool | 2,854,048 tokens (`8x262k`, `10.9×262K`) | 544K (`27b`) / 365K (`27b-max`, +2 GiB display carveout) | Pure BF16 KV (`qwen4` util 0.85) |
| Served as | `qwen3.8-flash-next-atlas` | `qwen3.8-27b-atlas` | `qwen4-35b-a3b-atlas` |
| Engine pin | Enntity/atlas `feat/qwen38-flash-next-092` `a4409fd69` | Enntity/atlas `spark` `2e74e94e6` | Enntity/atlas `feat/qwen4-35b-a3b-093` `6d651cb5a` |

`--model daisyrose-27b` serves RadixArk's DaisyRose-27B, a finetune of
Qwen3.8-27B, the same way on one Spark, as `daisyrose-27b-atlas`
([DaisyRose-27B](#one-spark-qwen38-27b)).

All models serve the OpenAI API on `127.0.0.1:8893` with prefix caching and the
tool-call guard, pinned in `install/atlas-source.json`,
`install/atlas-source-27b.json`, and `install/atlas-source-qwen4.json`. A Spark
runs one of them at a time: stop the one that is up (`./start.sh stop`,
`./start.sh --model qwen3.8-27b stop`, or `./start.sh --model qwen4-35b-a3b
stop`), then start the other. The sections below describe the Flash-Next pair
until [One Spark: Qwen3.8-27B](#one-spark-qwen38-27b) and
[One Spark: Qwen4-35B-A3B](#one-spark-qwen4-35b-a3b).

## Qwen3.8-Flash-Next on two Sparks

Qwen3.8-Flash-Next on two NVIDIA DGX Sparks, using the published
[FP4-Local checkpoint](https://huggingface.co/nvidia/Qwen3.8-Flash-Next-FP4-Local)
and the [Atlas engine](https://github.com/Atlas-Inf/atlas) shared with
[SparkGLM](https://github.com/Enntity/sparkglm). Native MTP, prefix caching,
and an OpenAI-compatible API are included.

Version 0.4.0 adds opt-in `4x512k` and `4x1m` profiles with static YaRN.
See the [focused qualification and limits](results/2026-10-27-yarn/RESULT.md);
existing profiles keep native RoPE.

**0.3.1 shares the exact Atlas engine with
[SparkGLM 0.2.0](https://github.com/Enntity/sparkglm).** The common serving
fixes include GLM reference video processing and literal XML inside streamed
reasoning. Model-specific kernels, video layouts and precision policies remain
selected by checkpoint type. Both products publish the same
[benchmark method](docs/BENCHMARKS.md).

## Tool-call pattern guard

**SparkQwen and Atlas block recognizable exfiltration patterns in tool calls by default.**
Version 0.3.3 checks supported destination, command and payload fields for literal
metadata access, specific reported callback hosts and recognizable credential
transfers. It fixes bare-host/command parsing gaps and stops treating ordinary
document content or unrelated fields as executable requests.

There is no extra model or GPU pass. Normal prose streams as before; complete
tool calls are checked before release. This filter does not inspect tool results,
block all private-data transfers, or bind normal authentication headers to
approved destinations. Custom argument schemas may be outside its coverage.
See [exact coverage, configuration and remaining limits](docs/TOOL-GUARD.md).
The [0.3.3 canary](results/2026-10-26-tool-guard-033/RESULT.md) passed all 34
blocking/streaming checks on the exact release image.

The video and capacity measurements below belong to the release they name;
the Flash-Next performance table is 0.9.2's and the 27B table is 0.8.0's.

## Strict and Spark modes

Both modes preserve the unmodified `FP4-Local` target checkpoint, pure BF16
decode KV, and target-verified native MTP. Strict keeps BF16 draft projections,
BF16 mHC, F32 mHC prefill highway, BF16 QSA prefill attention, and direct BF16
`lm_head` GEMV. Spark enables NVFP4 draft copies, block-32/128 FP8 mHC
decode/prefill, prefill-only FP8 QSA attention, and the Tensor-Core
Q2-screened + exact BF16 top-K `lm_head`. Use `disable_mtp: true` for a serial
control. [Mode details](docs/MODES.md).

## Performance measurements (SparkModelBench v2)

### Qwen3.8-Flash-Next (2× DGX Spark, TP=2 — 0.9.2)

Measured on 2026-12-12 with
[SparkModelBench v2](https://enntity.github.io/sparkmodelbench/) (`f1d03aa74b62`,
RigMark 1.3.0, low reasoning effort, temperature 0) on two idle DGX Sparks
(5 decode runs, 3 prefill pairs per depth, 3 concurrency rounds per width,
3 measured staggered C4 rounds, `n=1` per quality task, 24 needle queries, and
55,671 fidelity tokens). Re-normalized SparkIndex against the 125-run
leaderboard:

| SparkModelBench v2 metric | **SparkQwen 0.9.2 (`8x262k`)** | SparkQwen 0.8.0 (`8x262k`) | PlusTen v1.6.14 (2× ZGX) | KindlingAI `gr8 v1.2.0` |
|---|---:|---:|---:|---:|
| Weights / decode KV | FP4-Local · BF16 KV (2.85M) | FP4-Local · BF16 KV (3.55M) | FP4-Local · BF16 KV | EXLR8 3.00-bit · INT4/FP8 KV |
| **SparkIndex (0–100, re-norm)** | **98.2 (#1)** | 86.4 *(87.9 prior)* | 92.9 *(94.6 prior)* | 77.9 *(79.2 prior)* |
| RigMark Quality (12 tasks, 300 s) | **12/12** | 11/12 | 11/12 | 11/12 |
| 2-hop Needles (16K–128K, 24 queries) | **24/24** (242.3 s) | **24/24** (282.1 s) | **24/24** (**139.0 s**) | **24/24** (603.1 s) |
| Distribution fidelity · short / 32K NLL | **1.4153 / 0.6121** (`0.9613`) | 1.4188 / 0.6144 (`0.9641`) | **1.4150 / 0.6123** (`0.9613`) | 1.3888 / *capped* |
| Code / prose / structured decode (tok/s) | **129.87** / 70.85 / **167.07** | 115.41 (4/5) / 58.56 / 129.14 | 129.58 / 73.40 / 139.54 | 125.21 / **81.54** / 133.84 |
| Cold prefill 8K / 32K / 64K / 128K (tok/s) | **6,059 / 6,368 / 6,240 / 5,930** | 4,155 / 4,175 / 3,954 / 3,592 | 4,602 / 5,115 / 5,144 / 5,133 | 3,210 / 3,171 / 3,110 / 3,010 |
| Immediate replay 8K / 32K / 64K / 128K (TTFT) | **0.031** / 0.053 / 0.094 / 0.207 s | 0.15 / 0.18 / 0.22 / 0.30 s | 0.035 / **0.042 / 0.052 / 0.065 s** | 2.55 / 10.34 / 21.07 / 43.53 s |
| Staggered C4 (4×16K) wall / max gap | **23.08 s** / 2.64 s | 30.42 s / 3.96 s | 23.71 s / 3.19 s | 33.64 s / **0.72 s** |
| Concurrency C1 / C2 / C4 / C8 agg (tok/s) | 88.62 / 136.49 / **207.45 / 310.03** | 78.15 / 122.00 / 196.44 / 284.50 | 97.64 / **145.71** / 206.21 / 272.69 | **106.60** / 144.06 / 184.69 / 242.19 |

All repetitions, limits, and rejected alternatives (`--expert-tp`, external
DFlash2, 64K draft vocab, full PLE residency):
[0.9.2 Flash-Next receipts and SHA256SUMS](results/2026-12-12-release-0.9.2/RESULT.md).

### Qwen3.8-27B (1× DGX Spark, TP=1 — 0.8.0)

| SparkModelBench v2 metric | SparkQwen 0.8.0 (`27b-max`) | MiaAI-Lab SGLang + DFlash2 | TensorFold Native `v1.3.7` |
|---|---:|---:|---:|
| Weights / KV cache | NVFP4-QAD + TandemLLM · BF16 KV (365K) | NVFP4/FP8/BF16 head · FP8 KV (1.53M) | NVFP4/FP8 · FP8 KV (8×262K) |
| **SparkIndex (0–100)** | **92.0** | 82.7 | 78.8 |
| RigMark Quality (12 tasks, 300 s) | **10/12** (797.5 s) | **10/12** (937.2 s) | 9/12 (**522.3 s**) |
| 2-hop Needles (16K–128K, 24 queries) | **24/24** (665.9 s) | **24/24** (**654.0 s**) | **24/24** (1,581.7 s) |
| Distribution fidelity · short / 32K NLL | **1.3594 / 0.6264** (`-0.001` / `-0.002`) | **1.3614 / 0.6296** (`+0.001` / `+0.002`) | *unsupported (HTTP 400)* |
| Code / prose / structured decode (tok/s) | 82.47 / 32.09 / 129.38 | 49.33 / 20.12 / 60.53 | **97.04 / 35.53 / 134.56** |
| Cold prefill 8K / 32K / 64K / 128K (tok/s) | 1,808 / 1,626 / **1,432 / 1,112** | **2,008 / 1,714** / 1,389 / 1,006 | 1,362 / 1,267 / 1,114 / 891 |
| Immediate replay 8K / 32K / 64K / 128K (TTFT) | **0.12 / 0.17 / 0.24 / 0.38 s** | 4.11 / 5.69 / 8.02 / 12.47 s | 5.90 / 25.78 / 58.84 / 147.16 s |
| Staggered C4 (4×16K) wall / S0 TTFT / gap | 65.88 s / **10.65 s** / **2.54 s** | **60.09 s** / 17.01 s / 21.11 s | 72.39 s / 13.54 s / 3.31 s |
| Concurrency C1 / C2 / C4 / C8 agg (tok/s) | 50.10 / 72.17 / 115.58 / 157.92 | 32.12 / 58.08 / 103.18 / 172.71 | **50.71 / 87.98 / 137.94 / 189.36** |

Compared with SparkQwen 0.7.0 (`101.6` code / `53.6` prose / `261.1` C8 on
Flash-Next; `66.4` code / `30.4` prose / `86.5` structured / `106.2` C8 on 27B),
Flash-Next gains +9 to +14% across decode and C8 while holding **11–12 GiB**
available RAM with zero swap on rank 0, and 27B gains **+24% code**, **+50%
structured**, and **+49% C8 concurrency** while fixing identical-prompt replay
(0.12–0.38 s) and passing **11/12** (Flash-Next) and **10/12** (27B) on the
12-task RigMark Quality suite plus **24/24** 16K–128K 2-hop needles. Both models
also passed **8/8** serial-vs-speculative `greedy_eq` checks, **21/21**
`tool_probe`, **40/40** arithmetic, and **12/12** 24K two-hop needles. Limits
noted in the reports: one Flash-Next code run hit the 8,192-token cap (`4/5`
code gates, `14/15` overall), Flash-Next failed `statement-redact` and 27B
failed `statement-redact` and `security-boundary` at `n=1`, and Run 3 of the 27B
65K `lp_repeat` check under W4A4 prefill differed from Runs 1 and 2
(`ATLAS_DENSE_FFN_CUTLASS_W4A4=0` restores 3/3 bit-identical prompt logprobs).
[Serving receipts and competitor cards](results/2026-12-01-release-0.8.0/RESULT.md) ·
[SparkModelBench v2 quality, needles & fidelity report](results/2026-12-02-sparkmodelbench-v2/RESULT.md).

## Quality and video

The 0.3.1 Spark image passed **12/12 controlled short-video checks** and
reproduced all canonical logprob fields exactly over **27,033 scored positions**
(NLL **0.9951030694**). The shared GLM-style XML battery passed **28/32**
exact-copy cases; four fenced examples changed whitespace or fencing while
finishing normally with no unintended tool calls. A raw-token serial/MTP
control reproduces the missing fence in model output. The failures remain
documented in the [qualification report](results/2026-10-24-common-engine/RESULT.md#compatibility-and-limits).

[Timestamped video input](docs/VIDEO.md) and the `hour-video` profile remain
available. The two one-hour controls and wider Strict/Spark quality batteries
retain their dated 0.3.0/0.2.0 receipts; this release did not rerun them.
Video is visual only: no audio, and brief events between samples can be missed.
These small controls are not a general video-understanding score.

```sh
PROFILE=hour-video MODE=spark ./start.sh
python3 examples/video.py recording.mp4 --prepare --timeout 3600
```

## Memory profiles

The following capacity figures are **inherited 0.3.0 measurements**, not new
0.3.1 capacity tests. Scheduler slots and request limits do not reserve that
many full contexts in the shared KV pool.

| Spark profile | Slots × request limit | Prior measured shared KV | Intended use |
|---|---|---:|---|
| `4x512k` | 4 × 524,288 | 3.40–3.42M tokens | Experimental YaRN 2×, utilization 0.85 |
| `4x1m` | 4 × 1,000,000 | 3.26–3.29M tokens | Experimental YaRN 4×, utilization 0.85 |
| `max-16x262k` | 16 × 262,144 | 3,710,480 tokens | Dedicated pair, utilization 0.95 |
| `saver-8x262k` | 8 × 262,144 | 1.85–1.98M tokens | Sidecars, utilization 0.74 |
| `hour-video` | 8 × 262,144 | 3,204,064 tokens | Up to 7,200 video samples, utilization 0.85 |

Max and saver trade MTP scratch/snapshot retention for room; their original
capacity trials recorded paging. Read the [memory guide](docs/MEMORY-PROFILES.md)
for headroom, sidecar workloads and limits. The current speed benchmark uses
`8x262k`, not those profiles. [Historical measurements](docs/HISTORICAL-MEASUREMENTS.md)
retain the earlier selection methods, results and failures.

## Quick start

```sh
git clone https://github.com/Enntity/sparkqwen.git
cd sparkqwen
cp .env.example .env      # set WORKER to the other Spark's ssh destination
./start.sh
```

Version 0.9.3 uses `ghcr.io/enntity/atlas-sparkqwen:5082245d292c-qwen4` for
Qwen4-35B-A3B (`Enntity/atlas` `feat/qwen4-35b-a3b-093` `6d651cb5a`, tree
`da963627d`), `ghcr.io/enntity/atlas-sparkqwen:5082245d292c` for Flash-Next
(`feat/qwen38-flash-next-092` `a4409fd69`, tree `26ee9919`, binary
byte-identical to 0.9.2), and `ghcr.io/enntity/atlas-sparkqwen:5082245d292c-27b`
for Qwen3.8-27B (`spark` `2e74e94e6`, tree `1ca717fe`, binary byte-identical to
0.8.0 and 0.9.2), also tagged `0.9.3-qwen4`, `0.9.3`, and `0.9.3-27b`. The
release records the immutable registry digests and binary hashes; `PULL=0`
builds the pinned source.
[Release and registry identity](https://github.com/Enntity/sparkqwen/releases/tag/v0.9.3).

Omitting `--mode` selects Spark and omitting `PROFILE` selects `8x262k`; both
modes keep native MTP. Run `./start.sh clock-cap` once per Spark pair (or
`./start.sh --model qwen3.8-27b clock-cap` on a single Spark) to install the
persistent 300–2,200 MHz GPU clock cap. Max/saver examples select Spark, the
mode used for their original capacity trials.

### Choosing a checkpoint

FP4-Local is the default and is required by both modes. In the historical
[2026-10-16 comparison](results/2026-10-16-fp4local/RESULT.md#measurements),
it used 28 GiB less memory and measured 10–14% faster single-stream decode
and 4% faster 16K prefill than NVFP4. Those same-day runs used different engine
configurations, so they do not isolate the checkpoint format's effect or qualify
0.2.0. NVIDIA's published evaluation placed FP4-Local within 0.7 points of BF16.
Its license is
the NVIDIA Open Model Agreement (the NVFP4 release uses the NVIDIA Open Model
License); read it before you download ([docs/LICENSING.md](docs/LICENSING.md)).
Strict and Spark modes require this FP4-Local checkpoint. Historical
NVFP4 checkpoint measurements remain in the dated results; they do not qualify
these modes. The former `FP8_GDN=1` opt-in is rejected because it changes the
target projection format.

## Requirements

- Two DGX Spark (GB10, 128 GB) systems joined by a direct ConnectX-7 cable,
  with an IPv4 address on the cable's interface on each (RoCE; the engine
  finds the GID itself and uses both PCIe halves of the port).
- Docker with the NVIDIA runtime on both, and passwordless `ssh` from the
  Spark you run `./start.sh` on to the other one, whose user can run `docker`.
- About 140 GB free on each Spark: the checkpoint (95 GiB) is downloaded
  once and copied to the other Spark over the cable, and each Spark keeps a
  31 GB packed copy of its PLE n-gram table in `~/.cache/atlas-ple`, written
  on the first start (about a minute).
- The default 0.88 allocation expects the pair to serve Qwen alone. To leave
  room for other services, use the [saver profile](.env.sidecars.example)
  and size those services against measured peak headroom.

## What `./start.sh` does

Run it on the Spark that will serve the API (rank 0). Each step is skipped when
already done, so rerunning it just restarts the engine.

1. **Image.** Pulls `ghcr.io/enntity/atlas-sparkqwen:<tag>`, where the tag is
   the git tree of [`install/`](install/),
   so the image always matches your checkout. If that tag is not published
   (an edited `install/`, or `PULL=0` in `.env`), it builds the image from
   source instead ([`install/build.sh`](install/build.sh): Atlas at the commit
   and tree pinned in [`install/atlas-source.json`](install/atlas-source.json),
   for the `qwen3.8-flash-next` kernel target; 30–60 minutes cold). It then
   pulls or copies the image to the other Spark.
2. **Weights.** Downloads
   [`nvidia/Qwen3.8-Flash-Next-FP4-Local`](https://huggingface.co/nvidia/Qwen3.8-Flash-Next-FP4-Local)
   at the revision pinned in [`install/checkpoint.json`](install/checkpoint.json)
   (or the checkpoint `.env` names) and copies it to the other Spark. It uses
   `hf` when installed and a throwaway container otherwise. Nothing is
   converted; the engine decodes the checkpoint's compressed block scales and
   packs its PLE table into the per-node cache when it first loads.
3. **Serve.** Starts rank 1 over ssh, then rank 0, waits for health, then
   answers one smoke-test question.

Other commands: `./start.sh fabric | clock-cap | stop | status | logs [worker] | build | download`.

## Use it

The API listens on rank 0's loopback, `http://127.0.0.1:8893/v1`, model
`qwen3.8-flash-next-atlas`, with no authentication. Put your own
authenticated proxy in front of it before exposing it.

```sh
curl -s http://127.0.0.1:8893/v1/chat/completions -H 'Content-Type: application/json' -d '{
  "model": "qwen3.8-flash-next-atlas", "max_tokens": 512,
  "messages": [{"role": "user", "content": "Write a haiku about two small computers."}]}'
```

Streaming is supported. When `reasoning_effort` is omitted, the checkpoint
template selects `xhigh`. Set `low` or `medium` per request in
`chat_template_kwargs` when desired. The profiles impose no separate thinking
budget; the request's completion-token limit still applies. Requests that leave
sampling unset use the checkpoint's generation settings in every mode,
including requests with tools: temperature 1.0, top-p 0.95, top-k 20. Presence
and frequency penalties default to 0, repetition penalty to 1, and min-p and
top-n-sigma filtering are off. Explicit request values override these defaults.
Tool calls (OpenAI `tools`, streaming included) are parsed in the checkpoint's
XML call format (Atlas's `qwen3_coder` parser). The recipe uses the
checkpoint's tool template without extra tool-result hints, tool-call logit
steering, or a separate cap on prose between tool calls. Set `tool_choice: "none"` when the request must return JSON without a tool call.
The [current qualification](results/2026-10-22-common-engine/RESULT.md) records
tool-use and literal-XML results; the previous image could select an unrelated
tool on the automatic tool-or-JSON probe. The final 0.2.0 image passed forced and automatic tool smoke cases in both
Strict and Spark modes; that sample does not establish general semantic
correctness. The following image results are historical: with NVFP4,
images passed the race, conversation,
swap and cached-versus-cold checks in
[results/2026-10-15-shared-engine](results/2026-10-15-shared-engine/RESULT.md);
on the earlier FP4-Local release, the race, conversation and swap checks passed, and a request may carry up to eight 2048x2048 images or 32,768 vision
tokens ([results/2026-10-17-vision](results/2026-10-17-vision/RESULT.md)).
Larger requests get an HTTP 400 `vision_input_too_large`; when the server's
in-flight image budget (65,536 vision tokens) is full, an HTTP 503
`vision_capacity_busy` with `Retry-After: 2`. Both limits are server flags
(`--vision-max-request-rows`, `--vision-max-inflight-rows`). Both Strict and Spark passed four image cases and a two-choice image
request on the final 0.2.0 image. For video input, supported request formats,
sampling limits and the 0.3.0 checks, see [Video](docs/VIDEO.md).

**Profiles** (`PROFILE` in `.env`):

| Profile | Scheduler slots | Per-request context | Intended use |
| --- | ---: | ---: | --- |
| `8x262k` (default) | 8 | 262,144 | General use |
| `4x262k` | 4 | 262,144 | Four slots |
| `8x32k` | 8 | 32,768 | Requests capped at 32,768 tokens |
| `4x512k` | 4 | 524,288 | Experimental YaRN 2×, dedicated pair |
| `4x1m` | 4 | 1,000,000 | Experimental YaRN 4×, dedicated pair |
| `max-16x262k` | 16 | 262,144 | Dedicated pair, display carveout |
| `saver-8x262k` | 8 | 262,144 | Sidecars, display carveout |
| `hour-video` | 8 | 262,144 | Dedicated Spark-mode pair, long-video preprocessing headroom |

Context includes input and output. All active requests and cached prefixes
share one BF16 KV pool. Slots do not reserve that many complete contexts;
requests that overcommit the pool wait for room. See [Memory profiles](docs/MEMORY-PROFILES.md)
for measured capacity guidance, sidecar workloads and limits. The copyable examples
are [`.env.max.example`](.env.max.example) and
[`.env.sidecars.example`](.env.sidecars.example); long video uses
[`.env.hour-video.example`](.env.hour-video.example). Sidecars remain separate
installations; SparkQwen does not install or manage them.

The extended-context profiles are opt-in and experimental. They retain BF16 KV
and native MTP in Strict or Spark mode, with utilization 0.85 for working
headroom. Their four slots share the KV pool; four million-token requests
exceed its measured capacity.
See [YaRN profile requirements](docs/MEMORY-PROFILES.md#extended-context-with-yarn).

### Prefix cache on disk

When the KV pool fills up, the prefix cache drops the conversations used
least recently, and one that comes back is prefilled again from the start.
With `PREFIX_CACHE_DIR` set, each Spark writes what it drops to its own disk
instead and reads it back when the conversation returns. The engine tier and
settings are SparkGLM's. In one check on 2026-11-10 (Spark mode, ~20K-token
conversations pushed out of a pool held to 3,072 blocks), the time to first
token of turn 2 went from 5.4 s to 0.44 s. All 16 answers were identical to
a run with the tier off. Each restore read its 1,268 KV blocks in about 42 ms
on rank 0 and 75 ms on rank 1.

To turn it on, add to `.env` and rerun `./start.sh`:

```sh
PREFIX_CACHE_DIR=/srv/sparkqwen/prefix-cache  # same path on both Sparks, on their own disks
PREFIX_CACHE_GB=48                            # GiB per Spark, 16-100 (default 48)
```

`start.sh` creates `<mode>/kv/` and `<mode>/ssm/` in the directory on both
Sparks. It refuses a directory on tmpfs, or one without that much space
free, and mounts it into each rank. Half of the size holds KV blocks
(12,544 B per token; 24 GiB holds about 2.05M tokens). The other half
holds the recurrent-state snapshots a restore starts from.

Each snapshot is two 59.6 MB records: the Gated DeltaNet state, then its PLE
history and QSA keys (768 B per token, so a third record past about 75K
tokens). At the default, 24 GiB holds about 215 snapshots. A restore needs
both halves.

What it costs, per Spark:

- **KV pool.** The engine sets 273 MiB of host memory aside for the tier at
  the default size and takes it out of the pool: about 23K tokens, under 1%
  of the `8x32k` pool.
- **Disk.** The KV half is reserved when the engine starts; the snapshot
  half fills as needed. Nothing is kept across a restart: the engine
  deletes its files as soon as it has them open, and clears leftovers from a
  crash when it starts.

`--model qwen3.8-27b` supports `PREFIX_CACHE_DIR` / `PREFIX_CACHE_GB` the same
way (writing to `single/kv/` and `single/ssm/` on that Spark's disk) and
supports `DISPLAY_CARVEOUT=1` (on by default in `27b-max`).

The versioned comparison uses explicit greedy settings for measurement. For real work leave sampling
unset (the defaults above) or use the model card's values; greedy decoding can
loop ([docs/LIMITATIONS.md](docs/LIMITATIONS.md), Behavior).

## Mode selection

`MODE=spark`, the default, drafts with NVFP4 projections; `MODE=strict`
drafts with native BF16 ones and decoded 10 to 16% slower for the same text
in the 0.7.0 run. Both retain native target precision and MTP; see
[Strict and Spark](docs/MODES.md) for the contract and serial test control.

The historical `FP8_GDN` opt-in is rejected by both modes. `QSA_TC2R` is also
obsolete: tensor-core QSA prefill became the two-Spark default in RC15.

## Reproduce our numbers

The benchmark drivers are in [`bench/`](bench/) ([bench/README.md](bench/README.md)).
See [docs/REPRODUCE.md](docs/REPRODUCE.md) for the exact commands.

## One Spark: Qwen3.8-27B

`./start.sh --model qwen3.8-27b` (or `SPARKQWEN_MODEL=qwen3.8-27b` in `.env`) serves
[nvidia/Qwen3.8-27B-NVFP4-QAD](https://huggingface.co/nvidia/Qwen3.8-27B-NVFP4-QAD),
NVIDIA's quantization-aware distillation of Qwen3.8-27B to NVFP4,
on the Spark you run it on, with no worker and no fabric. It builds or pulls its
own image (the `qwen3.8-27b` kernel target, tag suffix `-27b`), downloads the
18.6 GiB checkpoint and the 3.6 GiB
[incoai/Qwen3.8-27B-DFlash2](https://huggingface.co/incoai/Qwen3.8-27B-DFlash2)
drafter and the NVFP4 Gated DeltaNet and attention projections of
[TandemLLM](https://huggingface.co/0xBakeer/TandemLLM-Qwen3.8-27B-NVFP4)'s
Qwen3.8-27B set (Apache-2.0, weights only), all pinned in
`install/checkpoint-27b.json`. Those projections replace only what the
checkpoint stores in FP8 (ten of its 48 GDN layers and the attention), so every
projection is served in NVFP4. On 224 held-out documents the served model's
next-token KL to BF16 is 0.069, against 0.096 for the earlier
nvidia/Qwen3.8-27B-NVFP4 set, with the same bytes read a decode step
([results/2026-11-20-27b-qad](results/2026-11-20-27b-qad/RESULT.md)).
It serves the OpenAI API on
`127.0.0.1:8893` as `qwen3.8-27b-atlas`, with DFlash2 speculation and the
tool-call guard. `DRAFTER=dspine` drafts with Tencent's
[tencent/Qwen3.8-27B-DSpine-b16](https://huggingface.co/tencent/Qwen3.8-27B-DSpine-b16)
instead (Apache-2.0, 3.8 GiB, 16-token blocks that reach further on code and
JSON), and `DRAFTER=both` loads both drafters and lets each request use
whichever its recent rounds favour; `dflash2` stays the default. Single-sequence
verify (1..=16 rows) is exact: text is byte-identical to plain serial decoding
with thinking on or off, while wider concurrent verify batches (>16 rows) switch
to fast tile GEMMs (`ATLAS_EXACT_BATCH=0`; set `1` if strict batch-invariance
is needed). Decode attention reads each KV head's cached
keys and values once for all the rows of a step, instead of once per query
head and row: on three real agentic turns at about 210K tokens, greedy, decode
went from 18.5, 15.4 and 9.5 tok/s to 38.2, 32.9 and 19.8 tok/s with the step
on short prompts unchanged
([receipts and limits](results/2026-11-10-27b-shared-scan/RESULT.md)).
Speculation follows the batch (full 8-token
blocks up to eight live requests, 4-token ones up to sixteen, plain batched
decode past that). `stop`, `status`, `logs`, `build` and `download` work as for
the pair. Three profiles (`PROFILE=`, in `install/profiles/`), every one with
262,144-token requests:

| profile | drafter | GPU memory share | concurrent requests |
|---|---|---|---|
| `27b` (default) | DFlash2 | 0.85 | 64 |
| `27b-max` | DFlash2 + DSpine | 0.84 | 32 |
| `27b-saver` | DFlash2 | 0.59 | 8 |

On the shipped 0.8.0 image (`2200 MHz` clock cap), `PROFILE=27b-max` passed
**10/12** RigMark Quality tasks (797.5 s total; **4/4** on the original 4-task
subset in 187.7 s), **24/24** 16K–128K 2-hop needles, verified short and 32K
prompt-logprob fidelity (`1.3594` / `0.6264` NLL), and **15/15** RigMark decode
gates at **82.47 tok/s code, 32.09 prose, 129.38 structured, 1,808 tok/s cold
8K prefill (1,112 tok/s at 128K), 0.12–0.38 s immediate prefix replay, and
157.92 tok/s at eight concurrent streams**, with staggered 4×16K prefill
completing in **65.88 s** (10.65 s Stream-0 TTFT, 2.54 s max visible gap) and a
**365,376-token** shared BF16 KV pool alongside its 2,042 MiB display carveout.
The single-drafter default `27b` profile carries the same CUTLASS W4A4
dense-FFN prefill, queued-first-chunk scheduler, zero-parameter XML tool
grammar, and wide-batch verify levers, with `--dflash-window-size=2048` and a
**544,064-token** BF16 KV pool. Speculative text matched serial decode on 8/8
prompts, `tool_probe` passed 21/21, and `quality_probe` passed 40/40 arithmetic
and 12/12 24K two-hop needles.
[All of it](results/2026-12-01-release-0.8.0/RESULT.md#qwen38-27b-tp1-1-dgx-spark).

`./start.sh --model daisyrose-27b` (or `SPARKQWEN_MODEL=daisyrose-27b`) serves
[RadixArk/DaisyRose-27B-NVFP4](https://huggingface.co/RadixArk/DaisyRose-27B-NVFP4)
instead, as `daisyrose-27b-atlas` on the same port with the same profiles and
drafters. DaisyRose-27B is RadixArk's reinforcement-learning finetune of
Qwen3.8-27B (Apache-2.0); its NVFP4 checkpoint matches NVIDIA's tensor for
tensor and uses the same chat template, so the engine and image are unchanged.
TandemLLM's projections are quantized from base Qwen and would undo part of the
finetune, so it gets its own:
[Enntity/DaisyRose-27B-NVFP4-GDN-Attn](https://huggingface.co/Enntity/DaisyRose-27B-NVFP4-GDN-Attn),
NVFP4 Gated DeltaNet and attention projections we quantized from DaisyRose's
BF16 release (Apache-2.0). With them DFlash2 decode reads 50.2 tok/s on six
greedy prompts, against 43.7 as published and 47.7 for NVIDIA's earlier checkpoint with TandemLLM's projections,
at +0.0020 nats/token held-out NLL, with the quality probe level
([receipts](results/2026-11-19-daisyrose-projections/RESULT.md)). The drafters
were trained on base Qwen and draft as well for DaisyRose: 3.97 tokens a verify
step with DFlash2 (base 3.84) and 4.19 with DSpine (base 4.14), and both
checkpoints answered 52 of 52 quality-probe items
([receipts and limits](results/2026-11-18-daisyrose/RESULT.md)).

## One Spark: Qwen4-35B-A3B

`./start.sh --model qwen4-35b-a3b` (or `SPARKQWEN_MODEL=qwen4-35b-a3b` in
`.env`; aliases `qwen4` and `35b`) serves
[Enntity/Qwen4-35B-A3B-NVFP4](https://huggingface.co/Enntity/Qwen4-35B-A3B-NVFP4)
(Enntity's calibrated GPTQ NVFP4 + MXFP8 quantization of
[Qwen/Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B), Apache-2.0)
paired with the Apache-2.0 ALDRISE QTIP 3.25-bpw MoE decode overlay + 32K hot
vocabulary (`q4_qtip_w13_optA_tp1.bin`, `q4_qtip_w2_353b_tp1.bin`,
`vocab_q4_32768_hot.bin` from
[ALDRISE/Qwen4-35B-A3B-ALDRISE-SM121](https://huggingface.co/ALDRISE/Qwen4-35B-A3B-ALDRISE-SM121))
in Spark mode (default), or Alibaba Cloud's official unmodified
[Qwen/Qwen4-35B-A3B-FP8](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8)
(Apache-2.0, zero target weight requantization) with `--mode strict`, both
speculating with ALDRISE's `dspark16_v3_q3` DSpark-16 drafter (`gamma=16`,
Apache-2.0) on one DGX Spark with no worker and no fabric, listening on
`http://127.0.0.1:8893/v1` as `qwen4-35b-a3b-atlas` with prefix caching and the
tool-call guard on by default.

All four profiles (`PROFILE=`, in `install/profiles/`) keep pure BF16 KV,
native FP8 PLE, and exact-verified ALDRISE DSpark-16 (`gamma=16`, copy drafts,
batch depth ladder `2:5,4:3,8:3,16:2,32:1,48:1`):

| Profile | Slots × request limit | GPU util | Intended use |
|---|---|---:|---|
| `qwen4` (default) | 32 × 270,336 | 0.85 | General serving & coding agents (`spark` and `strict`) |
| `qwen4-swarm` | 48 × 270,336 | 0.90 | Dedicated Spark high-concurrency swarms (96 SSM snapshots) |
| `qwen4-max` | 4 × 1,048,576 | 0.90 | Native 1M-context workloads (no YaRN, +display carveout) |
| `qwen4-saver` | 8 × 270,336 | 0.65 | Shared Spark (~42 GB free, `spark` NVFP4, 16 SSM snapshots) |

`--mode strict` downloads and serves official unmodified
`Qwen/Qwen4-35B-A3B-FP8` with zero target weight requantization (official
block-128 FP8 routed experts via persistent FP8 TC3 decode/verify + fused SM120
W8A8 gate+up prefill, official FP8 PLE, unmodified BF16 GDN, QSA
full-attention, shared experts, mHC highway, and bit-exact 0-ULP MMA Q2-screened
BF16 `lm_head`, pure BF16 KV). `--mode spark` (default) serves
`Enntity/Qwen4-35B-A3B-NVFP4` paired with ALDRISE's Apache-2.0 QTIP 3.25-bpw
MoE decode overlay and 32K hot-vocab 1-bit/BF16 `lm_head` refine (unmodified
BF16 `lm_head` on echo/fidelity), NVFP4 dense decode, FP4 mHC decode, 4-CTA
cluster MXFP8 mHC slab-2048 prefill, SMEM-coalesced W4A4 slot-FP4 MoE prefill,
prefill-only FP8 T4 QSA attention shadow, and fast tensor-core GDN chunk
prefill.

### Qwen4-35B-A3B (1× DGX Spark, TP=1, SparkModelBench v2 — 0.9.3)

Measured on 2026-12-13 (`0.9.3`, `Enntity/atlas` `6d651cb5a`, RigMark 1.3.0, low
reasoning effort, temperature 0, 7 lanes) on the 131-run
[SparkModelBench v2](https://enntity.github.io/sparkmodelbench/) leaderboard
(`64` Qwen4-35B-A3B runs):

| SparkModelBench v2 metric | **SparkQwen 0.9.3 (`spark`)** | Flux Engine v1.3.3 | ALDRISE V5.9.2 | **SparkQwen 0.9.3 (`strict`)** | SparkQwen 0.9.0 (`strict`) |
|---|---:|---:|---:|---:|---:|
| Weights / KV cache | Enntity NVFP4 + QTIP · BF16 KV | MXFP4/FP8/QTIP · BF16 KV | QTIP/BF16 · BF16 KV | Official FP8 · BF16 · BF16 KV | Official FP8 · BF16 · BF16 KV |
| **SparkIndex (64-run field)** | **90.6 (#2)** | **92.3 (#1)** | 88.9 (#3) | **70.6 (#1 1× lossless)** | 66.8 |
| RigMark Quality (12 tasks, `n=1`) | 10/12 (4/4 coding, Go `gofmt`) | **11/12** | 10/12 | 9/12 *(`gofmt` nit)* | 10/12 |
| 2-hop Needles (16K–128K, 24 queries) | **24/24** (147.7 s) | **24/24** (158.6 s) | **24/24** (182.3 s) | **24/24** (300.0 s) | **24/24** (174.0 s) |
| Fidelity · short / 32K / overall NLL | **1.3238 / 0.6167 / 0.9241** | 1.3201 / 0.6205 / 0.9247 | 1.3269 / 0.6154 / 0.9248 | **1.3167 / 0.6071 / 0.9156** | **1.3156 / 0.6073 / 0.9152** |
| Code / prose / structured (tok/s) | 203.11 / 120.50 / **447.47** | 194.55 / 111.21 / 440.83 | **231.92 / 123.54** / 408.22 | 100.20 / 57.82 / 219.43 | 80.86 / 46.74 / 120.09 |
| Decode gates (15 total) | **15/15** | **15/15** | **15/15** | **15/15** | **15/15** |
| Cold prefill 8K–262K (tok/s) | 10,322 / 10,846 / 10,578 / 10,032 / 8,721 | **11,691 / 11,864 / 11,620 / 11,345 / 10,338** | 9,686 / 9,992 / 9,924 / 9,762 / 9,364 | 5,107 / 5,257 / 5,218 / 5,073 / 4,685 | 3,900 / 4,025 / 3,888 / 3,527 / — |
| Immediate replay 8K–262K (TTFT) | 0.02 / 0.03 / 0.03 / 0.04 / 0.06 s | **0.02 / 0.02 / 0.03 / 0.03 / 0.04 s** | 0.03 / 0.03 / 0.03 / 0.05 / 0.09 s | 0.02 / 0.03 / 0.03 / 0.04 / 0.06 s | 0.10 / 0.11 / 0.12 / 0.13 / — s |
| Staggered C4 (4×16K) wall / gap | **14.10 s (#1)** / 1.01 s | 15.40 s / 1.46 s | 16.48 s / **0.55 s** | 28.89 s / 1.38 s | 40.56 s / 1.16 s |
| Concurrency C4 / C8 agg (tok/s) | 288.85 / 423.14 | 316.03 / **472.37** | **316.67** / 463.89 | 168.18 / 242.41 | 110.57 / 152.18 |

Full head-to-head field rankings across all community and vendor recipes live on
the [SparkModelBench v2 leaderboard](https://enntity.github.io/sparkmodelbench/)
([0.9.3 receipts and SHA256SUMS](results/2026-12-13-release-0.9.3/RESULT.md) ·
[0.9.3 Spark card](https://github.com/Enntity/sparkmodelbench/blob/main/leaderboard/runs/qwen4-35b-a3b-sparkqwen-spark-093/CARD.md) ·
[0.9.3 Strict card](https://github.com/Enntity/sparkmodelbench/blob/main/leaderboard/runs/qwen4-35b-a3b-sparkqwen-strict-093/CARD.md)).
Limits: `spark` trails Flux Engine v1.3.3 by 1.7 SparkIndex (`90.6` vs `92.3`)
due to `security-boundary` at `n=1` (`10/12` vs `11/12`), cold prefill
(`10.8K` vs `11.9K`), and C4/C8 concurrency (`289 / 423` vs `316 / 472`); in
`strict`, `go-worker-pool` passed acceptance and public tests but failed
`gofmt` spacing on one line (`9/12` at `n=1`).

In the 48-simultaneous swarm stress run on `qwen4-swarm` (`spark` mode), 48
parallel SVG pelican prompts produced **48/48 complete SVGs** (77,276 output
tokens in 168.7 s, **458.1 tok/s** aggregate, 1.65 s median/max TTFT), and 48
parallel browser-verified HTML5 canvas demos produced **46/48 working animated
sketches** (42 first-try + 4 self-repaired across 56 turns, 51,590 output
tokens in 131.8 s, **391.5 tok/s** aggregate, 0 errors).

## Other ways to run it

**By hand:** every step of `./start.sh` as a separate command, in
[docs/INSTALL-MANUAL.md](docs/INSTALL-MANUAL.md).

## The engine

SparkQwen builds from `feat/qwen38-flash-next-092` (Flash-Next), `spark`
(Qwen3.8-27B), and `feat/qwen4-35b-a3b-093` (Qwen4-35B-A3B) of
[`Enntity/atlas`](https://github.com/Enntity/atlas) (based on
[`Atlas-Inf/atlas`](https://github.com/Atlas-Inf/atlas) `main`), pinned by
commit and tree in [`install/atlas-source.json`](install/atlas-source.json),
[`install/atlas-source-27b.json`](install/atlas-source-27b.json), and
[`install/atlas-source-qwen4.json`](install/atlas-source-qwen4.json). It brings
SparkGLM's serving, grammar, scheduler and communication fixes together with
Qwen's native checkpoint loader, row-invariant prefill, shared experts, F32
norms, MTP, and DFlash2 implementation. Model-specific kernels remain gated by
model and target.

Strict and Spark share native target execution. Their draft projections differ;
both use native MTP and target verification. The weight conversion used by Spark
shares the corrected RNE quantizer with GLM. See [MODES](docs/MODES.md),
[engine provenance](docs/ENGINE.md) and the version's measured results. An engine
source merge does not change an already deployed SparkGLM image.

## Credits

Measurement: the decode-bench protocol of
[sparkDash](https://github.com/MiaAI-Lab/sparkDash) by MiaAI-Lab (MIT), whose
prompts `bench/sd_bench.mjs` imports from your own checkout;
[RigMark](https://github.com/alexellis/rigmark) by Alex Ellis (MIT); and
MiaAI-Lab's dual-Spark vLLM recipe, whose settings the vLLM baseline in our
earlier results ([2026-10-08-rc15](results/2026-10-08-rc15/RESULT.md)) uses.
The engine's Flash-Next fixes from Atlas-Inf name their origin commits in
[docs/ENGINE.md](docs/ENGINE.md).

Weights: the 27B variant serves NVIDIA's QAD checkpoint (NVIDIA Open Model
Agreement) and, over its FP8 layers, the NVFP4 Gated DeltaNet and attention
projections Khaled Bakeer quantized for
[TandemLLM](https://huggingface.co/0xBakeer/TandemLLM-Qwen3.8-27B-NVFP4)
(GPTQ from Qwen's BF16 Qwen/Qwen3.8-27B, Apache-2.0), downloaded at install
time; only the weights are used, not TandemLLM's code ([NOTICE](NOTICE)). With `DRAFTER=dspine` or `both` it
downloads Tencent's DSpine drafter weights (tencent/Qwen3.8-27B-DSpine-b16,
Apache-2.0); the engine's DSpine kernels follow the method of Zhang et al.,
[arXiv 2609.36173](https://arxiv.org/abs/2609.36173) (Tencent/DSpine), without
its code. The Qwen4-35B-A3B variant downloads selected Apache-2.0 artifacts from
[ALDRISE/Qwen4-35B-A3B-ALDRISE-SM121](https://huggingface.co/ALDRISE/Qwen4-35B-A3B-ALDRISE-SM121)
(Copyright 2026 ALDRISE): the `dspark16_v3_q3/` DSpark-16 drafter in both modes
and the QTIP 3.25-bpw MoE decode weights + 32K hot-vocab table in Spark mode
only ([NOTICE](NOTICE)).

## License

AGPL-3.0-only ([LICENSE](LICENSE)); third-party components keep their own
licenses ([NOTICE](NOTICE), [docs/LICENSING.md](docs/LICENSING.md)). The model
weights are not distributed here; check the checkpoint's model card before
downloading.
