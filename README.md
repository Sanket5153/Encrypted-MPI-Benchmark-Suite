# Encrypted MPI Benchmark Suite (EMBS)

**Project creator and maintainer:** [Sanket Shivaji Thakare](https://github.com/Sanket5153)

Development candidate v0.2.1 — campaign runner changes require target-system validation. Research tooling for comparing ordinary MVAPICH2 2.3 with experimental BoringSSL, OpenSSL, Libsodium and Crypto++ MPI variants.

## Quick start

Clone inside the Benchmarks directory of an installation root containing 01_Baseline through 05_CryptoPP, then:

```bash
bash embs.sh verify
bash embs.sh run --test pingpong --max-size 4096 --iterations 100 --repetitions 3
bash embs.sh report --input results/<run-directory>
```

Use --root /path/to/Installations if cloned elsewhere. Use --backend baseline,openssl to select variants. Use --all for the three implemented benchmarks, --ranks 2,4,8 for concurrent pairs. Default max message 1 MiB; begin small on unverified backends. Python 3.9+, Bash, GCC, ldd, nm and installed MPI/crypto libraries required. No pip packages or root needed. No environment script required; subprocess environments isolated. Results and binaries ignored by Git.

## Implemented modules

- Build and dynamic linkage verification for five backends (nine normal/secure configurations).
- Blocking byte payload correctness checks in both directions.
- Ping-pong half round-trip latency, sequential one-way bandwidth, concurrent blocking ping-pong pairs.
- Repetitions, raw logs, summary and measurements CSV, median and same-backend overhead report.

The original three benchmarks have been exercised on the maintainer's target system; the updated runner has not yet been validated there. See [roadmap](docs/ROADMAP.md) and [limitations](docs/SAFETY.md). Run verify before performance tests. Reports are provisional and may contain partial measurements if a test failed; inspect summary.csv first.

Upstream: [Encrypted-MPI-Communication](https://github.com/abu-naser/Encrypted-MPI-Communication). Standard MPI calls are not automatically encrypted. No upstream source or binaries redistributed. Research only; not production security. No license assigned to new code pending owner approval.

## Campaign storage and resume (v0.2)

```bash
bash embs.sh run --all --max-size 4096 --ranks 2,4,8 --warmup 5 --iterations 20 --repetitions 2
# Resume using exactly the same options and printed result directory:
bash embs.sh run --all --max-size 4096 --ranks 2,4,8 --warmup 5 --iterations 20 --repetitions 2 --resume results/<run-directory>
```

Each successful measurement is committed to a local SQLite checkpoint. Resume checks settings and source hash, rebuilds and re-verifies, and skips committed samples. Do not change installed libraries or hardware placement between sessions; source fingerprint does not fingerprint MPI binaries. CSV exports refresh after each configuration and on resume; checkpoint is authoritative after interruption. Automatic report includes comparison.csv, statistics.csv, final_report.html and SVG graphs. Per-test folders contain logs and raw CSV; root contains build/verification logs, manifest.json, system_information.txt, master_summary.csv and combined_measurements.csv. Local metadata may contain host topology; do not publish raw results without review. Reports can be partial on failures. Run report manually after interruption if needed (resume first to export committed data).

Only pingpong, bandwidth, multipair are enabled by --all today. Bidirectional, nonblocking, collective, application and optimization tests remain gated pending API/source audit and validation. The 1 MiB ceiling remains unchanged. No claims of production safety.

## Readable result directory names (v0.2.1)

New runs create a named directory directly under results/, for example:

```text
results/03_MultiPair_Ranks-16-24-32-48_Max-64KiB_2026-12-07_17-18-00_123456/
results/01_PingPong_Ranks-2_Max-1MiB_2026-12-07_17-18-00_123456/
results/02_Bandwidth_Ranks-2_Max-1MiB_2026-12-07_17-18-00_123456/
```

Examples use local cluster time and microseconds to distinguish runs. All selected test subdirectories and their measurement CSV headers are created before benchmarking begins. Existing timestamp-only folders remain unchanged. Use the printed Results: path for reporting or resume. Wait for active runs to finish before pulling updates: resume requires the original source fingerprint, so a checkpoint started with an older version must be resumed using that version.
