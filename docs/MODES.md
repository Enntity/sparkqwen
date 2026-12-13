<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# Strict and Spark

Set `MODE=spark` (the default since 0.7.0) or `MODE=strict` in `.env`, or run
`./start.sh --mode strict`. Managed launchers pass `SPARKQWEN_MODE`; the per-node
entry point accepts `--mode strict|spark`. Use the same mode on both ranks. Custom profiles must select the Qwen kernel
target exactly once, retain TP2/EP2 and BF16 KV, and enable native speculation
with a positive draft count. Conflicting duplicate mode arguments are rejected.

Both modes use TP2/EP2, BF16 KV, the checkpoint's native target precision and
its native MTP head. HC and PLE norm weights remain F32; the target router and
LM head remain BF16; MXFP8 projections and the shared expert retain their
checkpoint representation. Native FP4 experts retain their checkpoint scales.
The loader rejects incompatible target formats instead of silently converting
them into an approximate execution path.

Strict uses BF16 attention and output projections in the MTP draft head,
unmodified BF16 mHC projections with the F32 prefill highway, BF16 QSA prefill
attention, and direct BF16 `lm_head` GEMV (`ATLAS_QWEN4EXP_HC_FP8=0`,
`ATLAS_QSA_PREFILL_FP8=0`, `ATLAS_QWEN4EXP_PREFILL_HC_BF16=0`,
`ATLAS_QWEN4EXP_PREFILL_HC_MX8=0`, `ATLAS_QWEN4EXP_LMHEAD_Q2_EXACT=0`).
Spark uses NVFP4 copies of the MTP draft projections (with the corrected
round-to-nearest-even weight conversion), block-32/128 FP8 mHC decode/prefill
(`ATLAS_QWEN4EXP_HC_FP8=1`, `ATLAS_QWEN4EXP_PREFILL_HC_BF16=1`,
`ATLAS_QWEN4EXP_PREFILL_HC_MX8=1`), a prefill-only FP8 E4M3 QSA attention
shadow (`ATLAS_QSA_PREFILL_FP8=1`; decode KV remains 100% BF16), and a 2-bit
Tensor-Core screen followed by exact BF16 candidate refinement for decode
`lm_head` (`ATLAS_QWEN4EXP_LMHEAD_Q2_EXACT=1`; echo/prompt-logprob scoring uses
the unmodified BF16 `lm_head` directly, measuring `0.96131` overall NLL with 0
non-finite tokens on SparkModelBench v2). Target verification is present in both
modes. Approximate draft proposals can change acceptance and speed; qualification
must check the resulting output against a same-image serial control.

Use request-level `disable_mtp: true` for serial comparisons. Strict does not
mean serial execution. An unavailable or incompatible MTP head is a startup
error when a mode is selected.

The old `FP8_GDN=1` opt-in conflicts with the native-target contract and is
rejected in either mode. Checkpoint sampling and reasoning defaults remain in
force unless the request explicitly overrides them. Neither mode promises
identical text to an older release, another tensor-parallel topology or another
numerical reference. See the release's measured qualification and limitations.

The release profiles clear the full prefill scratch arena. The inherited
`ATLAS_GLM_ZERO_ROWS=1` shortcut is disabled because no Qwen-specific stale-byte
check qualified it across the profiles. Historical speed observations alone
do not establish its correctness.

## Qwen4-35B-A3B (`--model qwen4-35b-a3b`)

Official BF16 `Qwen/Qwen4-35B-A3B` is 113.65 GB on disk and does not fit
natively on a single 128 GB DGX Spark, so `qwen4-35b-a3b` pairs `--mode`
(`MODE` in `.env`) with the matching single-Spark checkpoint to cleanly
separate **official unmodified Qwen weights** from **full GB10 NVFP4 + MXFP8
acceleration**:

