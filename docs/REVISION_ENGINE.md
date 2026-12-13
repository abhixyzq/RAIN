# RAIN — Prompt-Based Revision Engine

`rain.director.revision_engine.apply_prompt_revision` converts natural-language revision prompts (e.g., `"Make the introduction faster"`, `"Remove the second clip"`, `"Reduce the video duration to 20 seconds"`) into targeted `TimelineEditor` operations while preserving locked tracks and supporting undo/redo.
