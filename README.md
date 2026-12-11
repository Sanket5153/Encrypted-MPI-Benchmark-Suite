# Encrypted MPI Benchmark Suite (EMBS)

**Project creator and maintainer:** [Sanket Shivaji Thakare](https://github.com/Sanket5153)

Development candidate v0.4.0 — campaign runner changes require target-system validation. Research tooling for comparing ordinary MVAPICH2 2.3 with experimental BoringSSL, OpenSSL, Libsodium and Crypto++ MPI variants.

## Interactive quick start

Run `./embs.sh` in a terminal (no arguments). On first use, confirm the local installation and source paths; settings are saved to Git-ignored `config/local.json`. Use the numbered menus to install, verify, benchmark, profile, inspect compilation reports and change settings. Multiple profiles, implementations and tests can be selected with comma-separated numbers. Only registered PASS entries are offered for optimized profiles. Original installations remain available in legacy mode. The menu prints each exact command and asks for confirmation before execution. `0` returns to the previous menu; `back` cancels parameter entry. Existing command-line commands remain supported for batch jobs. See [installation guide](docs/Installation_Guide.md). The comparative menu selects and inspects runs; automatic cross-profile speedup calculation is not implemented yet.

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

## Test-indexed research layout (v0.3.0)

```bash
bash embs.sh list
bash embs.sh run --test multipair --ranks 2,4,8 --max-size 65536
bash embs.sh run --test extended --ranks 16,24,32,48 --max-size 65536
```

The extended alias uses exactly the existing multipair kernel; any multipair sweep with a rank count above 8 is filed under 03.1_Extended_Scalability. It defaults to 16,24,32,48 if the rank option retains its original default. Test folders under tests/ match the Notion numbering and contain README.md and config.json. Implemented tests share src/embs.c (no duplicated kernel); pending tests contain documentation/config only, not executable stubs. --all still runs the original three kernels, with per-test subdirectories inside an All_Tests campaign. Own nonblocking benchmark is experimental and explicitly selected; collectives are pending.

Example new single-test result:

```text
results/03.1_Extended_Scalability/
  Run_2026-12-07_18-30-00_123456_Ranks-16-24-32-48_Max-64KiB/
    01_Raw_Data/measurements.csv
    02_Analysis/{summary,comparison,statistics}.csv
    03_Graphs/*.svg
    04_Logs/*.log
    05_System_Info/{Run_Configuration.json,System_Information.txt}
    Final_Report.html
    checkpoint.sqlite3
```

Legacy root CSV names, manifest.json, system_information.txt and final_report.html are retained as compatibility files. Existing result directories are never moved. Use the exact printed Results: directory, not the newest top-level folder, with --input or --resume. Example: bash embs.sh report --input results/03_MultiPair/Run_<actual-name>. Run names include local date/time and microseconds. Categories exist from the start; analysis and graphs populate after completion. No automatic scaling.svg is promised: existing plots show bandwidth and timing against message size by rank count. For --all, per-test summaries reflect overall configuration status, not independent pass/fail decisions.

Resume an old checkpoint using the exact source version that created it (source hashes changed). Finish active runs before updating. All results remain Git-ignored. Run python3 -m unittest discover -s tests -p 'test_*.py' for local non-MPI regression checks; actual cluster execution must still be validated.



## Experimental nonblocking (v0.4.0)

Use our own EMBS tool, not upstream OSU executables. No MPI installation recompilation; the small benchmark executable is compiled against each existing installation.

```bash
bash embs.sh verify --test nonblocking --ranks 2 --max-size 64
bash embs.sh run --test nonblocking --ranks 2 --max-size 4096 --warmup 20 --iterations 100 --repetitions 3
```

Start with verification across all nine configurations, then small performance pilot only if every configuration passes. Limit 64 KiB; exactly two ranks, one send/receive per rank and completion in posting order. Small-message verification checks 501 exchanges to cross the upstream counter wrap. All measured sizes receive preflight correctness checks. No production safety claim, no measurement of overlap or windowed throughput. Time is per simultaneous two-way exchange; bandwidth counts both payloads. Existing CSV column us_per_message and overhead field are retained for compatibility, but for this test mean exchange time. Results stored under results/05_NonBlocking for runs; verify uses existing verification directory. --all intentionally unchanged. Existing source-version checkpoint restriction applies. Runtime testing on target remains necessary.

## Experimental Broadcast (v0.4.1)

See [06 Broadcast](tests/06_Broadcast/README.md). Root fixed at zero, secure Libsodium BLOCKED, other eight configurations eligible. Nonzero campaign status deliberately reports incomplete coverage. Existing MPI libraries unchanged. Do not treat blocked as failed runtime or zero bandwidth. Explicit test only; --all unchanged.

## Experimental Allgather (v0.4.2)

See [07 Allgather](tests/07_Allgather/README.md). Equal byte blocks, MPI_COMM_WORLD only, ranks 2/4/8, 64 KiB cap, all nine configurations eligible subject to preflight. Existing MPI libraries unchanged. --all unchanged.

## Experimental Alltoall (v0.4.3)

See [08 Alltoall](tests/08_Alltoall/README.md). Explicit benchmark, existing MPI installations unchanged. All nine eligible subject to preflight.

## Experimental Alltoallv (v0.4.4)

See [09 Alltoallv](tests/09_Alltoallv/README.md). Positive variable counts, guarded displacements, actual remote plaintext throughput; explicit test only.

## Experimental Wait (v0.4.5)

See [10 Wait](tests/10_Wait/README.md). Secure receive completion only. Waitsome is declared upstream but no implementation was found; verify installed symbols. No fallback to ordinary Waitsome in secure mode.

## Hardware instruction profiling (experimental)

Run `bash embs.sh profile --test pingpong --ranks 2 --max-size 65536 --warmup 1000 --iterations 10000 --repetitions 1` (or `--test bandwidth`). Existing EMBS normal/secure executables, exact linked crypto DSO, local inherited perf cycles:u sampling and objdump. Results in `results/12_Hardware_Profiling/`; open Runtime_Report.html and runtime_summary.csv. CPU flags, static instruction counts, runtime samples and exact mapped evidence are separate. NOT SAMPLED is not absence; INCONCLUSIVE means no mapped crypto samples. No MPI rebuild, no privilege changes. Profile timing is not an ordinary benchmark. Target runtime validation required.
