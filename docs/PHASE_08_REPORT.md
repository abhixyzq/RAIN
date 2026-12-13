# RAIN Phase 08 Report — v0.8.0

**Project:** RAIN — Rendering & Artificial Intelligence Network  
**Version:** `0.8.0`  
**Status:** Complete (DSP, Mixing, Mastering & Subtitles Verified; AI TTS/STT/Demucs Approval-Gated)

---

## 1. Executive Summary

Phase 08 implements `rain.audio` and `rain.voice`, delivering deterministic signal analysis, FFmpeg DSP restoration & voice enhancement, spectral-flux beat detection & beat-synchronized editing, procedural sound design, multi-track mixing, envelope-based speech ducking, EBU R128 mastering, Hindi/English SRT/VTT/ASS/JSON subtitles + burn-in, multilingual text normalization, timing-aligned dubbing plans, SQLite `AudioCache`, and `rain audio` / `rain voice` CLI diagnostics.

All **63 automated tests** pass (`63 passed in 62.02s`), and a **22.0-second `1920x1080` beat-synchronized video with mastered audio and burned-in Hindi/English subtitles** was rendered using Intel Quick Sync (`h264_qsv`) with `source_hashes_identical: true` and `$0.00` runtime cost.

## 2. Hardware Revalidation & Model Policy

- **Host:** Windows 11, `13th Gen Intel(R) Core(TM) i5-1335U` (12 logical cores), `15.69 GB` physical RAM (`2.08 GB` available during audit), `Intel(R) Iris(R) Xe Graphics` (no CUDA), `83.7 GB` free disk, FFmpeg `9.0.2-full_build` (all 12 key audio filters verified).
- **Installed Audio/DSP Stack:** `numpy`, `scipy`, `ffmpeg`.
- **Approval-Gated (`BLOCKED`) Models:** `kokoro_82m_onnx`, `indic_parler_tts`, `piper_tts_onnx`, `faster_whisper_small`, `deepfilternet3`, `htdemucs` (not installed; zero weights downloaded without approval), and `groq_whisper_large_v3_turbo` (blocked by `RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false`).
- **Zero-Cost Firewall Verification:** Live cloud test without prior pricing discovery was blocked fail-closed by `ZeroCostFirewall` (`UNKNOWN_PRICING_BLOCKED`), confirming unknown pricing is never assumed free (`$0.00` API charges).

## 3. Observed Audio & Video Demonstration Results (`renders/phase08_demo/`)

- **Audio Restoration (`voice_original.wav` -> `voice_enhanced.wav`):** `1.971s`, integrated loudness normalized `-12.93 LUFS` -> `-16.03 LUFS`.
- **Beat Detection (`music_beat_map.json`):** `0.13s`, `estimated_bpm: 117.6`, `beats_count: 42`, `aligned_cuts: [5.503, 10.983, 16.486]`.
- **Speech Ducking (`audio_ducking_demo.wav`):** `speech_active_ratio: 0.663`, `min_applied_gain_db: -10.0 dB`, `mean_applied_gain_db: -5.46 dB`.
- **Multi-Track Mix (`audio_mix_demo.wav`):** `0.21s` across 3 tracks (`SpeechSignal`, `Music`, `SFX`).
- **EBU R128 Mastering (`mastered_audio.wav`):** `2.039s`, `target_lufs: -14.0`, `measured_lufs: -13.7`, `measured_peak_dbfs: -2.84`, `within_tolerance: true`.
- **22s 1080p Beat-Synced Video (`ad_beat_synced_22s_1080p.mp4`):** `1920x1080`, `22.0s`, `h264`/`aac`, FFprobe status `valid`, pre-sub QSV render `5.594s` (`h264_qsv`, `fallback_used: false`), `5` OTIO clips (`ad_22s.otio`), `source_hashes_identical: true`.
- **Subtitles:** `subtitle_demo.srt` & `subtitle_demo.vtt` (Hindi Devanagari + English).

## 4. Automated Tests

- Command: `.venv\Scripts\pytest.exe`
- Result: **63 passed in 62.02s** (0 failed, 0 skipped).
