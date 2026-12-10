# 09 Alltoallv

Explicit bounded benchmark; MPI_COMM_WORLD; contiguous MPI_BYTE; positive counts only, no in-place. n is maximum per-destination plaintext count; count(src,dst)=1+floor((n-1)*((dst-src+p)%p)/(p-1)). At n=1 all counts are 1; at p=2 there is one remote destination (n bytes); at p=4/8 remote counts vary. Each rank has the same total volume; this is variable per peer, not rank-level load imbalance. 16-byte gaps between blocks, outer guards, source/destination payload patterns, independent normal MPI count exchange outside timing. Logical MB/s uses summed actual remote bytes excluding self, not p*(p-1)*n; not directly comparable to uniform n Alltoall. No zero-count, derived type or arbitrary displacement coverage. Upstream ciphertext buffers each 268435456+4000 bytes, metadata arrays each 50000 ints; 8*(65536+28) upper bound per ciphertext buffer. Local source equivalence and runtime not yet verified. No MPI rebuild.

```bash
bash embs.sh verify --test alltoallv --ranks 2,4,8 --max-size 64
bash embs.sh run --test alltoallv --ranks 2,4,8 --max-size 65536 --warmup 1000 --iterations 1000 --repetitions 5
```
