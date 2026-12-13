# RAIN — Security Policy

1. **Source Media Immutability:** Original media files are opened read-only. RAIN never overwrites, renames, or deletes user source footage.
2. **Path Traversal Prevention:** All workspace, project, cache, and output paths are canonicalized (`Path.resolve()`) and verified to remain inside approved root directories.
3. **Subprocess Safety:** External tools (`ffmpeg`, `ffprobe`, `git`, etc.) are invoked exclusively via argument lists (`shell=False`) with validated, typed parameters.
4. **Untrusted Metadata:** Container tags, EXIF fields, subtitle text, and external `.otio`/`.xml` files are treated strictly as untrusted data and sanitized before logging or rendering.
5. **Credential Protection:** Secrets are never hardcoded or committed. `.env` is gitignored; `.env.example` holds non-sensitive defaults only.
6. **Model & Supply-Chain Safety:** Heavy models are never auto-downloaded. Untrusted executable serialization formats (e.g., arbitrary pickle weights) are rejected by default in favor of `safetensors`, `onnx`, or `gguf`.
7. **Local-First Privacy:** External network calls are disabled by default (`RAIN_ALLOW_EXTERNAL_SERVICES=false`).
