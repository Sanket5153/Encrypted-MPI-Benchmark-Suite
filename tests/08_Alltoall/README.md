# 08 Alltoall

Equal contiguous MPI_BYTE blocks per destination; MPI_COMM_WORLD only; no in-place; 2/4/8 ranks, 64 KiB per destination. Source and destination-specific changing patterns, send integrity and outer guards, preflight all sizes/ranks. Logical remote delivered throughput p*(p-1)*n/time, excludes self, not link bandwidth. All nine eligible subject to verification. Upstream Libsodium length type correct here; OpenSSL uses world size. Static send/receive ciphertext arrays each 268435456+4000 bytes; maximum selected requirement 8*(65536+28)=524512 bytes per array. No general security or memory safety claim. No MPI rebuild. Target runtime untested.

```bash
bash embs.sh verify --test alltoall --ranks 2,4,8 --max-size 64
bash embs.sh run --test alltoall --ranks 2,4,8 --max-size 65536 --warmup 1000 --iterations 1000 --repetitions 5
```
