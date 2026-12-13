"""CLI commands for `rain audio` and `rain voice` (Phase 08)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from rain.audio.audio_analysis import analyze_audio_signal
from rain.audio.audio_mastering import MASTERING_PRESETS, master_audio
from rain.audio.audio_registry import AudioModelRegistry
from rain.audio.audio_restore import enhance_and_restore_audio
from rain.audio.beat_detection import analyze_music_beats
from rain.core.config import RainSettings
from rain.voice.voice_director import parse_voice_direction
from rain.voice.voice_registry import VoiceRegistry


def register_audio_and_voice_subcommands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    pa = subparsers.add_parser("audio", help="Audio analysis, restoration, beats, mixing, and mastering")
    asub = pa.add_subparsers(dest="audio_cmd", required=True)
    asub.add_parser("doctor", help="Show verified vs blocked audio DSP and AI models")
    aa = asub.add_parser("analyze", help="Measure peak, RMS, LUFS, noise floor, and silences")
    aa.add_argument("asset", help="Audio or video file path")
    ab = asub.add_parser("beats", help="Detect musical onsets, beats, and BPM")
    ab.add_argument("asset", help="Audio file path")
    ae = asub.add_parser("enhance", help="Apply non-destructive voice restoration & enhancement")
    ae.add_argument("asset", help="Input audio file")
    ae.add_argument("--output", required=True, help="Output WAV path")
    am = asub.add_parser("master", help="Master audio to LUFS/true-peak target")
    am.add_argument("asset", help="Input audio file")
    am.add_argument("--output", required=True, help="Output mastered WAV path")
    am.add_argument("--profile", default="streaming_web", choices=list(MASTERING_PRESETS))

    pv = subparsers.add_parser("voice", help="Voice profiles, TTS/STT registry, and voice direction")
    vsub = pv.add_subparsers(dest="voice_cmd", required=True)
    vsub.add_parser("doctor", help="Show TTS/STT model & privacy status")
    vm = vsub.add_parser("models", help="Voice/STT model commands")
    vmsub = vm.add_subparsers(dest="vmodels_cmd", required=True)
    vmsub.add_parser("list", help="List TTS and STT models")
    vv = vsub.add_parser("voices", help="Voice profile commands")
    vvsub = vv.add_subparsers(dest="vvoices_cmd", required=True)
    vvsub.add_parser("list", help="List voice profiles")
    vd = vsub.add_parser("direct", help="Parse a creative prompt into a VoiceDirectionSpec")
    vd.add_argument("prompt", help="Voice direction instruction")


def handle_audio_command(args: argparse.Namespace, settings: RainSettings) -> int:
    reg = AudioModelRegistry(models_root=settings.workspace_root / "models" / "audio")
    if args.audio_cmd == "doctor":
        models = reg.list_models()
        print(
            json.dumps(
                {
                    "verified": [m.model_id for m in models if m.status == "VERIFIED"],
                    "blocked": [{"model_id": m.model_id, "reason": m.status_reason} for m in models if m.status != "VERIFIED"],
                },
                indent=2,
            )
        )
        return 0
    if args.audio_cmd == "analyze":
        print(analyze_audio_signal(args.asset).model_dump_json(indent=2))
        return 0
    if args.audio_cmd == "beats":
        print(analyze_music_beats(args.asset).model_dump_json(indent=2))
        return 0
    if args.audio_cmd == "enhance":
        print(enhance_and_restore_audio(args.asset, args.output).model_dump_json(indent=2))
        return 0
    if args.audio_cmd == "master":
        print(master_audio(args.asset, args.output, profile=MASTERING_PRESETS[args.profile]).model_dump_json(indent=2))
        return 0
    return 1


def handle_voice_command(args: argparse.Namespace, settings: RainSettings) -> int:
    vreg = VoiceRegistry(models_root=settings.workspace_root / "models" / "voice", settings=settings)
    if args.voice_cmd == "doctor":
        models = vreg.list_models()
        print(
            json.dumps(
                {
                    "external_media_upload_allowed": settings.allow_external_media_upload,
                    "tts_available": any(m.task == "tts" and m.status == "VERIFIED" for m in models),
                    "stt_available": any(m.task == "stt" and m.status == "VERIFIED" for m in models),
                    "models": [{"model_id": m.model_id, "task": m.task, "status": m.status, "reason": m.status_reason} for m in models],
                },
                indent=2,
            )
        )
        return 0
    if args.voice_cmd == "models" and args.vmodels_cmd == "list":
        print(json.dumps([m.model_dump() for m in vreg.list_models()], indent=2))
        return 0
    if args.voice_cmd == "voices" and args.vvoices_cmd == "list":
        print(json.dumps([v.model_dump() for v in vreg.list_voices()], indent=2))
        return 0
    if args.voice_cmd == "direct":
        print(parse_voice_direction(args.prompt).model_dump_json(indent=2))
        return 0
    return 1
