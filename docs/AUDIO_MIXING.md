# Multi-Track Audio Mixing (`rain.audio.audio_mixing`)

`render_audio_mix(AudioMixPlan, output_path)` mixes `dialogue`, `narration`, `music`, `sfx`, and `ambient` tracks with track/clip gain, mute/solo, `adelay` placement, volume automation, and `alimiter=limit=0.96` clipping protection (`audio_mix_demo.wav` in `0.21s`).
