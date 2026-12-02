<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# SparkQwen 0.8.0: unified Atlas engine and SparkModelBench head-to-head

Measured on 2026-12-01 and 2026-12-02 across one pair of NVIDIA DGX Sparks
(GB10, 128 GB unified memory each, `gpu-clock-cap.service` active at
300–2,200 MHz). Managed serving was suspended on both Sparks during every run
so neither host carried competing inference traffic.

SparkQwen 0.8.0 retires the standalone `q27/conc` branch. Both
`qwen3.8-flash-next` (TP=2) and `qwen3.8-27b` (TP=1) now build from the same
commit on `Enntity/atlas` `spark` (`2e74e94e6`, tree `1ca717fe`), carrying
Atlas-Inf `main` (`cb4dcf9a7`), SparkGLM 0.3.7 Phases 1–4, and the SparkQwen
0.8.0 engine and scheduler work. Both published images ran the full 5-lane
[SparkModelBench](https://github.com/Enntity/sparkmodelbench) suite (`918e86b`,
RigMark 1.3.0, low effort) back-to-back against two competing Spark stacks per
model on the same hardware and clock cap.

## Images

| | Qwen3.8-Flash-Next (TP=2) | Qwen3.8-27B (TP=1) |
|---|---|---|
| Tags (install tree `d1b605e7`) | `d1b605e76f01`, `0.8.0` | `d1b605e76f01-27b`, `0.8.0-27b` |
| Registry manifest digest | `sha256:dbc84106339b2c9521f7c32b4aa611c3656ea9548ee5025d503df1dc20fffedd` | `sha256:47efa4c12e1ca53dc6cfdb20e8c8887d580dc5595bc75328bfaac6e6f0e46fd0` |
| Local image ID | `sha256:1f0a100d12241285026fda6e27b65a486ed71e94b9ae0e4bb2ed08cc352cf2e6` | `sha256:5ed30fa6a4acda26b2d2c50386791153edcb4313095135453cca20f1dc6f35f2` |
| Engine | Enntity/atlas `spark` `2e74e94e6` (tree `1ca717fe`) | Enntity/atlas `spark` `2e74e94e6` (tree `1ca717fe`) |
| Engine binary SHA-256 | `28394a50…4ba62e4f` | `c0e137c9…502395e3` |
| Workspace tests & Clippy | 8,908 passed, 0 failed (313 GPU-ignored), Rust 1.93.1 Clippy clean | same source commit and build check |

Both SparkModelBench runs below executed directly on these published images.
All four tags were verified for anonymous pull from GHCR on the second Spark.

## What changed in 0.8.0

