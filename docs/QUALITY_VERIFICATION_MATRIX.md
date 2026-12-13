# Quality Verification Matrix (`QUALITY_VERIFICATION_MATRIX.md`)

**Version:** RAIN v0.12.0

| Capability | Status | Verification Evidence |
| :--- | :--- | :--- |
| Deterministic Streaming Video Inspection (`black_frame`, `frozen_frames`, sharpness, clipping) | `VERIFIED` | `tests/unit/test_phase12_quality_unit.py` + `renders/phase12_demo/` |
| Deterministic Audio Inspection (`ebur128` LUFS, true peak, missing audio) | `VERIFIED` | `tests/unit/test_phase12_quality_unit.py` + `renders/phase12_demo/` |
| Full-Reference SSIM & PSNR (`FFmpeg ssim/psnr`) | `VERIFIED` | `rain quality doctor`, `test_phase12_quality_unit.py`, `SSIM=1.0, PSNR=100.0` self-ref |
| Automated Non-Destructive Repair (`fix_export_resolution`, `normalize_audio_loudness`, `clamp_text_to_safe_area`) | `VERIFIED` | `test_phase12_automatic_repair_fixes_resolution_and_audio_loudness` + Demo A (`85.42 -> 100.0`) |
| Quality Regression Guard (`check_quality_regression`, `compare_candidates`) | `VERIFIED` | Unit test + Demo A reverse regression guard (`regressed: true`, 3 reasons) |
| Bounded Self-Correction Loop (`run_bounded_refinement`) | `VERIFIED` | Unit + Integration + Demo A (`1 iteration`, accepted) |
| Metadata-Only AI Creative Review (`AI_TEXT_REVIEW`) | `VERIFIED` | Live `groq/allam-2-7b` (`1191` prompt / `158` completion tokens, `$0.00`) |
| Multimodal Cloud Visual Review (`MULTIMODAL_CLOUD_VISUAL_REVIEW`) | `BLOCKED` | Blocked by `RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false` (`rain quality doctor`) |
| Project-Isolated SQLite Quality & Feedback Store (`QualityHistoryStore`) | `VERIFIED` | Unit test + `renders/phase12_demo/quality_history.db` |
