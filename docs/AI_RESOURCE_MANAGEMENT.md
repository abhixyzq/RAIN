# RAIN — AI Resource Management

`rain.ai.resource_manager.AIResourceManager` prevents OOM and system freezes on constrained hardware (such as 16 GB shared-RAM laptops where free RAM may be ~2.6–4.0 GB):
- Measures live `available_ram_gb` and reserves `0.75 GB` OS headroom (`safe_model_ram_budget_gb`).
- Computes `cpu_thread_budget`, `recommended_max_context`, and `max_concurrent_models` (`1` on `cpu_only`/`integrated_gpu`).
- Enforces bounded concurrency (`threading.Semaphore`) and LRU model eviction (`mark_loaded`).
- **Recommended Model for Current Host:** `Qwen2.5-3B-Instruct` (`Q4_K_M` GGUF, ~1.9 GB disk, ~3.5 GB RAM, Apache-2.0, strong English/Hindi & JSON support) when >= 4 GB RAM is free, or `Qwen2.5-1.5B-Instruct` (`Q4_K_M`, ~1.1 GB disk, ~2.0 GB RAM) under tighter memory pressure.
