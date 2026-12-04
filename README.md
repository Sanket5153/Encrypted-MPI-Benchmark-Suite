# Encrypted MPI Benchmark Suite (EMBS)

**Project creator and maintainer:** [Sanket Shivaji Thakare](https://github.com/Sanket5153)

Development candidate v0.1.0 — target-system validation pending. Research tooling for comparing ordinary MVAPICH2 2.3 with experimental BoringSSL, OpenSSL, Libsodium and Crypto++ MPI variants.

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

Not yet runtime-tested on target. See [roadmap](docs/ROADMAP.md) and [limitations](docs/SAFETY.md). Run verify before performance tests. Reports are provisional and may contain partial measurements if a test failed; inspect summary.csv first.

Upstream: [Encrypted-MPI-Communication](https://github.com/abu-naser/Encrypted-MPI-Communication). Standard MPI calls are not automatically encrypted. No upstream source or binaries redistributed. Research only; not production security. No license assigned to new code pending owner approval.
