<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# The engine

SparkQwen runs [Atlas](https://github.com/Atlas-Inf/atlas), built from
[Enntity/atlas](https://github.com/Enntity/atlas) `feat/qwen38-flash-next-092` at
the commit pinned in [`install/atlas-source.json`](../install/atlas-source.json),
for the kernel target `qwen3.8-flash-next` (model type `qwen4_exp`).
[`install/build.sh`](../install/build.sh) refuses any other tree.

In **0.9.3**, `qwen4-35b-a3b` (TP=1) moves to `Enntity/atlas`
`feat/qwen4-35b-a3b-093` commit `6d651cb5` (tree `da963627`), keeping
`qwen3.8-flash-next` on `feat/qwen38-flash-next-092` `a4409fd6` and
`qwen3.8-27b` on `spark` `2e74e94e`.

In **0.9.2**, `qwen3.8-flash-next` (TP=2) moved to `Enntity/atlas`
`feat/qwen38-flash-next-092` commit `a4409fd6` (tree `26ee9919`), built on top
of the `feat/qwen4-35b-a3b` `5392f573` baseline. On top of `5392f573`, the 0.9.2
Flash-Next engine adds:

- **Prefill throughput (+46–65% vs 0.8.0)**: segmented tensor-core GDN prefill
  (`gdn_chunk_tc.cu`, `ATLAS_GDN_CHUNK_TC=1`) with mid-chunk checkpoint hooks,
  SP-pipelined fused gated-RMSNorm/sigmoid-gate MXFP8 epilogues
  (`mxfp8_fused_epilogue.cu`), exact FP32 fast QSA scorer + 2-pass radix top-k
  (`qsa_prefill_fast.cu`, `ATLAS_QSA_PREFILL_FAST=1`), fused
  `moe_q38_unpermute_blend`, small-M prefill MoE rows routing
  (`ATLAS_QWEN4EXP_PREFILL_SMALL_MOE_ROWS=1`), PDL (`ATLAS_QWEN4EXP_PDL=1`),
  and in `--mode spark`, a prefill-only FP8 E4M3 QSA attention shadow
  (`qsa_attn_fp8.cu`, `ATLAS_QSA_PREFILL_FP8=1`, decode KV remains 100% BF16)
  and an SP-scoped BF16-highway MXFP8/FP8 mHC prefill pipeline
  (`hc_post_stage_inject.cu`, `ATLAS_QWEN4EXP_PREFILL_HC_BF16=1`,
  `ATLAS_QWEN4EXP_PREFILL_HC_MX8=1`).
- **Exact-direct prefix replay (`ATLAS_EXACT_DIRECT=1`, `ATLAS_MARCONI_EXACT=1`)**:
  bypasses redundant leaf recompute on exact cached prefix hits, cutting 32K
  warm replay TTFT from 0.176 s to 0.053 s (0.031 s at 8K).
- **Decode, concurrency, and exact BF16 `lm_head` fidelity**: raises the native
  MTP exact-verify ceiling from `K=8` to `K=16` (`DEEP_MAX_DEPTH=15`,
  `EXACT_LANE_MAX_ROWS=16`, `GDN_VERIFY_KMAX=16`, `QDF_VERIFY_KMAX=16`,
  `VERIFY_SNAP_SLOTS=17`, `PROPOSE_BATCH_MAX_DRAFTS=15`) with tunable adaptive
  depth thresholds (`ATLAS_MTP_DEEP_THRESHOLDS=0.72,0.58,0.30,0.18`,
  `--num-drafts=13`, `ATLAS_QWEN4EXP_MTP_CONFIDENCE=0.35`), copy drafts
  (`ATLAS_QWEN_COPY_DRAFTS=1`), single-sequence `K<=4` TP=2 draft-head split
  (`ATLAS_QWEN4EXP_MTP_SINGLE_TP=1`), `ATLAS_PLE_CACHE_GB=8` (`2.85M` BF16 KV
  tokens = `10.9×262K`), and in `--mode spark`, 128B warp-coalesced FP8 mHC
  decode (`up_fp8` and `down_fp8` in `qwen4exp_hc_fp8_mma.cu`,
  `ATLAS_QWEN4EXP_HC_FP8=1`) and a 3-pass CUDA-graph-capturable Tensor-Core
  Q2-screened + exact BF16 top-K `lm_head` (`lm_head_q2_exact.cu`,
  `ATLAS_QWEN4EXP_LMHEAD_Q2_EXACT=1`) that keeps unmodified BF16 `lm_head`
  weights for both echo/fidelity scoring (`0.96131` overall NLL) and exact
  decode candidate refinement.

Earlier, in 0.8.0, both `qwen3.8-flash-next` and `qwen3.8-27b` shared the unified engine pin
`2e74e94e` (tree `1ca717fe`) on `Enntity/atlas` `spark`, based
on `spark` `4d9cccfbb` (Atlas-Inf `main` `cb4dcf9a7` plus SparkGLM 0.3.7 Phases
1–4). On top of `spark`, the unified branch carries fused ViT and prefill norm
launches (#43/#44), defer-only SSM verify pools and dead `mtp_prefill_hidden`
removal (~5.5 GB/rank saved on `qwen4_exp`), QKV MXFP8 activation quantization
reuse, C1 MTP `fc_hidden` batched projection, UMA K2/3/4 verify argmax,
2-broadcast packed `EP_CMD_VERIFY_BATCH`, skinny-MMA fallback for DFlash NVFP4
twins and joint conv, 128-row unchunked NVFP4 LM-head waves,
`ATLAS_ATTN_ROWS128` wired into single-stream paged prefill, the `qwen3_5`
prefix-cache `exact_replay_cap` fix, 2.2 GB dead prefill arena reclamation, 2D
DFlash capture, QKV W4A8 activation reuse, batched DFlash verify CUDA graphs and
parallel exact verify picks, retained page-locked H2D copies for DFlash/PLE/n-gram
staging, `ATLAS_DECODE_SHARE_MAX_CHUNK` (chunk 1 + continued chunks), empty
parameter-block grammar support for zero-parameter and optional-only Qwen3-Coder
XML tools, single-GPU queued-first-chunk prefill with decode-share capping,
opt-in CUTLASS SM120 native W4A4 dense-FFN prefill using static ModelOpt
`input_scale`s (`ATLAS_DENSE_FFN_CUTLASS_W4A4=1`), hybrid single-sequence exact /
wide-batch verify (`ATLAS_EXACT_BATCH=0`), and wide-batch DFlash propose
acceleration (`ATLAS_DFLASH_SKINNY_MAX_M=16`, shared padded target `lm_head`
twin `ATLAS_DFLASH_HEAD_TGEMM=1`, and the compacted-tail selector stride fix). Earlier,
0.7.0 pinned `8a193a86` (tree `6b6125af`, `5f79b46b` plus Enntity/atlas#23) for
Flash-Next and `q27/conc` (`a9db5243a`) for 27B; `5f79b46b` (tree `38c21dec`)
was Atlas-Inf `main` `2f9c37083`, carrying #321, #322 and #323 plus `spark`'s
own `.spark/` scripts. Since 0.5.0, `main` also ships
`verbatim_prompt = false` for this target (#319) and bans the `<tool_call>`
opener when a request declares no tools (#320). 0.5.1 qualified on a DGX
Spark pair on 2026-11-03 against 0.5.0 (greedy output and prompt logprobs
identical, tool calls 21/21, speed within 1%). 0.6.0 keeps that pin:
its Flash-Next image was rebuilt because the 27B
variant changed `install/`, and its engine binary's loaded sections are
byte-identical to 0.5.1's
([receipts](../results/2026-11-10-release-0.6.0/RESULT.md)). 0.6.1 changes
only the 27B engine pin; its Flash-Next image is again a rebuild of the same
engine ([receipts](../results/2026-11-10-release-0.6.1/RESULT.md)).
0.5.0 pinned `162b4226` (Atlas-Inf `main` `9c4519131` plus #321, #322 and
#323). 0.4.0 pinned Atlas-Inf
`main` `9b3473f0` with the SparkQwen 0.4.0 stack merged (#284..#287, #290,
#293, #294). The earlier
engine work reached `main` through Atlas-Inf PRs #265-#271, #273 and #274:
native MXFP8 shared expert, W8A8 and W4A4 prefill, packed PLE, the MTP drafter,
the Strict and Spark contract, reference serving behaviour and static YaRN.
Releases through 0.4.0 pinned `Enntity/atlas` `spark-shared`.
Model-specific kernels and serving policies remain gated by model type and
kernel target.

## Qwen3.8-27B on one Spark

`--model qwen3.8-27b` builds the `qwen3.8-27b` kernel target (model type `qwen3_5`)
from the same unified Enntity/atlas `spark` commit pinned in
[`install/atlas-source-27b.json`](../install/atlas-source-27b.json):
`2e74e94e` (tree `1ca717fe`). Earlier candidates pinned the standalone
`q27/conc` branch (up through `a9db5243a`), whose single-Spark serving work
(Atlas-Inf/atlas#333, #335, #337, prefix-cache fixes Enntity/atlas#18/#19,
shared-scan decode attention #20/#21, mixed-forward DFlash fix #22,
`--stream-loop-guards` #24, and fast cold start #34) is consolidated in
`spark`. Both models were measured on the unified 0.8.0 engine
([results](../results/2026-12-01-release-0.8.0/RESULT.md)).

## Qwen4-35B-A3B on one Spark

`--model qwen4-35b-a3b` builds the `qwen4-35b-a3b` kernel target (model type
`qwen4_exp`, 40 layers = 30 Gated DeltaNet + 10 QSA full-attention, 4-stream
low-rank mHC rank 256, PLE n-gram at layer 2, 256 routed experts top-8,
`H=2048`, `I=512`, 1M native context) from `Enntity/atlas` branch
`feat/qwen4-35b-a3b-093` pinned in
[`install/atlas-source-qwen4.json`](../install/atlas-source-qwen4.json):
`6d651cb5` (tree `da963627`).

On top of `5392f573` (`0.9.1`), **0.9.3 (`6d651cb5`, Waves 5E-1 through 5E-9)** adds:

- **ALDRISE DSpark-16 (`gamma=16`) + copy drafts + batch depth ladder**:
  switches Qwen4-35B-A3B speculation to ALDRISE's 3-bit Hadamard + int8 Markov
  DSpark-16 v3 Q3 drafter (`--dflash-gamma=16`, `--max-prefill-tokens=32768`,
  `ATLAS_DSPARK16_CONF_M=1`, `ATLAS_DFLASH_COPY_DRAFTS=1`,
  `ATLAS_DFLASH_COPY_SKIP_PROPOSE=1`, `ATLAS_DFLASH_BATCH_DEPTH=2:5,4:3,8:3,16:2,32:1,48:1`),
  keeping exact row-invariant target verification in both `spark` and `strict`
  modes.
- **Exact shared GB10 decode/verify/replay kernels (both `spark` and `strict`)**:
  exact-direct prefix replay (`ATLAS_EXACT_DIRECT=1`, `ATLAS_MARCONI_EXACT=1`),
  batched row-invariant QSA `qk_proj` (`bf16_gemv_m32_bn8` replacing per-row
  `M=1` cuBLAS GEMV loops) + 256-slot Split-K QSA decode attention
  (`qsa_decode_rows.rs`, `qsa.rs`), zero-spill double-buffered
  `skinny_w4a16_fast_t3`/`w4` (`m = 17..=32`, 148–172 regs, 0 spills, 2–3
  CTAs/SM) with SM120 CUTLASS MXFP8 retained for `m > 32`, zero-spill chunked
  `hc_mma_down_{fp4,fp8}_m64` (208–212 regs, 0 spills vs 596B/1724B spills),
  bit-exact 0-ULP MMA Q2-screened + BF16-refined `lm_head`
  (`ATLAS_QWEN4EXP_LMHEAD_Q2_EXACT=1` in `strict`), and fused W8A8 FP8 MoE
  gate+up prefill (`ATLAS_QWEN4_MOE_W8A8_FUSED_GU=1` in `strict`).
- **Spark-mode decode & prefill accelerators (`--mode spark` only)**: ALDRISE
  QTIP 3.25-bpw MoE decode overlay + 1-bit sign-sketch/32K hot-vocab exact BF16
  `lm_head` refinement (`ATLAS_QWEN4_LMHEAD_1BIT_REFINE=1`, preserving
  unmodified BF16 `lm_head` for echo/fidelity scoring), NVFP4 dense decode
  (`ATLAS_QWEN4EXP_DENSE_DECODE_NVFP4=all`), FP4 mHC decode (`HC_FP8=4`,
  default-off `HC_FIN_CL3=0` eliminating the 47.7 us cluster-3 launch stall),
  4-CTA cluster MXFP8 mHC slab-2048 prefill (`ATLAS_QWEN4EXP_PREFILL_HC_CLUSTER=1`),
  SMEM-coalesced W4A4 slot-FP4 MoE prefill (`ATLAS_QWEN4EXP_PREFILL_W4A4_SLOT_FP4=1`),
  prefill-only FP8 T4 QSA attention shadow (`ATLAS_QSA_PREFILL_FP8=1`,
  `ATLAS_QSA_FP8_T4=1`; decode KV stays 100% BF16), and fast tensor-core GDN
  chunk prefill (`ATLAS_GDN_CHUNK_TC_FAST=1`).

Earlier, the `feat/qwen4-35b-a3b` baseline (`5392f573`, tree `b56ebd16`) sat on
top of `spark` (`2e74e94e`) and integrated upstream Atlas-Inf PR #458 and PR #459:

- Target-local `kernels/gb10/qwen4-35b-a3b/nvfp4/KERNEL.toml` compiling 251
  kernels with `-DC8_H=2048u -DC8_I=512u -DQU_INTER=512u -DQDF_REPEAT=2
  -DHCM_FN_U=4u -DQBA_MAX_GROUPS=16` while leaving `qwen3.8-flash-next` and
  `strix-hip` kernels unchanged via `#ifndef` defaults and `try_shipped_kernel`.
- **v0.9.1 GB10 optimizations (`5392f573`)**: exact FP32 fast long-context QSA
  prefill scorer + 2-pass 11-bit MSB radix top-k (`qsa_prefill_fast.cu`,
  `ATLAS_QSA_PREFILL_FAST=1`, +15.2% 128K cold prefill), host-tracked text-only
  RoPE (`ATLAS_QWEN4EXP_PREFILL_HOST_IDS=1`), block-32/128 FP16-MMA FP8 mHC
  decode/verify collapse (`qwen4exp_hc_fp8_mma.cu`, `ATLAS_QWEN4EXP_HC_FP8=1`
  in `spark` mode, bit-identical NLL), hot-vocab 65,536 DFlash2 draft LM head
  (`dflash2_selector_hot.cu`, `ATLAS_DFLASH_HOT_VOCAB=65536`) + wider skinny-MMA
  ceiling (`ATLAS_DFLASH_SKINNY_MAX_M=64`), fused 3-way QKV MXFP8 +
  deinterleave/pack and batched QSA key staging (`qwen4_qkv_qsa_fast.cu`), K2
  verify penalty opt-out (`ATLAS_DFLASH_CONF_NO_K2_PENALTY=1`), tuned batch
  depth ladder (`2:5,4:3,8:3,16:2,32:2,48:1`), FIFO + 10K decode-share chunk
  cap (`ATLAS_PREFILL_SRPT=0`, `ATLAS_DECODE_TIME_SHARE=0.05`,
  `ATLAS_DECODE_SHARE_MAX_CHUNK=10240`), and automatic GB10 Cortex-X925 P-core
  pinning in `install/start-qwen4.sh`.
- Native official block-128 FP8 MoE support for `--mode strict`
  (`Qwen/Qwen4-35B-A3B-FP8`): auto-detected zero-requant FP8 routed expert
  loader, persistent register-double-buffered FP8 TC3 kernel for decode,
  verify, and short prefix-replay tails (`qwen4_moe_fp8_tc3.cu`, reusing
  `qwen4_moe_c8_tc3_plan128` for up to 128 rows), native SM120
  `m16n8k32.e4m3.e4m3` grouped W8A8 prefill (`qwen4_moe_w8a8_sm120.cu`),
  zero-sync/zero-alloc FP8 prefill arena scratch, fused `moe_q38_unpermute_blend`,
  and row-invariant `bf16_gemv_m32` for BF16 shared experts.
- Shape-specialized MoE TC3 persistent decode, rows, 128-row no-shared TC3 plan
  (`qwen4_moe_tc3_plan128.cu`), native SM120 CUTLASS W4A4/TCP prefill using all
  30,720 static ModelOpt expert `input_scale`s, and fused MoE unpermute/blend
  (`moe_q38_unpermute_blend.cu`).
- Transposed GQA=8 tensor-core QSA prefill (`qsa_attn_gqa8.cu`), slab-512 fused
  mHC post-stage-inject (`hc_post_stage_inject.cu`,
  `ATLAS_QWEN4EXP_PREFILL_HC_SLAB=512`), single-stream `gdn_chunk_tc` prefill,
  2-token/CTA BA prefill, and row-invariant multi-sequence prefill with DFlash2
  capture and midchunk tail checkpointing (`ATLAS_QWEN4EXP_PREFILL_ROWINV=1`,
  `ATLAS_QWEN4EXP_PREFILL_MULTI=1`, `ATLAS_QWEN4EXP_PREFILL_MULTI_CACHED=1`,
  `ATLAS_QWEN4EXP_PREFILL_MIDCHUNK_CKPT=1`).
- Next-layer `hc_pre` mixed read-out DFlash2 context taps (layers 20, 24, 28,
  32, and 36, matching the drafter's training distribution instead of an
  unweighted 4-stream mean) across prefill, `prefill_multi`, single decode, and
  batched verify (`ATLAS_QWEN4EXP_DFLASH_TAP=mean` opts back out).
- Native calibrated MXFP8 GDN, QSA full-attention, and shared-expert loading
  for `Enntity/Qwen4-35B-A3B-NVFP4` (with `ATLAS_QWEN4EXP_BF16_TO_MXFP8=1`
  retained as load-time fallback for BF16-dense NVFP4 checkpoints under
  `--mode spark`), feeding SM120 cuBLASLt W8A8 prefill and wide rows,
  `mxfp8_gemv_tc` decode, fused gated-RMSNorm / sigmoid-gate MXFP8 epilogues
  (`mxfp8_fused_epilogue.cu`), and BF16 MoE routers (`gate_nvfp4=None`).
- High-concurrency C=48 roofline path (`ATLAS_QWEN4EXP_WIDE_FAST=1`): 48-seq
  single-launch fused GDN decode/verify (`qwen4_gdn_rows48.cu`), zero-spill
  wide FP8 `lm_head` (`fp8_gemv_m64` / `fp8_gemv_m128` in `fp8_gemv_wide.cu`,
  PDL-registered), 64-seq single-chunk verify (`verify_batch_max_seqs()`),
  wide cuBLASLt DFlash2 batched propose (`ATLAS_DFLASH_SKINNY_MAX_M=16`),
  confidence-trimmed verify width (`ATLAS_DFLASH_CONF_WIDTH=1`), target-scoped
  PDL (`ATLAS_QWEN4_35B_PDL=1`), wide piecewise CUDA graphs, resident FP8 PLE,
  and batch speculation ladder `2:5,4:4,8:3,16:2,32:2,48:1`.
- Qwen4 XML tool-parser fixes: bare-identifier JSON fallback guarded against
  bare `<function=>`/`<invoke>` XML blocks so Go struct literals inside
  `<parameter=content>` are not hijacked, and wrapper-only newline stripping on
  `<parameter=KEY>...</parameter>` (matching Qwen4's `qwen4_detector.py`) so
  `write_file` preserves trailing EOF newlines and `apply_patch` preserves
  leading indentation.

See [`results/2026-12-04-qwen4-35b-a3b/RESULT.md`](../results/2026-12-04-qwen4-35b-a3b/RESULT.md)
for the measured `strict` and `spark` receipts on one DGX Spark.

The [tool-call guard](TOOL-GUARD.md) runs by default after parsing, before
returning calls to clients. It is shared serving code; model decoding and GPU
kernels are unchanged by the guard.

[Strict and Spark](MODES.md) share the checkpoint's native target precision.
Strict retains BF16 draft projections; Spark uses NVFP4 draft copies through
the shared RNE weight quantizer. Both retain native MTP. The loader validates
native tensor shapes and precision before conversion, and startup validates
the TP2/EP2 mode contract before GPU allocation.

Literal tool-envelope strings in user prose, schema descriptions and historical
argument values are encoded as ordinary text. The checkpoint template still
emits native function/parameter tool-call envelopes. The same serving code
handles OpenAI and Anthropic requests, including streaming. Literal fragments
split across tokens survive streaming and end-of-stream flushing. Qwen reasoning
preserves literal tool markup until its explicit thinking terminator. Required
tool grammar starts after that terminator; its first reasoning sample suppresses
the native tool opener, matching subsequent reasoning samples.

Strict MTP prompt absorption batches only the BF16 K/V projections in groups
of up to eight rows, preserving the scalar reduction order and skipping unused
Q projections. The GPU parity check compares real checkpoint K/V tensors
against scalar GEMV, including tail batches and both TP2 shards.

The exact engine commit and tree are authoritative in
[`install/atlas-source.json`](../install/atlas-source.json). A common source tree
does not repin an already deployed SparkGLM image or qualify an untested model
configuration. See the [0.2.0 qualification](../results/2026-10-22-common-engine/RESULT.md)
for that release's built image, measured scope and limitations.

The 0.3.0 additions preserve timestamped Qwen video planes through prompt
construction and MRoPE, sample actual source frames across a full clip, and
bound decoded frame area. Display-carveout KV sizing now includes QSA state
for the additional tokens. See [Video](VIDEO.md) and [Memory profiles](MEMORY-PROFILES.md).

The 0.3.1 common-engine qualification pinned
`adb7a5b381ce0f8cafc29e37d11622c63e6ebdb9` (tree `a2965af0d0e9de275523855b7bcf247c0bc0b944`).
Model-specific execution remains selected by kernel target and checkpoint type.
The shared media decoder retains GLM's reference frame sampler, canvas sizing,
normalization and final-frame padding alongside Qwen's timestamped video path.
Qualification applies to the exact product image, not the branch name alone.
GLM and Qwen preserve literal XML examples inside streamed reasoning. GLM's
native tool opener still ends reasoning and enters the validated tool parser;
legacy model leak guards remain in place.

## Static YaRN profiles

The opt-in `4x512k` and `4x1m` profiles apply factors 2 and 4 to target
attention, native MTP and QSA together. Partial interleaved MRoPE is retained,
and both ranks agree on the effective parameters before loading weights.
Native profiles keep their existing positional paths. Checkpoint files are
not edited. The [0.4.0 qualification](../results/2026-10-27-yarn/RESULT.md)
records the exact image, numerical checks, focused accuracy/performance
comparisons and limits. This release also includes the shared forced-tool
selection fixes inherited from `spark-shared`.

## Historical engine layers

The sections below describe the dated releases that were integrated into the
common tree. Their measurements apply to those releases. The previous fidelity
release at `63bebfa6` is documented in the
[2026-10-20 review](../results/2026-10-20-fidelity-review/RESULT.md).

### Layer history

The historical `sparkqwen/atlas-<date>-<name>` release tags use four layers,
each on top of the one before; the second and third, and the model-independent RC16 commits,
form the shared layer `upstream/atlas-shared-20261015-vision`:

1. **Atlas-Inf `main` at `7ffd183f`.**
2. **SparkGLM's upstream GLM-5.3-Flash series** (tags `upstream/glm53-flash-*`,
   historically organized as an upstream proposal series in the Enntity fork).
   This integration and its PRs remain in Enntity repositories. It carries the
   model-independent work: prefill FIFO
   and SRPT ordering, disconnect retirement, strict structured output with
   linear-cost grammar compile, `min_tokens` end-ban, whole-block prefix
   sharing, CUTLASS error drain, race hardening, KV sizing from the engine's
   own footprint, prefill-only state snapshots, warm-turn skip, and the RDMA
   pair-communication stack (direct all-reduce, one-shot small all-reduce,
   command ring). Its GLM-only paths are gated by model type or kernel target
   and stay off for `qwen4_exp`.
3. **The Qwen3.8-Flash-Next series** (`upstream/qwen38-flash-next-*`), in the
   historical proposal order. Listed below; current work and PRs stay in Enntity repositories.
4. **SparkQwen-only commits** on `sparkqwen/atlas-<date>-<name>`. Listed
   below, after the Qwen series.

## Qwen3.8-Flash-Next series

From Atlas-Inf branches not yet on its `main` (picked with
`git cherry-pick -x`, so each commit names its origin):

| Change | Atlas-Inf origin |
|---|---|
| QSA top-k by device radix select | `perf/qsa-radix-topk` 66dbda37 |
| Token-fused mHC collapse for up to four tokens | `perf/fnext-hc-token-fused` 8ca15b8b, 4e6297e5 |
| Kernel name on launch failure; prefill metadata kept clear of decode MoE scratch | `mlperf/gb10-run` a31fcadd, b8c784de |
| The oldest pending request is admitted first | `fix/slai-aging` 4e42f921 |
| Decode metadata sized to the padded rung | `fix/decode-meta-rung` 5eda7c5c, 9d84bace |
| No mid-chunk tail capture while auxiliary state is live | `fix/fnext-midchunk-aux` c41d8298 |

Historical bringup checks: every option then enabled by the profiles was checked bit-exact
against the engine with it off (same prompt logprobs, same greedy text), except
where noted:

| Change | Switch |
|---|---|
| The `qwen3.8-flash-next` target starts on the GLM series (optional MoE unpermute kernel, GLM-only kernel probes declared absent) | always |
| Two-Spark TP=EP=2 for `qwen4_exp`: Gated DeltaNet and attention sharded, routed experts expert-parallel, mHC, PLE, QSA indexer and LM head replicated | `--tp-size 2 --ep-size 2` |
| Attention shards quantized with the full matrix's NVFP4 scale | always |
| Concurrent decode with a sequence past the QSA bound goes per sequence under EP/TP (it killed both ranks) | always |
| MTP speculation at TP2, including past the QSA bound | `--speculative` |
| Piecewise CUDA graphs for decode and verify, collectives inside the graphs, wide runs | `ATLAS_QWEN4EXP_DECODE_GRAPH`, `_COLLECTIVES`, `_WIDE` |
| Vectorized mHC decode kernels | `ATLAS_QWEN4EXP_HC_FAST` |
| MTP depth up to 3 with an adaptive ladder, NVFP4 draft head, confidence stop | `ATLAS_QWEN4EXP_MTP_DEPTH`, `ATLAS_MTP_SINGLE_DEPTH_ADAPT`, `ATLAS_QWEN4EXP_DRAFT_HEAD_NVFP4`, `ATLAS_QWEN4EXP_MTP_CONFIDENCE` |
| Verify that gives the same tokens as serial decode, up to four draft rows, so speculation also runs inside `<think>` | `ATLAS_QWEN4EXP_EXACT_VERIFY` |
| Multi-sequence batching with the same output as one sequence at a time, including a batched path for small batches | `ATLAS_QWEN4EXP_BATCH_FAST`, `_BATCH_SMALL` |
| Vocab-split LM head with a batched head GEMM | `ATLAS_QWEN4EXP_LMHEAD_SPLIT`, `_LMHEAD_BATCHM` |
| Faster MoE row kernels; fused decode steps | `ATLAS_QWEN4EXP_MOE_FAST`, `_DECODE_FUSE` |
| Prefill kernels for MoE, Gated DeltaNet, the QSA scorer and mHC; sequence-parallel prefill across both Sparks | `ATLAS_QWEN4EXP_PREFILL_MOE`, `_GDN`, `_QSA_SCORE`, `_HC`, `_SP` |
| `min_tokens` accounting fixes and vLLM-compatible `ignore_eos` | always |
| **Opt-in, lossy:** FP8 Gated DeltaNet projections | `ATLAS_QWEN4EXP_FP8_GDN` (`FP8_GDN=1`) |
| Tensor-core QSA prefill (an opt-in until RC15 made it the two-Spark default; `=0` falls back) | `ATLAS_QWEN4EXP_PREFILL_QSA_TC2R` |

Measurements of these, with receipts:
[results/2026-10-05-bringup](../results/2026-10-05-bringup/RESULT.md).

## RC15 and RC16 commits

The model-independent ones (the speculation, tie-rule, loop-steering,
Poolside-stream and refusal rows, and the prefill-cache maintenance) are in the
shared layer, so SparkGLM runs them too; the rest are SparkQwen-only.

Each is behind a default-off `ATLAS_*` switch that the shipped profiles turn
on ([`install/profiles/`](../install/profiles/) lists them all). Exact means
the same tokens with the option on and off; two options change the numerics
baseline itself (noted) and were gated on quality and on the exactness
checks below, which they keep.

| Change | Switch |
|---|---|
| Speculation commits the tokens plain greedy decode commits: one tie rule (lowest index) on host and GPU, per-position reasoning state, tool state replayed in verify | always |
| Batched speculation across up to eight sequences with exact verify windows of up to eight rows; dynamic draft depth up to 7; one batched forward per MTP step | `ATLAS_MTP_MAX_SEQS`, `ATLAS_MTP_DYNAMIC_DEPTH`, `ATLAS_QWEN4EXP_MTP_DEPTH` |
| Row- and chunk-invariant prefill, so a prefix-cache hit gives the tokens the uncached request gives | `ATLAS_QWEN4EXP_PREFILL_ROWINV` |
| Routed MoE and mHC decode on tensor cores, row-invariant (new numerics baseline) | `ATLAS_QWEN4EXP_MOE_TC`, `_HC_MMA`, `_MOE_NO_CLAMP` |
| Prefill MoE on the checkpoint's own weight planes, without the K-major duplicate (31.6 GiB returned to the KV pool) | `ATLAS_QWEN4EXP_PREFILL_MOE_NODUP` |
| Several short prompts, including ones that hit a cached prefix, in one prefill forward | `ATLAS_QWEN4EXP_PREFILL_MULTI`, `_PREFILL_MULTI_CACHED` |
| Long-context QSA decode: device top-k past 64K, row-batched decode | `ATLAS_QWEN4EXP_QSA_TOPK_WIDE`, `_QSA_DECODE_ROWS` |
| Prompt-tail and mid-chunk prefix-cache checkpoints, so a follow-up turn restores at the end of the last prompt | `ATLAS_QWEN4EXP_FINISH_LEAF`, `_PREFILL_MIDCHUNK_CKPT` |
| Verify kernels: vocab-split LM head for the verify rows, register-tiled 32-row BF16 GEMV, persistent NVFP4 rows for the draft head and wide verify GEMVs | `ATLAS_QWEN4EXP_LMHEAD_SPLIT_VERIFY`, `_ROWS32_TILE`, `_W4_ROWS`, `_W4_ROWS_WIDE` |
| Prefill kernels: bit-identical FP8 q/k/v, BA and MoE GEMMs; pipelined sequence-parallel reduce-scatters and all-gathers; grouped tile order for the PLE projections | `ATLAS_QWEN4EXP_PREFILL_FP8_W2`, `_BA_ROWS`, `_MOE_W2`, `_SP_PIPE`, `_SP_RS_PIPE`, `_PREFILL_GEMM_RASTER` |
| Deferred and fused Gated DeltaNet and QSA commits after verify | `ATLAS_QWEN4EXP_EXACT_DEFER`, `_GDN_COMMIT_FUSE`, `_QSA_COMMIT_TABLE` |
| MTP bootstrap no longer serialized behind the context-commit levers | `ATLAS_MTP_DFLASH_CTX_SCOPED` |
| `min_tokens` end-token ban at the target pick and in drafts | `ATLAS_QWEN4EXP_EOS_BAN` |
| **RC16:** content-loop steering: after a tail the content-loop watchdog would end, the next pick skips the cycle's continuation token (up to 3 times a request), the same rule at every pick so speculation still commits serial decode's tokens; changes output only where a loop forms | `ATLAS_LOOP_STEER`, `ATLAS_LOOP_STEER_MAX` |
| **RC16:** a Poolside-format stream holds a call's header until the call validates (GLM; not this model's parser) | always |
| **Maintenance:** blocking chat replies preserve their full text alongside refusal metadata after a refusal-prefix match; classifier behavior is unchanged ([Atlas-Inf issue172](https://github.com/Atlas-Inf/atlas/issues/172)) | always |

The profiles also arm Atlas's own content-loop watchdog with a threshold of
32 (`ATLAS_CONTENT_LOOP_WATCHDOG`, `ATLAS_CONTENT_LOOP_MIN_REPEATS`): it ends a
response whose tail repeats a 2-64 token pattern 32 times back to back, once
steering has been spent. A request's `repetition_detection` object overrides
the threshold.

The maintenance pin also accepts `.weight_packed` projections in the namespace
audit (Enntity/atlas PR1); missing routed-expert layers still fail clearly.

## Prefill-cache maintenance

The engine batches non-NVMe cache eviction for contiguous prefill. It scans
eligible leaves once, then selects victims from a heap in the same
`(last_access, node_id)` order as the previous code. It reclaims exactly the
allocation shortfall; blocks still referenced by active sequences keep the
existing allocation fallback. Single-block eviction retains the original
linear victim search, avoiding heap setup in decode. NVMe spill is separate,
and sharded latent pools retain per-position allocation.

This changes CPU cache bookkeeping, with no changes to model weights or
numeric kernels. The [maintenance receipts](../results/2026-10-13-prefill-cache/RESULT.md)
separate the measured prefill candidate from the final single-block review
correction and record the qualification limits.

## FP4-Local series

Fifty-five commits on top of the shared-engine release (the last only moves
a unit test's fixture read to run time, so a release build compiles it). Those marked `shared:`
in their subject are model-independent and are candidates for the shared
layer; until they move, they sit in the `sparkqwen` layer. Every path below
turns on only when the checkpoint is FP4-Local, detected from its tensors; the
NVFP4 checkpoint loads exactly as before.

| Mechanism | Switch (default) |
|---|---|
| Lossless decoder for NVFP4 block scales stored as CSF (`*.nvfp4_csf_fixed` + `*.nvfp4_csf_exceptions`), checked against each weight's shape | always |
| MXFP8 → BF16 expansion of the checkpoint's MXFP8 projections, exact | always |
| Gated DeltaNet and attention decode read the checkpoint's MXFP8 bytes (row-invariant tensor-core GEMVs, BF16 activations) | `ATLAS_QWEN4EXP_MXFP8_DECODE` (on; `0` decodes the BF16 copy) |
| W8A8 MXFP8 prefill: cuBLASLt block-scaled FP8 GEMMs, kernels limited to in-order (row-invariant) ones and tuned per row bucket at load, activations quantized by ModelOpt's rule, fused into the mHC collapse for the Gated DeltaNet input; frees the BF16 copies | `ATLAS_QWEN4EXP_PREFILL_W8A8` (on; `0` keeps exact BF16 prefill) |
| NVFP4 PLE n-gram table read through a packed row file with per-chunk CRC32 checks and source identity; one NVMe read per row | `ATLAS_PLE_PACKED_DIR` (the profiles set `/atlas-ple`); `ATLAS_PLE_PACKED_VERIFY=full` checks every chunk on open |
| Native NVFP4 MTP experts; the ViT's W4A16 linears expanded to BF16; FP32 norms rounded to BF16 | always |

The decode GEMVs reuse GLM's MXFP8 kernels; the CSF codec and the MXFP8
activation rounding follow vLLM's and NVIDIA Model Optimizer's published
formats (attributions in the engine source).

## Drafter series

Thirty-six commits on top of the FP4-Local release (`sparkqwen/atlas-20261016-fp4local`,
9f64bf6b). Commits marked `shared:` are model-independent; they sit in the
`sparkqwen` layer until the shared layer moves. Every switch below is off in the
engine and on in the shipped profiles unless the table says otherwise. With
every switch off the engine behaves as the FP4-Local release did, byte for byte.

| Mechanism | Switch (profiles) |
|---|---|
| The MTP drafter's attention KV holds the target's own rows: after each verify the accepted rows are rewritten from the target's verified streams (it kept rows computed from its own chained drafts), through a K/V-only row pass | `ATLAS_QWEN4EXP_MTP_ABSORB` (on) |
| The drafter's KV over the prompt, filled at the end of prefill from the target's streams (a restored prefix-cache span stays unfilled; the pool grows by one window a speculating sequence) | `ATLAS_QWEN4EXP_MTP_PREFILL=<rows>` (16384) |
| The drafter's MoE router in BF16 (the target's stays NVFP4) | `ATLAS_QWEN4EXP_MTP_BF16_ROUTER` (on) |
| The dynamic draft depth decides every N verifies instead of 48, so a reply reaches deep drafts sooner; an optional starting ceiling | `ATLAS_MTP_DEEP_WINDOW=16` (on); `ATLAS_MTP_DEEP_START` (off) |
| A newly admitted prompt longer than one prefill chunk queues its first chunk behind the prefills in flight instead of running it at admission; on two Sparks the worker gets that chunk's command when it runs. Prompts that fit one chunk still run at admission | `ATLAS_PREFILL_QUEUE_FIRST_CHUNK` (on) |
| Copy drafts (prompt and reply lookup) in place of the MTP head's propose on the exact-verify lane | `ATLAS_QWEN_COPY_DRAFTS` (off: no gain under the 8-row verify cap) |
| Drafter-only BF16 attention; a flat `pre_fc_norm_hidden` | `ATLAS_QWEN4EXP_MTP_BF16_ATTN`, `ATLAS_QWEN4EXP_MTP_FLAT_NORM` (off: slower, and worse, measured) |
| W8A8 review hardening: per-bucket MXFP8 kernels only on the (cuBLASLt, N, K) shapes the sweep verified, in-order kernels with split-K 0 or 1, a retune after a refused kernel, install errors that say how to load without W8A8, bounds checks | always (prefill numerics unchanged: same prompt logprobs) |

The drafter fixes follow how vLLM's and TensorFold's Qwen3.8-Flash-Next MTP
speculators keep the drafter's context (the target's streams for the prompt and
every committed token); no code was taken from either.

## Vision admission series

Twenty commits on top of the drafter release (`sparkqwen/atlas-20261016-drafter`,
1aa8d99f), for [issue #10](https://github.com/Enntity/sparkqwen/issues/10).
Most are marked `shared:`: they are model-independent and sit in the
`sparkqwen` layer until the shared layer moves (GLM's admitted image sizes
are kept as they were). Text requests are unaffected (identical greedy output and
prompt logprobs).

| Mechanism | Setting |
|---|---|
| The Qwen encoder's output window holds one prefill chunk's images (it held one encoder batch, so more than one 2048x2048 image's rows in a request failed); each chunk encodes only the images it computes, and warm multi-chunk prompts splice their own rows (a chunk could splice a cached image's rows in place of the next image's) | always (24,584 rows, 120 MiB a GPU, at 16K chunks) |
| Admission from image headers before any decode or GPU work: a request over its limit gets 400 `vision_input_too_large`; one that would exceed the in-flight budget gets 503 `vision_capacity_busy` with `Retry-After: 2`; a request is admitted whole | `--vision-max-request-rows` (default half the budget, 32,768), `--vision-max-inflight-rows` (65,536) |
| Header probes read the EXIF orientation; an image decodes to at most 640 MiB, at most two decodes over 192 MiB at once (videos too) | always |
| Qwen images are resized only past the encoder bound (an image that fit encodes as before) | always |
| A sequence's pixels and budget are released at the end of its prefill, on every path | always |
| On two Sparks the worker waits for the head's encode as an idle receive | always |
| Every encoded image re-encoded alone and compared byte for byte (a diagnostic; one extra encode per image) | `ATLAS_VISION_CHECK_ROWS` (off) |

## Changing the engine

Engine changes go upstream to Atlas-Inf `main` first, retaining model-specific
gates. Update the product
source pin, version and profiles together, then build and qualify that exact
image. Historical product branches and tags remain provenance references.

Single and batched bootstrap decode also report scores from the processed row used for token selection. First-prefill-token bias support is unchanged; the first returned score may be null. Exact-image serial/speculative score qualification remains required.
