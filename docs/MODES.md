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

Strict uses BF16 attention and output projections in the MTP draft head.
Spark uses NVFP4 copies of those draft projections, with the corrected
round-to-nearest-even weight conversion. Target verification is present in both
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

`RadixArk/Qwen4-35B-A3B-NVFP4` ships all 256 routed experts in NVFP4 with static
`input_scale`s and its PLE n-gram table in FP8, while keeping its 30 Gated
DeltaNet layers, 10 full-attention QSA layers, shared experts, mHC highway, and
`lm_head` in BF16. Because BF16 dense projections leave a large fraction of GB10
decode bandwidth on the table, `qwen4-35b-a3b` uses `--mode` (`MODE` in `.env`)
to separate zero-requant target fidelity from full GB10 hardware acceleration:

- **`--mode strict`**: Zero load-time requantization of target weights. Forces
  `--attn-proj-dtype=bf16`, `ATLAS_QWEN4EXP_BF16_TO_MXFP8=0`,
  `ATLAS_QWEN4EXP_FP8_GDN=0`, and checkpoint BF16 `lm_head`, keeping GDN, QSA
  full-attention, shared experts, and `lm_head` in checkpoint BF16 alongside
  native NVFP4 routed experts, native FP8 PLE, pure BF16 KV, and exact-verified
  DFlash2 (`ATLAS_DFLASH_CONF_WIDTH=1`).
- **`--mode spark` (default)**: Keeps native NVFP4 routed experts, native FP8
  PLE, mHC highway, and pure BF16 KV intact while enabling load-time
  BF16→MXFP8 conversion for GDN, QSA full-attention, and shared-expert
  projections (`ATLAS_QWEN4EXP_BF16_TO_MXFP8=1`, `ATLAS_QWEN4EXP_PREFILL_W8A8=1`,
  `ATLAS_QWEN4EXP_MXFP8_DECODE=1`, `ATLAS_QWEN4EXP_MXFP8_SHARED=1`) plus
  per-row FP8 `lm_head` (`--lm-head-dtype=fp8`) so prefill, decode, and
  high-concurrency verify run on SM120 MXFP8 tensor cores and halve dense
  weight bandwidth (freeing ~1.9 GB for KV).

Both modes isolate their optional on-disk prefix caches under separate
subdirectories (`qwen4-strict/` and `qwen4-spark/`), reject precision flags
hardcoded in profiles, and keep DFlash2 exact verification on. See
[`results/2026-12-04-qwen4-35b-a3b/RESULT.md`](../results/2026-12-04-qwen4-35b-a3b/RESULT.md)
for the measured speed, prompt-logprob NLL delta, and quality comparison between
`strict` and `spark`.
