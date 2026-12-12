BEGIN;
-- Existing (project_id, due_at) index covers reports scoped to a project.
CREATE INDEX IF NOT EXISTS tasks_report_due_idx
    ON task_tracker.tasks (due_at) INCLUDE (priority, status);
COMMIT;
