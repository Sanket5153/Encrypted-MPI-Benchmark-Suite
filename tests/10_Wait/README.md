# 10 Wait

Restricted secure receive completion: one Irecv and Isend, secure Wait on receive only, ordinary Wait on send; receive posting order preserved. Actual status, guard and payload checks; 501 checked small-message exchanges cross the upstream slot wrap. Two ranks, max 64 KiB. Secure Libsodium conservatively blocked because upstream uses unsigned long* rather than unsigned long long* for decrypted length (same width on x86_64 but incompatible types). No general MPI_Wait semantics or security claim. No MPI library rebuild. Target runtime not yet verified.

```bash
bash embs.sh verify --test wait --ranks 2 --max-size 64
bash embs.sh run --test wait --ranks 2 --max-size 65536 --warmup 1000 --iterations 1000 --repetitions 5
```
