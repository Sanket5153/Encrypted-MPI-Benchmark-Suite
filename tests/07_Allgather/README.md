# 07 Allgather

Experimental. MPI_COMM_WORLD only (OpenSSL uses world size), separate equal-sized contiguous byte buffers, no MPI_IN_PLACE, ranks 2/4/8, 64 KiB per rank cap. Libsodium upstream Allgather uses unsigned long long count unlike its unsafe Broadcast. All nine configurations eligible subject to correctness. Verify every selected rank/size before timing. Validate every source block, send buffer and outer guards, changed payload before/after timing. Time max rank elapsed / iterations; logical remote delivered MB/s = p*(p-1)*n*iterations/elapsed/1e6. No claim of physical link bandwidth or general security. No MPI rebuild. Explicit test only.

```bash
bash embs.sh verify --test allgather --ranks 2,4,8 --max-size 64
bash embs.sh run --test allgather --ranks 2,4,8 --max-size 65536 --warmup 1000 --iterations 1000 --repetitions 5
```
