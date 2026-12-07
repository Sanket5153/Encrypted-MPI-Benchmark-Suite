# Shared benchmark implementation

The existing validated blocking communication kernel remains in [src/embs.c](../src/embs.c), shared by correctness, ping-pong, bandwidth and both scalability experiments. This directory is reserved for reusable helpers; no duplicate implementations are introduced.
