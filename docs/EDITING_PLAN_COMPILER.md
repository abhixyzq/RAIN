# RAIN — Editing Plan Compiler

`rain.director.plan_compiler` classifies every `EditingInstruction` (`EXECUTABLE`, `UNSUPPORTED`, `MISSING_ASSET`, `INVALID_PARAMETERS`, etc.), separates the complete creative plan from the executable production plan, and compiles valid operations into transactional `TimelineEditor` calls.
