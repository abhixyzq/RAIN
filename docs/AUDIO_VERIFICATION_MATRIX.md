# Phase 08 Audio & Voice Verification Matrix

| Capability | Module / Backend | Status | Observed Evidence / Notes |
| :--- | :--- | :--- | :--- |
| Audio Signal Analysis (Peak/RMS/LUFS/Silence) | `rain.audio.audio_analysis` | **VERIFIED** | `voice_original.wav` (`-12.93 LUFS`), `ebur128` + FFT verified. |
| Audio Restoration & Voice Enhancement | `rain.audio.audio_restore` | **VERIFIED** | `voice_enhanced.wav` (`-12.93 -> -16.03 LUFS`, `1.971s`). |
| Beat Detection & Cut Synchronization | `rain.audio.beat_detection` | **VERIFIED** | `music_beat_map.json` (`117.6 BPM`, `42` beats, `0.13s`); 3 cuts aligned. |
| Procedural SFX Synthesis | `rain.audio.sound_design` | **VERIFIED** | `sfx_whoosh.wav` generated mathematically (not generative AI). |
| Multi-Track Audio Mixing & Automation | `rain.audio.audio_mixing` | **VERIFIED** | `audio_mix_demo.wav` (`0.21s`, 3 tracks + limiter). |
| Envelope-Based Speech Ducking | `rain.audio.audio_ducking` | **VERIFIED** | `audio_ducking_demo.wav` (`min_applied_gain_db=-10.0`, `mean=-5.46`). |
| EBU R128 Audio Mastering & Verification | `rain.audio.audio_mastering` | **VERIFIED** | `mastered_audio.wav` (`-13.7 LUFS`, `-2.84 dBFS`, `within_tolerance=True`). |
| Subtitles (SRT/VTT/ASS/JSON) & Burn-In | `rain.voice.subtitle_engine` | **VERIFIED** | Hindi+English SRT/VTT exported & burned into `ad_beat_synced_22s_1080p.mp4`. |
| Multilingual Text Normalization & Voice Director | `rain.voice.pronunciation`, `voice_director` | **VERIFIED** | Devanagari + `₹` + abbreviations + overrides unit-tested. |
| Project-Isolated Audio SQLite Cache | `rain.audio.audio_cache` | **VERIFIED** | Project & SHA-256 invalidation unit-tested. |
| AI Speech Synthesis (Kokoro / Indic Parler / Piper) | `rain.voice.tts_provider` | **BLOCKED** | Packages & weights not installed (requires user approval). |
| AI Speech Recognition (Faster-Whisper / Groq STT) | `rain.voice.speech_provider` | **BLOCKED** | `faster_whisper` not installed; Groq STT blocked by upload privacy policy. |
| AI Source Separation (`htdemucs`) & `DeepFilterNet3` | `rain.audio.audio_registry` | **BLOCKED** | Packages & weights not installed (requires user approval). |
| Visual Lip-Sync | `rain.voice.dubbing_engine` | **UNVERIFIED** | Timing alignment only (`lip_sync_visual_enabled=False`). |
