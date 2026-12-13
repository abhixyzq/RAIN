# RAIN — Testing Strategy

## 1. Testing Layers
- **Unit Tests (`tests/unit/`):** Fast, deterministic, offline tests covering configuration validation, path-traversal guards, structured logging, hardware profile classification, capability registry logic, and dependency probing (using mocks only for simulated hardware profiles, never faking host diagnostic runs).
- **Integration Tests (Phase 02+):** Real `ffprobe`/`ffmpeg` execution against synthetic test clips generated in `tmp/`.
- **CLI Smoke Tests:** Direct execution of `rain doctor` and `rain doctor --json` against the actual host environment.

## 2. Verification Rules
- All tests must pass via `pytest` in `.venv` after the final edit.
- No skipped or relaxed assertions to hide failures.
- Actual command outputs and counts must be recorded in `docs/PHASE_01_REPORT.md`.
