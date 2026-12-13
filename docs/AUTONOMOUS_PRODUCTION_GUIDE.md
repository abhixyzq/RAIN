# Autonomous Production Guide (`rain produce`)

```powershell
# Inspect logical agent roles
.venv\Scripts\rain.exe agent list

# Dry-run workflow DAG
.venv\Scripts\rain.exe produce --project demo --prompt "Create a warm calm ad" --source clip.mp4 --out-dir renders/out --dry-run

# Inspect workflow checkpoint
.venv\Scripts\rain.exe workflow inspect wf_<id>
```
