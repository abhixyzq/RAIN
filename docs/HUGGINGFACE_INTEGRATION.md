# RAIN — Hugging Face Integration

`rain.ai.huggingface.HuggingFaceClient` uses `huggingface_hub` (Apache-2.0):
- Uses `token=False` by default for anonymous public repository access; never logs tokens.
- Restricts downloads to safe tensor/weight formats (`.gguf`, `.safetensors`, `.onnx`) and never executes `trust_remote_code`.
- `plan_download()` verifies disk space (with 2 GB headroom) before returning a `DownloadPlan`.
- `download_model()` requires `approved=True` and `RAIN_ALLOW_EXTERNAL_SERVICES=true`.
