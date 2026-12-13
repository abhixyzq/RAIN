# RAIN — Model Benchmarks

`rain.ai.benchmark.run_model_benchmark` evaluates installed local models against a representative dataset:
- **Categories:** English instruction, Hindi understanding, Hinglish understanding, structured JSON validity, and editing-intent extraction.
- **Measurements:** Startup time, latency, tokens/sec, JSON validity rate, pass rate, and host hardware/software snapshot.
- **Honesty Rule:** Models on offline/missing runtimes are explicitly marked `measurement_status = "unverified"`. No benchmark numbers are ever fabricated.
