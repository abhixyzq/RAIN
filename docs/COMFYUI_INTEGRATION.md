# ComfyUI Integration (`rain.generate.comfyui_adapter`)

- `get_comfyui_status()` probes `127.0.0.1:8188` (`reachable=false`, `status="BLOCKED"` on host).
- `validate_comfyui_workflow` rejects untrusted custom execution nodes (`PythonExec`, `EvalNode`, `ShellCommand`, `CustomScript`).
