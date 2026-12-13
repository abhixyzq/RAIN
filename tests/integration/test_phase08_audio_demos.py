"""Integration tests for Phase 08 Audio Analysis, Restoration, Beats, Ducking, Mixing, Mastering & Subtitles."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from rain.audio.audio_analysis import analyze_audio_signal
from rain.audio.audio_ducking import apply_speech_ducking
from rain.audio.audio_mastering import MASTERING_PRESETS, master_audio
from rain.audio.audio_mixing import render_audio_mix
from rain.audio.audio_restore import enhance_and_restore_audio
from rain.audio.beat_detection import analyze_music_beats, snap_cut_times_to_beats
from rain.audio.schemas import AudioAutomation, AudioClip, AudioEffect, AudioMixPlan, AudioTrack
from rain.audio.sound_design import _write_wav, synthesize_procedural_sfx
from rain.media.assets import compute_full_sha256
from rain.media.ffmpeg import FfmpegRunner
from rain.media.scanner import inspect_media_file
from rain.voice.schemas import SubtitleSegment
from rain.voice.subtitle_engine import burn_subtitles_ffmpeg, export_subtitles


def test_phase08_real_dsp_mixing_ducking_mastering_and_subtitles(tmp_path: Path) -> None:
    sr = 48000
    # 1. Synthetic noisy speech-like WAV (silence 0..0.5s, active 0.5..2.5s, silence 2.5..3.0s)
    t = np.linspace(0.0, 3.0, sr * 3, endpoint=False)
    rng = np.random.default_rng(1)
    voice = rng.normal(0.0, 0.002, len(t))
    active = (t >= 0.5) & (t <= 2.5)
    voice[active] += 0.35 * np.sin(2 * np.pi * 220 * t[active])
    voice_wav = _write_wav(tmp_path / "voice_orig.wav", voice, sample_rate=sr)

    # 2. Rhythmic 120 BPM beat track (4.0s -> impulses every 0.5s)
    tb = np.linspace(0.0, 4.0, sr * 4, endpoint=False)
    music = 0.12 * np.sin(2 * np.pi * 110 * tb)
    for bt in np.arange(0.5, 4.0, 0.5):
        idx = int(bt * sr)
        env = np.exp(-30.0 * np.arange(0, 4800) / sr)
        music[idx : idx + 4800] += 0.65 * np.sin(2 * np.pi * 90 * np.arange(4800) / sr) * env
    music_wav = _write_wav(tmp_path / "music_120bpm.wav", music, sample_rate=sr)

    hashes = {p: compute_full_sha256(p) for p in (voice_wav, music_wav)}
    runner = FfmpegRunner()

    # Analysis & Restoration
    sig = analyze_audio_signal(voice_wav, runner=runner)
    assert sig.duration_seconds > 2.8 and len(sig.silence_intervals) >= 1
    rest = enhance_and_restore_audio(voice_wav, tmp_path / "voice_enhanced.wav", runner=runner)
    assert Path(rest.output_path).is_file() and rest.after.integrated_lufs is not None

    # Beat Detection & Sync
    ma = analyze_music_beats(music_wav, runner=runner)
    assert len(ma.beats) >= 5
    assert ma.estimated_bpm is not None and 105.0 <= ma.estimated_bpm <= 135.0
    snapped = snap_cut_times_to_beats([1.05, 2.04], ma.beats)
    assert len(snapped) == 2

    # Procedural SFX & Ducking
    whoosh = synthesize_procedural_sfx("whoosh", tmp_path / "whoosh.wav", duration_sec=0.8)
    duck = apply_speech_ducking(music_wav, voice_wav, tmp_path / "ducked.wav", duck_db=-12.0, runner=runner)
    assert duck["min_applied_gain_db"] <= -8.0

    # Multi-track Mix + Mastering
    plan = AudioMixPlan(
        project_id="p08",
        tracks=[
            AudioTrack(
                name="Voice",
                role="narration",
                clips=[AudioClip(asset_path=str(rest.output_path), timeline_start_sec=0.0, duration_sec=3.0)],
            ),
            AudioTrack(
                name="Music",
                role="music",
                gain_db=-6.0,
                clips=[
                    AudioClip(
                        asset_path=str(music_wav),
                        timeline_start_sec=0.0,
                        duration_sec=4.0,
                        automation=[AudioAutomation(parameter="volume", times_sec=[0.0, 3.5], values=[1.0, 0.3])],
                    )
                ],
            ),
            AudioTrack(
                name="SFX",
                role="sfx",
                clips=[AudioClip(asset_path=str(whoosh), timeline_start_sec=1.0, duration_sec=0.8, effects=[AudioEffect(effect_type="fade_out", parameters={"duration": 0.2})])],
            ),
        ],
    )
    mixed = render_audio_mix(plan, tmp_path / "mixed.wav", runner=runner)
    mast = master_audio(mixed, tmp_path / "mastered.wav", profile=MASTERING_PRESETS["streaming_web"], runner=runner)
    assert mast.within_tolerance is True

    # Subtitle Burn-In on a short synthetic video
    vid = tmp_path / "v.mp4"
    runner.run_ffmpeg(
        ["-y", "-f", "lavfi", "-i", "color=c=0x203040:size=640x360:rate=15:duration=2.0", "-c:v", "libx264", str(vid)],
        output_path=vid,
        timeout=30.0,
    )
    srt = export_subtitles([SubtitleSegment(index=1, start_sec=0.1, end_sec=1.8, text="RAIN नमस्ते Audio")], tmp_path / "sub.srt", fmt="srt")
    burned = burn_subtitles_ffmpeg(vid, srt, tmp_path / "sub_burned.mp4", runner=runner)
    assert inspect_media_file(burned, runner=runner).status == "valid"

    for p, h in hashes.items():
        assert compute_full_sha256(p) == h
