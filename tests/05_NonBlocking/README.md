# 05 Nonblocking

Experimental EMBS implementation. Two ranks, one outstanding receive and send, real status array, Waitall, checked payload and guard bytes. Small-message correctness crosses 499-slot wrap. 64 KiB cap. Reports full concurrent exchange time and total bidirectional payload MB/s. No overlap or windowed-bandwidth claim. Run verify before timing. Target MPI runtime validation is pending. No MPI rebuild. Explicit test only; --all unchanged.
