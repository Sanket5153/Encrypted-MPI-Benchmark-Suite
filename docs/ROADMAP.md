# Roadmap

Completed experimental records: 00 correctness, 01 ping-pong, 02 sequential bandwidth, 03 multipair, 03.1 extended scaling.

## Active pending sequence

1. 05 — Nonblocking and bidirectional communication (merged former 04).
2. 06 — Broadcast.
3. 07 — Allgather.
4. 08 — Alltoall.
5. 09 — Matrix multiplication.
6. 10 — Stencil.
7. 12 — Large-message safety and performance.

Retain numbering for traceability. NUMA/affinity (03.2) and FFT (11) are deferred optional research, not active benchmark modules. NUMA remains relevant to previously observed scaling anomalies. Do not interpret deferral as disproving a bottleneck.

Audit each secure API and buffer limit before enabling. MPI_SEC_Waitsome export not established. Large-message tests require buffer safety remediation first. Compare nine configurations under identical settings, verify affinity and transport, use exclusive allocation and randomized test order before publication. Current runner uses fixed order; actual placement not established. Multi-pair throughput counts all exchanged payload bytes; latency is slowest pair average half RTT. One-way blocking throughput is not OSU windowed bandwidth. Ordinary MPI control messages remain unencrypted. No fabricated results.
