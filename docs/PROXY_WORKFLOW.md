# RAIN — Proxy Workflow

`rain.media.proxy` generates lightweight preview proxies while keeping original source media untouched for final rendering:
- **Profiles:** `360p` (max height 360), `540p` (max height 540), `720p` (max height 720).
- **Preservation:** Maintains aspect ratio (`scale=-2:min(ih\,H)`), frame timing, and audio sync (`aac 128k`).
- **Cache Validation:** Stores a `.meta.json` sidecar containing the source `fast_fingerprint` and profile; subsequent calls hit cache if unchanged.
