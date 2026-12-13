# Multilingual Narration (`rain.voice.pronunciation`, `rain.voice.narration_compiler`)

- `normalize_multilingual_text` normalizes currency (`₹` -> `rupees`, `$` -> `dollars`), abbreviations (`AI`, `FPS`, `4K`, `1080p`), and custom pronunciation overrides while preserving Devanagari Unicode and brand names.
- `compile_narration_segments` converts `ScriptDocument` scenes into timed `NarrationSegment`s with speaking duration estimates.