- **Unified engine on `Enntity/atlas` `spark` (`2e74e94e6`).** Both models
  share the SparkGLM 0.3.7 RDMA and runtime stack (`ATLAS_RDMA_ONESHOT_SM_STAGE=1`,
  `STRIPE_MIN=16384`, `ONESHOT_MAX=8388544`, `PAIR_SPIN_US=30000`, `PREFILL_SRPT`,
  `STRICT_SPEC`), fused ViT/prefill norm launches (#43/#44), and retained
  page-locked H2D staging (`dflash_head/markov.rs`, `ple/verify.rs`,
  `ngram_cache/resident.rs`) to eliminate hidden `cuStreamSynchronize` stalls.
- **Zero-parameter and optional-only Qwen3-Coder XML tool grammar.** Fixed the
  tool grammar compiler where zero-parameter or all-optional XML tools emitted
  an unsatisfiable parameter rule, which had caused agent loops in RigMark
  Quality. Both models now pass **4/4** RigMark Quality tasks.
- **27B prefill, staggered C4, and wide-batch speculation:**
  - Opt-in CUTLASS SM120 native W4A4 dense-FFN prefill using the checkpoint's
    static ModelOpt QAD `input_scale`s (`ATLAS_DENSE_FFN_CUTLASS_W4A4=1`),
    lifting cold 8K–128K prefill from 1,400–973 tok/s to **1,808–1,112 tok/s**
    (+14 to +29%) while matching or improving held-out NLL (`-43,720.58` vs
    `-44,198.96` on 65,916 tokens).
  - Single-GPU queued-first-chunk prefill (`ATLAS_PREFILL_QUEUE_FIRST_CHUNK=1`)
    with SRPT, burst drain (`ATLAS_PREFILL_BURST=1`), and a 4K decode-share
    chunk cap (`ATLAS_DECODE_SHARE_MAX_CHUNK=4096`, `ATLAS_DECODE_TIME_SHARE=0.3`),
    cutting staggered 4×16K Stream-0 TTFT from 53.5 s to **10.65 s** and total
    wall time from 76.88 s to **65.88 s** (max visible gap 2.54 s).
  - Hybrid verify (`ATLAS_EXACT_BATCH=0` with `ATLAS_EXACT_VERIFY=1` and
    `ATLAS_SKINNY_MMA=1`): single-sequence decode and verify (1..=16 rows) stay
    byte-identical to serial decode, while multi-sequence verify batches past
    16 rows use fast tile GEMMs. Wide drafter proposes add
    `ATLAS_DFLASH_SKINNY_MAX_M=16`, the shared padded target `lm_head` twin
    (`ATLAS_DFLASH_HEAD_TGEMM=1`), and a compacted-tail selector stride fix,
    lifting C8 aggregate throughput from 129.2 tok/s (`27b` pre-fix) to
    **157.92 tok/s** and cutting C8 TTFT from 2.21 s to **1.20 s**.
  - Fixed `exact_replay_cap` so identical prompts hit the prefix cache in
    **0.12–0.38 s** from 8K to 128K instead of recomputing from scratch, and
    wired `--dflash-window-size=2048` on DFlash2-only profiles (`27b` pool
    ~544K tokens; `27b-max` dual DFlash2+DSpine + 2,042 MiB display carveout
    365,376 BF16 KV tokens).
- **Flash-Next memory headroom and dual-rail auto-pairing.** Defer-only SSM
  verify pools (51 MB), skipped decode-rollback ring (3.8 GB saved), dead
  `mtp_prefill_hidden` removal, and `ATLAS_PLE_CACHE_GB=2` hold **3,550,160**
  BF16 KV tokens on `8x262k` with **11–12 GiB** `MemAvailable` on rank 0 and
  zero swap traffic. `fabric.py` and `install/fabric-ports.sh` auto-pair both
  active ConnectX-7 RoCE v2 rails (`rocep1s0f0,roceP2p1s0f0`), and
  `ATLAS_QWEN4EXP_FINISH_LEAF=1` is active.
- **Launcher parity.** Added `gpu-clock-cap.sh` (`./start.sh clock-cap`),
  `--tool-guard stream`, and 27B support for `DISPLAY_CARVEOUT` (default on in
  `27b-max`) and disk prefix caching (`PREFIX_CACHE_DIR`).

---

## Qwen3.8-Flash-Next (TP=2, 2× DGX Spark)

### SparkModelBench head-to-head (`918e86b`, RigMark 1.3.0, low effort, 2,200 MHz cap)

All three stacks ran on the same idle DGX Spark pair with dual-rail 200 Gb/s
ConnectX-7 RoCE v2 (MiaAI-Lab vLLM's stock `start-v030.sh` uses a single
rail). Complete cards:
- SparkQwen 0.8.0 (`8x262k`, Spark mode): [sparkmodelbench-flash-next/CARD.md](sparkmodelbench-flash-next/CARD.md) · [result.json](sparkmodelbench-flash-next/result.json)
- KindlingAI `gr8 v1.2.0` (`kindlingai/Qwen3.8-Flash-Next-exlr8` @ `4943478f`, EXLR8 3.00-bit `bit300`, MTP=3): [competitors/flash-next-kindlingai-gr8-v1.2.0-CARD.md](competitors/flash-next-kindlingai-gr8-v1.2.0-CARD.md)
- MiaAI-Lab vLLM `v0.30.0` (`nvidia/Qwen3.8-Flash-Next-NVFP4` @ `fc694b54`, TP=2/EP=2, MTP=3 + 47k EN/code draft vocab): [competitors/flash-next-mia-vllm-v0.30.0-CARD.md](competitors/flash-next-mia-vllm-v0.30.0-CARD.md)

| Lane / Metric | SparkQwen 0.8.0 (`8x262k`) | KindlingAI `gr8 v1.2.0` | MiaAI-Lab vLLM `v0.30.0` |
|---|---:|---:|---:|
| Weights / KV | FP4-Local · BF16 KV (3.55M) | EXLR8 3.00-bit · INT4/FP8 KV (2.10M) | NVFP4 · BF16 KV (1.43M) |
| RigMark Quality (4 tasks, 300 s) | **4/4** (308.4 s) | **4/4** (154.2 s) | **4/4** (273.5 s) |
| RigMark code decode (median of 5) | 115.41 tok/s (4/5 gates) | **125.21 tok/s** (5/5 gates) | 67.61 tok/s (5/5 gates) |
| RigMark prose decode (median of 5) | 58.56 tok/s (5/5 gates) | **81.54 tok/s** (5/5 gates) | 43.31 tok/s (5/5 gates) |
| RigMark structured decode (median of 5) | 129.14 tok/s (5/5 gates) | **133.84 tok/s** (5/5 gates) | 74.12 tok/s (5/5 gates) |
| Cold prefill 8K / 32K (tok/s) | **4,155 / 4,175** | 3,210 / 3,171 | 3,408 / 3,503 |
| Cold prefill 64K / 128K (tok/s) | **3,954 / 3,592** | 3,110 / 3,010 | 3,473 / 3,441 |
| Immediate replay 8K / 32K / 64K / 128K (TTFT) | **0.15 / 0.18 / 0.22 / 0.30 s** | 2.55 / 10.34 / 21.07 / 43.53 s | 0.33 / 0.28 / 0.36 / 0.36 s |
| Staggered C4 (4×16K) median wall | **30.42 s** (3/3 full) | 33.64 s (3/3 full) | 33.83 s (3/3 full) |
| Staggered C4 Stream 0 TTFT / max gap | **4.55 s** / 3.96 s | 10.71 s / **0.72 s** | 8.47 s / 2.34 s |
| Concurrency C1 / C2 agg (tok/s) | 78.15 / 122.00 | **106.60 / 144.06** | 56.31 / 97.20 |
| Concurrency C4 / C8 agg (tok/s) | **196.44 / 284.50** | 184.69 / 242.19 | 161.83 / 251.31 |
| C8 per-stream / TTFT | 40.21 tok/s / **0.60 s** | **43.24 tok/s** / 1.59 s | 34.66 tok/s / 0.62 s |

Notes on Flash-Next:
- SparkQwen 0.8.0 leads cold prefill at every depth (8K–128K), immediate prefix
  replay (0.15–0.30 s), staggered C4 wall time (30.42 s) and Stream-0 TTFT
  (4.55 s), C4 and C8 concurrency aggregate (196.44 / 284.50 tok/s), and BF16 KV
  capacity (3.55M tokens).
- KindlingAI `gr8 v1.2.0` re-quantizes weights to 3.00-bit EXLR8 with INT4/FP8
  KV and leads single-stream decode (especially prose at 81.54 tok/s), C1/C2
  concurrency, and staggered C4 max gap (0.72 s), while recomputing `/v1/completions`
  prefix replays in full (2.55–43.53 s). KindlingAI `tesserax v0.4.20` (EXLR8
  `bit300` + DFlash2) was also measured in `--moe tp` (92.8 code / 43.6 prose /
  124.2 structured; 1,101 tok/s 8K and 622 tok/s 32K prefill) and `--moe ep`
  (51.0 code; 964 tok/s 8K prefill); `gr8 v1.2.0` outperformed it on every lane
  and is the KindlingAI entry above.
- On SparkQwen 0.8.0 RigMark code generation, one of five runs hit the 8,192-token
  output cap (`4/5` code gates, `14/15` overall; prose `5/5`, structured `5/5`).
  RigMark Quality passed **4/4** (`python-expiry` 47.9 s, `go-transfer-ledger`
  226.8 s, `payment-recovery` 24.3 s, `evidence-revisions` 9.4 s). Depth 262,144
  is skipped by SparkModelBench's 8-token output reserve against
  `context_limit = 262144`.

### Flash-Next `sq_bench`, exactness, and probes (`raw/flash-next/`)

Run on the unified branch before the final clippy/test cleanup commit
(`3cc3cc06f312`; Flash-Next kernels unchanged in `d1b605e76f01`):

| Check | Unified 0.8.0 | 0.2.0 Spark18 baseline |
|---|---:|---:|
| `sq_bench` decode code / JSON / prose (3×384 tok) | **92.28 / 72.33 / 61.83 tok/s** | 91.33 / 70.17 / 60.91 |
| `sq_bench` cold TTFT 2K / 8K / 16K / 28K (2 reps) | **0.68 / 1.98 / 3.92 / 6.96 s** | 0.72 / 2.05 / 4.01 / 7.08 s |
| `sq_bench` conc C1 / C2 / C4 / C8 agg (2×256 tok) | **62.71 / 94.08 / 149.48 / 208.55 tok/s** | 58.05 / 89.50 / 139.52 / — |
| `sq_bench` warm TTFT 8K / 20K (turns 1–5 median) | **0.166 s / 0.213 s** | `FINISH_LEAF` was ignored |
| `sq_bench` Strict decode code / JSON / prose | **78.55 / 62.14 / 54.45 tok/s** | 75.96 / 62.01 / 53.43 |
| `greedy_eq` Serial (`disable_mtp=true`) vs Spark C1/C4/C8 vs Strict C1 | **8/8 identical** in every pair | 8/8 |
| `greedy_eq --prefix` Spark C1 vs C8 | **8/8 identical** | 8/8 |
| `tool_probe` (7 cases × 3 runs) | **21/21** | 21/21 |
| `quality_probe` (arithmetic / 24K two-hop needles) | **40/40 / 12/12** | 40/40 / 12/12 |
| `lp_repeat` (65,916 tokens × 3 Spark + 1 Strict) | **REPRODUCIBLE** (`60ef41b17fa4`, sum `-45695.8395`, identical across Spark & Strict) | — |
| `4x512k` YaRN (`--num-drafts=7`) boot & smoke | passed (`17*23 = 391`), **3,316,288 max KV tokens** (`40.3 GB`) | — |
| Rank-0 / Rank-1 `MemAvailable` after full `sq_bench` | **11 GiB / 14 GiB**, 0 B swapped | Rank 0 paged in 0.7.0 |

---

## Qwen3.8-27B (TP=1, 1× DGX Spark)

### SparkModelBench head-to-head (`918e86b`, RigMark 1.3.0, low effort, 2,200 MHz cap)

All three stacks ran on one idle DGX Spark (GB10, 128 GB, 2,200 MHz clock cap).
SparkQwen 0.8.0 was measured with `PROFILE=27b-max` (dual DFlash2 + DSpine
routed per request, 32 slots, 2,042 MiB display carveout, 365,376 BF16 KV
tokens); the single-drafter default `27b` profile carries the same W4A4 prefill,
scheduler, grammar, and wide-batch verify levers with ~544K BF16 KV tokens and
64 slots. Complete cards:
- SparkQwen 0.8.0 (`27b-max`): [sparkmodelbench-27b/CARD.md](sparkmodelbench-27b/CARD.md) · [result.json](sparkmodelbench-27b/result.json)
- TensorFold Native `v1.3.7` (`RadixArk/Qwen3.8-27B-NVFP4` @ `554ebba9`, FP8 KV, DFlash2 + copy drafts): [competitors/27b-tensorfold-v1.3.7-CARD.md](competitors/27b-tensorfold-v1.3.7-CARD.md)
- MiaAI-Lab SGLang + DFlash2 (`RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead` @ `009632fe`, FP8 KV, `z-lab/Qwen3.8-27B-DFlash2`): [competitors/27b-mia-sglang-dflash2-CARD.md](competitors/27b-mia-sglang-dflash2-CARD.md)

| Lane / Metric | SparkQwen 0.8.0 (`27b-max`) | TensorFold Native `v1.3.7` | MiaAI-Lab SGLang + DFlash2 |
|---|---:|---:|---:|
| Weights / KV | NVFP4-QAD + TandemLLM · BF16 KV (365K) | NVFP4/FP8 · FP8 KV (8×262K) | NVFP4/FP8/BF16 head · FP8 KV (1.53M) |
| RigMark Quality (4 tasks, 300 s) | **4/4** (187.7 s) | **4/4** (159.2 s) | **4/4** (328.4 s) |
| RigMark code decode (median of 5) | 82.47 tok/s (5/5 gates) | **97.04 tok/s** (5/5 gates) | 49.33 tok/s (5/5 gates) |
| RigMark prose decode (median of 5) | 32.09 tok/s (5/5 gates) | **35.53 tok/s** (5/5 gates) | 20.12 tok/s (5/5 gates) |
| RigMark structured decode (median of 5) | 129.38 tok/s (5/5 gates) | **134.56 tok/s** (5/5 gates) | 60.53 tok/s (5/5 gates) |
| Cold prefill 8K / 32K (tok/s) | 1,808 / 1,626 | 1,362 / 1,267 | **2,008 / 1,714** |
| Cold prefill 64K / 128K (tok/s) | **1,432 / 1,112** | 1,114 / 891 | 1,389 / 1,006 |
| Immediate replay 8K / 32K / 64K / 128K (TTFT) | **0.12 / 0.17 / 0.24 / 0.38 s** | 5.90 / 25.78 / 58.84 / 147.16 s | 4.11 / 5.69 / 8.02 / 12.47 s |
| Staggered C4 (4×16K) median wall | 65.88 s (3/3 full) | 72.39 s (3/3 full) | **60.09 s** (3/3 full) |
| Staggered C4 Stream 0 TTFT / max gap | **10.65 s** / **2.54 s** | 13.54 s / 3.31 s | 17.01 s / 21.11 s |
| Concurrency C1 / C2 agg (tok/s) | 50.10 / 72.17 | **50.71 / 87.98** | 32.12 / 58.08 |
| Concurrency C4 / C8 agg (tok/s) | 115.58 / 157.92 | **137.94 / 189.36** | 103.18 / 172.71 |
| C8 per-stream / TTFT | 22.92 tok/s / 1.20 s | **27.16 tok/s** / 1.26 s | 24.63 tok/s / **0.65 s** |

Compared with SparkQwen 0.7.0 (`66.4` code, `30.4` prose, `86.5` structured,
`106.2` C8, and recomputed replays) and our initial pre-fix 0.8.0 draft (`75.7`
code, `99.0` structured, `129.2` C8, `1,400–973` prefill, `76.88 s` C4 wall,
`2/4` Quality), the shipped 0.8.0-27b image gains **+24% code**, **+50%
structured**, **+49% C8 concurrency** over 0.7.0, passes **4/4** RigMark Quality
in 187.7 s (`python-expiry` 44.0 s, `go-transfer-ledger` 115.4 s,
`payment-recovery` 19.1 s, `evidence-revisions` 9.2 s), leads long-context cold
prefill at 64K and 128K (1,432 / 1,112 tok/s), leads immediate prefix replay by
30–380× (0.12–0.38 s vs 4.11–12.47 s on SGLang and 5.90–147.16 s on TensorFold),
and holds the lowest staggered C4 Stream-0 TTFT (10.65 s) and max visible gap
(2.54 s) among the three stacks while keeping BF16 KV cache.

TensorFold Native `v1.3.7` leads single-stream decode (97.04 code / 35.53 prose /
134.56 structured) and short-prompt concurrency (189.36 tok/s at C8) using FP8
KV cache and copy drafts, while recomputing `/v1/completions` prompt replays in
full (5.90–147.16 s). MiaAI-Lab SGLang + DFlash2 leads 8K/32K cold prefill
(2,008 / 1,714 tok/s) and staggered C4 total wall time (60.09 s), with a 21.11 s
staggered C4 stall gap and slower single-stream decode (49.33 code / 20.12
prose).

### 27B probes, exactness, and observed limits (`raw/27b/`)

| Check (on shipped `d1b605e76f01-27b`, `27b-max`) | Result |
|---|---|
| `tool_probe` (`tools-27b-0.8.0.json`, 7 cases × 3 runs) | **21/21** |
| `quality_probe` (`qprobe-27b-0.8.0.jsonl`) | **40/40** arithmetic, **12/12** 24K two-hop needles |
| `greedy_eq` serial (`disable_mtp=true`) vs `0.8.0-27b` C1 (`greedy-27b-0.8.0-c1.json`) | **8/8** byte-identical |
| `lp_repeat` (`lp-27b-0.8.0.json`, 65,916 tokens × 3 runs) | Runs 1 & 2 identical (`65b87845ac9b`, sum `-43720.5814`, 138.8 / 128.3 s); Run 3 diverged (`0b27063d0701`, sum `-43655.4155`, 108.7 s) |

**Observed `lp_repeat` Run-3 delta:** Under `ATLAS_DENSE_FFN_CUTLASS_W4A4=1`,
Runs 1 and 2 of the 65,916-token prompt logprob test matched bit-for-bit with
lower negative log-likelihood (`-43,720.58`) than W4A8 (`-44,198.96`), while
Run 3 completed faster (108.7 s) with a different logprob hash (`0b27063d0701`,
sum `-43,655.42`). Under W4A8 (`ATLAS_DENSE_FFN_CUTLASS_W4A4=0`, `lp-27b-opt.json`),
all 3 runs were bit-identical (`8800842404ad`, sum `-44,198.9642`). Set
`ATLAS_DENSE_FFN_CUTLASS_W4A4=0` if strict bit-exact multi-chunk prompt-logprob
repeatability is required over prefill throughput.

Two profile regressions were also caught and reverted during qualification:
1. **`ATLAS_GLM_PC_EVICT=1` / `ATLAS_GLM_PC_BRANCH=1` on 27B:** evicted
   intermediate restore-ladder checkpoints behind `<think>`-stripped turns,
   regressing `sq_bench` warm TTFT from 0.28 / 0.34 s to 6.04 / 15.23 s.
   Removed from all 27B profiles (`raw/27b/bench-27b-r2-warmfix.json`).
2. **`ATLAS_ATTN_PREFILL_FUSED_QROPE=1` on 27B:** same-host GB10 A/B
   (`raw/27b/bench-27b-b0.json`, `bench-27b-b1.json`) measured 3–4% slower
   prefill across 2K–28K; kept off, while `ATLAS_ATTN_ROWS128=1` ran level at
   2K–16K and +8.2% faster at 28K.

### Hardware thermal note

During an earlier 27B prefill run on the second Spark (after 49 days uptime and
an hour of continuous testing), the host powered itself off mid-`prefill/32768`
with `gpu-clock-cap.service` active at 2,200 MHz and no kernel or OOM log
entries (`spark-b` in SparkGLM's `2026-10-13-clock-cap` investigation). After
reboot, every full 5-lane 27B and Flash-Next SparkModelBench run across all six
configurations completed cleanly. One-second telemetry on the 27B run recorded
peak 74.8 W, 2,177 MHz, 82 °C GPU, 96.6 °C hottest ACPI zone, and 17.9–19.6 GiB
`MemAvailable`.

## Not rerun in this release

Video checks, the 60-case long-context set, the literal-XML battery, the
DaisyRose-27B checkpoint overlay, and the disk prefix-cache tier retain their
dated receipts and were not rerun on the 0.8.0 images.
