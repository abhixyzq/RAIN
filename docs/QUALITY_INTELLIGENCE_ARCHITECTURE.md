# Quality Intelligence Architecture (`rain.quality`)

**Version:** RAIN v0.12.0  
**Policy:** Zero-Mandatory-Cost Runtime & Local-First Privacy

## 1. Overview

`rain.quality` provides deterministic, streaming-safe quality inspection, defect detection, automated repair planning, regression guarding, bounded self-correction, and optional free-tier cloud metadata review.

## 2. Module Layout

- `src/rain/quality/schemas.py`: Versioned Pydantic v2 schemas (`QualityInspectionRequest`, `QualityInspectionResult`, `QualityMetric`, `QualityDefect`, `QualityEvidence`, `QualityProfile`, `QualityScorecard`, `RequirementAssessment`, `RepairOperation`, `RepairRecommendation`, `RepairPlan`, `RepairResult`, `QualityRegression`, `QualityComparison`, `RefinementIteration`, `UserFeedback`, `FinalQualityReport`).
- `src/rain/quality/quality_profiles.py`: Domain profiles (`product_ad`, `cinematic_montage`, `social_reel`).
- `src/rain/quality/video_quality.py`: Streaming OpenCV frame analysis (`analyze_video_frames_streaming`) and FFmpeg full-reference comparison (`compute_full_reference_ssim_psnr`).
- `src/rain/quality/audio_quality.py`: FFmpeg `ebur128` + `astats` audio inspection (`inspect_audio_quality`).
- `src/rain/quality/inspector.py`: Unified `RainInspector.inspect_output(...)` orchestrating FFprobe container checks, streaming video checks, audio checks, requirement verification, and scorecard computation.
- `src/rain/quality/repair_planner.py`: Deterministic repair planning (`build_repair_plan`) and non-destructive timeline/render execution (`execute_repair_plan`).
- `src/rain/quality/regression_guard.py`: Candidate comparator and regression blocker (`check_quality_regression`, `compare_candidates`).
- `src/rain/quality/refinement_engine.py`: Bounded self-correction loop (`run_bounded_refinement`) and metadata-only AI creative review (`run_ai_metadata_review`).
- `src/rain/quality/quality_cache.py`: Project-isolated SQLite persistence (`QualityHistoryStore`).