- **`--mode strict` (Official Weights)**: Downloads and serves Alibaba Cloud's
  official [`Qwen/Qwen4-35B-A3B-FP8`](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8)
  checkpoint unchanged (zero target weight requantization). Forces
  `--attn-proj-dtype=bf16`, `ATLAS_QWEN4EXP_BF16_TO_MXFP8=0`,
  `ATLAS_QWEN4EXP_FP8_GDN=0`, `ATLAS_QWEN4EXP_HC_FP8=0`,
  `ATLAS_QWEN4EXP_HC_FIN_CL3=1`, `ATLAS_QSA_PREFILL_FP8=0`,
  `ATLAS_GDN_CHUNK_TC_FAST=0`, `ATLAS_QWEN4_ROUTER_PREFILL_TC=0`, and
  `ATLAS_QWEN4_LMHEAD_1BIT_REFINE=0`, keeping all 256 routed experts in official
  block-128 FP8 (persistent FP8 TC3 decode/verify rows + fused SM120 W8A8
  gate+up prefill `ATLAS_QWEN4_MOE_W8A8_FUSED_GU=1`), resident FP8 PLE, and GDN,
  QSA full-attention, shared experts (`bf16_gemv_m32`), mHC highway, and
  `lm_head` (accelerated with bit-exact 0-ULP MMA Q2 screening + exact BF16
  refinement `ATLAS_QWEN4EXP_LMHEAD_Q2_EXACT=1`) in unmodified BF16 alongside
  pure BF16 KV and target-verified ALDRISE DSpark-16 (`gamma=16`, copy drafts,
  batch depth ladder `2:5,4:3,8:3,16:2,32:1,48:1`). Use `qwen4`, `qwen4-swarm`,
  or `qwen4-max` with `--mode strict` (`qwen4-saver`'s 0.65 budget is sized for
  NVFP4).
- **`--mode spark` (default)**: Downloads and serves
  [`Enntity/Qwen4-35B-A3B-NVFP4`](https://huggingface.co/Enntity/Qwen4-35B-A3B-NVFP4)
  (calibrated from official `Qwen/Qwen4-35B-A3B` BF16: per-expert GPTQ NVFP4
  routed experts with per-layer max static `input_scale`s + 250 input-calibrated
  GPTQ MXFP8 GDN, QSA full-attention, and shared-expert projections loaded
  natively without runtime requantization + BF16 MoE routers `gate_nvfp4=None` +
  official resident FP8 PLE + BF16 `lm_head` + pure BF16 KV) paired with the
  Apache-2.0 ALDRISE decode overlay (`q4_qtip_w13_optA_tp1.bin`,
  `q4_qtip_w2_353b_tp1.bin`, `vocab_q4_32768_hot.bin` from
  [`ALDRISE/Qwen4-35B-A3B-ALDRISE-SM121`](https://huggingface.co/ALDRISE/Qwen4-35B-A3B-ALDRISE-SM121))
  and ALDRISE DSpark-16 (`gamma=16`). Enables QTIP 3.25-bpw MoE decode, 1-bit
  sign-sketch + 32K hot-vocab exact BF16 `lm_head` refine
  (`ATLAS_QWEN4_LMHEAD_1BIT_REFINE=1`, preserving unmodified BF16 `lm_head` for
  echo/fidelity), NVFP4 dense decode (`ATLAS_QWEN4EXP_DENSE_DECODE_NVFP4=all`),
  FP4 mHC decode (`ATLAS_QWEN4EXP_HC_FP8=4`, `ATLAS_QWEN4EXP_HC_FIN_CL3=0`),
  4-CTA cluster MXFP8 mHC slab-2048 prefill, SMEM-coalesced W4A4 slot-FP4 MoE
  prefill, prefill-only FP8 T4 QSA attention shadow (`ATLAS_QSA_PREFILL_FP8=1`,
  `ATLAS_QSA_FP8_T4=1`; decode KV stays 100% BF16), and fast tensor-core GDN
  chunk prefill (`ATLAS_GDN_CHUNK_TC_FAST=1`).

Both modes isolate their optional on-disk prefix caches under separate
subdirectories (`qwen4-strict/` and `qwen4-spark/`), reject precision flags
hardcoded in profiles, and keep DFlash2 exact verification on. See
[`results/2026-12-04-qwen4-35b-a3b/RESULT.md`](../results/2026-12-04-qwen4-35b-a3b/RESULT.md)
for the measured speed, prompt-logprob NLL delta vs official FP8, and quality
comparison between `strict` and `spark`.
