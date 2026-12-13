# RAIN — Analysis Job Engine

`rain.vision.jobs.AnalysisJobEngine` manages `pending`, `running`, `completed`, `partial`, `failed`, `cancelled`, `awaiting_authorization`, and `quota_blocked` jobs per project, checking available RAM and disk space before execution and supporting `threading.Event` cancellation.
