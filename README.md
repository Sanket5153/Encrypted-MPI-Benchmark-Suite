# Encrypted MPI Benchmark Suite (EMBS)

Research tooling for comparing ordinary MVAPICH2 2.3 with experimental encrypted MPI backends (BoringSSL, OpenSSL, Libsodium and Crypto++).

Development status: initial implementation; target-system validation pending.

Upstream experimental MPI implementation: [Encrypted-MPI-Communication](https://github.com/abu-naser/Encrypted-MPI-Communication). Standard MPI calls are not automatically encrypted. This repository does not distribute upstream MPI or crypto binaries, and is not a production security product.
