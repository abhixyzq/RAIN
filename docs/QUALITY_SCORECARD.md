# Quality Scorecard (`QUALITY_SCORECARD.md`)

**Version:** RAIN v0.12.0

## Scoring Dimensions

`QualityScorecard` aggregates objective measurements into `[0.0, 100.0]` dimension scores:

- `technical_compliance`: Resolution, frame/stream validity, duration adherence.
- `visual_quality`: Absence of black frames and frozen frames, sharpness/exposure balance.
- `audio_quality`: EBU R128 loudness (`-28.0 <= LUFS <= -8.0`) and true peak (`<= -0.5 dBTP`).
- `editorial_craft`: Timeline/transition continuity and safe-area compliance.
- `ai_creative_alignment`: Requirement satisfaction and metadata review alignment.
- `overall_score`: Weighted composite score.
