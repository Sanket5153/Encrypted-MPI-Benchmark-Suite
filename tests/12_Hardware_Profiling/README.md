# Hardware profiling

Use existing pingpong or bandwidth test, two ranks, normal and secure for each crypto backend. `--max-size` is a single message size, not sweep. `--frequency` defaults to 999 Hz. Results include static disassembly, inherited local MPI perf data, reports, symbol-offset evidence, CPU flags, library SHA256 and HTML. Samples are cycle IP observations with possible skid, not exact instruction counts. Missing symbols or samples are inconclusive. VEX YMM is not automatically AVX2; integer subset is conservative. EVEX vector includes narrower forms; ZMM identifies 512-bit registers. No new MPI APIs or library modifications.

Launcher is recorded with default event inheritance, no rank wrapper. System perf runs without MPI LD_LIBRARY_PATH; only the MPI launcher receives the selected backend environment. Local descendants only. No separate rank attribution. A PASS is successful recording/workload, not proof of crypto samples.
