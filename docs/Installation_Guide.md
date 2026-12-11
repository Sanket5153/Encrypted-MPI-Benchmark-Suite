# Isolated optimization installation (experimental)

Run `./embs.sh --install` from the suite. Select comma-separated profiles and MPI implementations, then confirm. Use `--dry-run` to print paths without building. All builds are local, rootless, and use the original local sources, including the custom Crypto++ wrapper. No system packages or original installs are changed. Source directories must contain complete buildable source; stale absolute generated paths cause an explicit failure. BoringSSL needs CMake and the tools required by its bundled revision.

Example:

    ./embs.sh --install --profiles o3 --backends baseline --jobs 16 --dry-run
    ./embs.sh --install --profiles o3 --backends baseline --jobs 16
    ./embs.sh --install-status
    ./embs.sh --compilation-report
    ./embs.sh verify --profile o3 --backend baseline --max-size 65536 --ranks 2
    ./embs.sh run --profile o3 --test pingpong --max-size 65536 --ranks 2

Specify --current-root (directory with 01_Baseline etc.), --source-root (original encrypted-mvapich2-2.3), --baseline-source (original unmodified MVAPICH2 source) and --optimization-root if defaults differ. The default optimization directory is a sibling of the default existing installations root (outside that tree); use the same --optimization-root on subsequent commands. Current profile only references existing builds and records available evidence. New profiles apply requested flags to MPI C/C++ and crypto C/C++; Fortran is O3 with compatibility flags. Benchmark applications continue to request O2. AVX512 extensions are selected only when exposed by all CPU flag records. VAES is not forced. The names reflect requested flags, not proof of runtime ISA use.

PASS requires blocking smoke tests and, for new builds, matching logged C/C++ compile flag evidence. FLAG_REVIEW means smoke tests passed but compile evidence is mixed/missing; not accepted by profile benchmark selection. Assembly and runtime dispatch require separate profiling. Existing secure Libsodium broadcast/wait restrictions remain in force. Retry using the same install command; verified entries are skipped and failed attempts archived. Each backend stores logs, manifest, source fingerprints and environment script. Use one profile per benchmark command. For a partial installation, specify --backend with only verified entries. The existing run --all option retains its original test coverage; collective and nonblocking tests remain explicit. No full multi-profile builds have been validated on the target cluster yet; start with one baseline.
