# Procedural Animation (`rain.motion.procedural_animation`)

`evaluate_safe_expression` parses expressions via Python `ast.parse(..., mode="eval")` against a strict mathematical whitelist (`sin`, `cos`, `tan`, `abs`, `min`, `max`, `sqrt`, `floor`, `t`, `pi`, `seed`). Arbitrary Python calls or `eval`/`exec` are strictly rejected.
