# RAIN Audio Architecture (`rain.audio`) — v0.8.0

`rain.audio` implements deterministic, zero-mandatory-cost audio signal analysis, restoration, beat detection, procedural sound design, multi-track mixing, envelope-based speech ducking, EBU R128 mastering, and project-isolated SQLite caching.

- **Verified Backends:** FFmpeg 9.0.2 audio DSP (`loudnorm`, `afftdn`, `acompressor`, `alimiter`, `sidechaincompress`, `amix`, `subtitles`), SciPy/NumPy spectral-flux beat detection, and mathematical procedural SFX synthesis.
- **Approval-Gated AI Backends:** `deepfilternet3` (AI speech denoiser) and `htdemucs` (4-stem source separation) are registered in `AudioModelRegistry` and marked `BLOCKED` awaiting user approval.
