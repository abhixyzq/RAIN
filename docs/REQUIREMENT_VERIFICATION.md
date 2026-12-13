# Requirement Verification (`REQUIREMENT_VERIFICATION.md`)

**Version:** RAIN v0.12.0

## Objective Requirement Checks

`RainInspector.inspect_output(...)` evaluates `RequirementAssessment` records against `QualityInspectionRequest`:

- **Resolution (`expected_width` x `expected_height`):** Verified via FFprobe video stream dimensions.
- **Duration (`expected_duration_sec +/- duration_tolerance_sec`):** Verified via FFprobe container duration; mismatches raise `DURATION_MISMATCH` (`HIGH`).
- **Audio Presence (`require_audio`):** Verified via FFprobe audio stream check; missing audio raises `MISSING_AUDIO` (`CRITICAL`).
- **Aspect Ratio:** Verified against profile aspect tolerance.
