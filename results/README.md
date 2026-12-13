# Results

Latest comparative reports:
- [SparkQwen 0.9.3 Qwen4-35B-A3B TP=1 Spark & Strict SparkModelBench v2 qualification, 2026-12-13](2026-12-13-release-0.9.3/RESULT.md)
- [SparkQwen 0.9.2 Qwen3.8-Flash-Next TP=2 SparkModelBench v2 qualification, 2026-12-12](2026-12-12-release-0.9.2/RESULT.md)
- [Qwen4-35B-A3B on one DGX Spark (SparkQwen 0.9.0, Spark & Strict), 2026-12-04](2026-12-04-qwen4-35b-a3b/RESULT.md)
- [SparkModelBench v2 quality, recall & fidelity backfill (Flash-Next & 27B), 2026-12-02](2026-12-02-sparkmodelbench-v2/RESULT.md)
- [SparkQwen 0.8.0 serving release & head-to-head receipts, 2026-12-01](2026-12-01-release-0.8.0/RESULT.md)

Each directory is one measured configuration: `RESULT.md` says what was run
and what it showed, `raw/` holds the unedited receipts, and `SHA256SUMS`
covers every raw file.

```sh
cd results/2026-10-05-bringup && sha256sum -c SHA256SUMS
```

To add a result, record the image tag (`./start.sh status`), the profile, the
opt-ins, and every repetition you ran, including slow ones. Measure the
baseline on the same pair, and put its receipts in `raw/` too.
