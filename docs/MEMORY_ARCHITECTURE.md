# RAIN — Memory Architecture

`rain.ai.memory.ProjectMemoryStore` stores structured, project-isolated knowledge in SQLite:
- **Strict Project Isolation:** All queries, searches, updates, exports, and deletes are scoped by `project_id`.
- **Categories:** `project_knowledge`, `creative_preference`, `editing_decision`, `workflow_record`, `model_performance`, `user_feedback`, `skill_execution`.
- **Privacy & Secret Guards:** Rejects entries matching credential/API-key patterns (`_assert_no_secrets`).
- **Scope Note:** Memory retrieval is structured context retrieval, **not** model retraining or weight fine-tuning.
