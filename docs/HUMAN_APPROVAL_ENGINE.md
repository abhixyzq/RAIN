# Human Approval Engine (`rain.orchestration.approval_manager`)

`ApprovalManager` enforces narrowly scoped approvals for `MODEL_DOWNLOAD`, `SYSTEM_INSTALL`, `EXTERNAL_MEDIA_TRANSFER`, and `DESTRUCTIVE_OPERATION`, and permanently rejects `PAID_SERVICE` approvals (`PermissionError`).
