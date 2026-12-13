# RAIN — Model Hub

`rain.ai.model_hub.ModelHub` stores `ModelRecord` metadata in SQLite (`schema_migrations` v1):
- Tracks model ID, family, version, provider, repo/revision, architecture, parameter count, file format (`.gguf`, `.safetensors`, `.onnx`, `ollama_blob`), quantization, estimated RAM, supported hardware/tasks/languages, context length, structured-output & tool-calling flags, license, commercial classification, installation/verification status, SHA-256, and benchmark history.
- `discover_local_models()` scans `models/` for safe formats only (rejecting `.pkl`/pickle).
- `remove_model_reference()` removes registry entries without ever deleting weight files on disk.
