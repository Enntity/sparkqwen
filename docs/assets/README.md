<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# SparkQwen cards

`banner.png` is the README hero (2172 × 724). `social-preview.png` is the
matching social card (1733 × 907); `social-preview.jpg` is its same-dimension
JPEG export, below 1 MB.

The cards show the three models SparkQwen serves and how to pick one:
Qwen4-35B-A3B on one DGX Spark (`./start.sh --model qwen4`; NVFP4+QTIP,
DSpark-16, 1M native context), Qwen3.8-Flash-Next on two DGX Sparks at TP=2
(`./start.sh --model flash-next`, the default; FP4-Local, native MTP, up to
262,144-token requests by profile), and Qwen3.8-27B on one DGX Spark
(`./start.sh --model 27b`; NVFP4-QAD, DFlash2, 262,144-token requests).

They were composed by [`make_cards.py`](make_cards.py) from the 0.4.0 cards
(this directory at commit `a0d38a3`), which the built-in image generation tool
had produced from [these prompts](PROMPTS.md). The script keeps the purple
arcade frame, starfield, logo, title lettering, wireframe tunnel and URL as they
were, paints out the version, subtitle, metric columns and supporting lines, and
sets the new text in Press Start 2P (SIL Open Font License 1.1; the font is not
shipped here):

```sh
python3 docs/assets/make_cards.py OLD_CARDS_DIR PressStart2P-Regular.ttf docs/assets
```

Both cards were visually checked after re-rendering on 2026-12-13 for **0.9.3**
with SparkModelBench v2 figures (RigMark 1.3.0, low effort, temperature 0):

- **Qwen4-35B-A3B (TP=1, `qwen4`, Spark):** code **203.1 tok/s** (median of 5),
  C8 capped concurrency **423.1 tok/s** aggregate (median of 3), cold 32K
  prefill **10,846 tok/s** (8K 10,322 / 64K 10,578 / 128K 10,032 / 262K 8,721
  tok/s, median of 3).
- **Flash-Next (TP=2, `8x262k`, Spark):** code **129.9 tok/s** (median of 5),
  C8 capped concurrency **310.0 tok/s** aggregate (median of 3), cold 32K
  prefill **6,368 tok/s** (8K 6,059 / 64K 6,240 / 128K 5,930 tok/s, median of 3).
- **Qwen3.8-27B (TP=1, `27b-max`):** code **82.5 tok/s** (median of 5), C8
  capped concurrency **157.9 tok/s** aggregate (median of 3), cold 8K prefill
  **1,808 tok/s** (median of 3).

All repetitions, prefill depths, staggered C4 runs, quality receipts and limits
are in [results/2026-12-13-release-0.9.3](../../results/2026-12-13-release-0.9.3/RESULT.md),
[results/2026-12-12-release-0.9.2](../../results/2026-12-12-release-0.9.2/RESULT.md),
and [results/2026-12-01-release-0.8.0](../../results/2026-12-01-release-0.8.0/RESULT.md).

The tool-guard label describes the default-on pattern filter, not protection
from all exfiltration. See [coverage and limits](../TOOL-GUARD.md).

Committing these files does not itself update GitHub's saved social preview.
