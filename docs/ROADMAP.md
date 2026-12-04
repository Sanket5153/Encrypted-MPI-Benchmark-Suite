# Roadmap

Initial candidate: verification, ping-pong, sequential one-way bandwidth (including final acknowledgement), concurrent blocking ping-pong pairs, CSV median comparison.

Pending: windowed/nonblocking bandwidth, bidirectional streaming, secure collectives, matrix multiplication, stencil, FFT, crypto instrumentation, resource and NUMA profiling, graphs, HPL/NAS integration. Audit each API and buffer limit before enabling. MPI_SEC_Waitsome is declared upstream but export not established.

Compare nine configurations, identical compiler flags and message sizes. Verify affinity and transport, use exclusive allocation and randomized test order before publication. Current runner uses fixed order; affinity requested but actual placement not established. Multi-pair throughput counts all exchanged payload bytes; latency is slowest pair's average half round-trip. One-way blocking throughput is not OSU windowed bandwidth. Barriers, acknowledgements and reductions are ordinary MPI control messages. No fabricated results.
