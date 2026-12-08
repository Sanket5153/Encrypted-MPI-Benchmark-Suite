# 06 Broadcast

Experimental root-zero MPI_Bcast/MPI_SEC_Bcast, ranks 2/4/8, 1 B–64 KiB cap. All sizes and ranks verified before timing, changed payload and guards checked. Secure Libsodium explicitly BLOCKED (known incompatible decryption length pointer). Eight eligible configurations, no MPI rebuild. Nonzero campaign exit with blocked configuration is intentional; inspect summary.csv. Logical delivered MB/s = (ranks-1)*bytes*iterations/max_elapsed/1e6, not physical bandwidth. No --all inclusion. Target runtime validation pending.

```bash
bash embs.sh verify --test broadcast --ranks 2 --max-size 64
bash embs.sh run --test broadcast --ranks 2 --max-size 4096 --warmup 1000 --iterations 100 --repetitions 3
```
