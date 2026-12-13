"""Typed Audio Effect Compiler (Safe FFmpeg Audio Filters, No Arbitrary Filtergraphs)."""

from __future__ import annotations

from rain.audio.schemas import AudioAutomation, AudioEffect


def compile_audio_effect_filter(effect: AudioEffect, *, clip_duration_sec: float = 0.0) -> str | None:
    """Compile a single validated AudioEffect into an FFmpeg audio filter string."""
    if not effect.enabled:
        return None
    et = effect.effect_type
    p = effect.parameters
    if et in {"gain", "volume"}:
        if "db" in p:
            return f"volume={float(p['db']):.2f}dB"
        return f"volume={float(p.get('level', 1.0)):.3f}"
    if et == "fade_in":
        return f"afade=t=in:st=0:d={float(p.get('duration', 0.5)):.3f}"
    if et == "fade_out":
        d = float(p.get("duration", 0.5))
        st = max(0.0, clip_duration_sec - d)
        return f"afade=t=out:st={st:.3f}:d={d:.3f}"
    if et == "highpass":
        return f"highpass=f={int(p.get('freq_hz', 80))}"
    if et == "lowpass":
        return f"lowpass=f={int(p.get('freq_hz', 12000))}"
    if et == "eq":
        return f"equalizer=f={int(p.get('freq_hz', 1000))}:t=q:w={float(p.get('q', 1.0)):.2f}:g={float(p.get('gain_db', 0.0)):.2f}"
    if et == "compressor":
        return f"acompressor=threshold={float(p.get('threshold_db', -20.0)):.1f}dB:ratio={float(p.get('ratio', 3.0)):.1f}:attack=10:release=120"
    if et == "limiter":
        return f"alimiter=limit={float(p.get('limit_linear', 0.95)):.3f}"
    if et == "denoise":
        return f"afftdn=nr={float(p.get('nr_db', 12.0)):.1f}:nf=-35"
    if et == "deess":
        return "equalizer=f=6500:t=q:w=2.0:g=-4.5"
    if et == "pan":
        pos = max(-1.0, min(1.0, float(p.get("pan", 0.0))))
        return f"stereotools=balance_out={pos:.3f}"
    if et == "reverb":
        wet = max(0.05, min(0.8, float(p.get("wet", 0.25))))
        return f"aecho=0.8:0.7:45:{wet:.2f}"
    if et == "delay":
        ms = max(10, min(1000, int(p.get("delay_ms", 180))))
        return f"aecho=0.8:0.6:{ms}:0.35"
    if et == "loudnorm":
        return f"loudnorm=I={float(p.get('target_lufs', -16.0)):.1f}:TP=-1.5:LRA=9"
    if et == "time_stretch":
        spd = max(0.5, min(2.0, float(p.get("speed", 1.0))))
        return f"atempo={spd:.4f}"
    if et == "pitch_shift":
        semis = max(-12.0, min(12.0, float(p.get("semitones", 0.0))))
        ratio = 2.0 ** (semis / 12.0)
        return f"asetrate=48000*{ratio:.5f},aresample=48000,atempo={1.0 / ratio:.5f}"
    return None


def compile_volume_automation_expr(auto: AudioAutomation) -> str | None:
    """Compile piecewise linear/step volume automation into an FFmpeg `volume` expression."""
    if auto.parameter != "volume" or not auto.times_sec or len(auto.times_sec) != len(auto.values):
        return None
    pts = sorted(zip(auto.times_sec, auto.values), key=lambda x: x[0])
    expr = f"{pts[-1][1]:.3f}"
    for i in range(len(pts) - 2, -1, -1):
        t0, v0 = pts[i]
        t1, v1 = pts[i + 1]
        if auto.interpolation == "step" or abs(t1 - t0) < 1e-4:
            seg = f"{v0:.3f}"
        else:
            seg = f"({v0:.3f}+({v1 - v0:.3f})*(t-{t0:.3f})/{t1 - t0:.3f})"
        expr = f"if(between(t,{t0:.3f},{t1:.3f}),{seg},{expr})"
    return f"volume='{expr}':eval=frame"
