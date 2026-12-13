# Generation Job Engine & Cache (`rain.generate.generation_jobs`)

`GenerationJobManager` manages job states (`PENDING`, `VALIDATING`, `RUNNING`, `COMPLETED`, `CANCELLED`, `FAILED`, `QUOTA_BLOCKED`, `HARDWARE_BLOCKED`, `LICENSE_BLOCKED`) with `max_attempts <= 5`. `GenerationCache` isolates entries per `project_id`.
