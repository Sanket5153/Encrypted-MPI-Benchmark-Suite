# Research limitations

Legacy MPI and crypto dependencies may be vulnerable. Hard-coded keys, fixed buffers and incomplete authentication error propagation in upstream code make it unsuitable for production security. Use synthetic data only. Blocking contiguous byte buffers capped at 1 MiB provisionally. BoringSSL AES-GCM-SIV differs from AES-GCM; Crypto++ wrapper uses shorter tag. Do not attribute all differences to library performance. Keep internal paths, network details and logs out of public commits.
Experimental nonblocking: upstream per-rank static arrays have 500 slots of 2,100,000 bytes each and wrap at 499. One send and receive completed in posting order, real statuses, 64 KiB cap, guard/payload checks; not proof of memory safety or authentication correctness. Do not increase window or size. Local installed source equivalence not verified.

Broadcast: fixed root zero due to upstream OpenSSL hardcoding; secure Libsodium blocked in runner because int* is passed to unsigned long long* output (confirmed in local source by operator). Do not override. 64 KiB cap, ranks 2/4/8; payload/guard checks cannot prove general memory safety.
