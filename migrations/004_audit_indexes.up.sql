BEGIN;
CREATE INDEX IF NOT EXISTS tasks_project_task_idx
    ON task_tracker.tasks (project_id, task_id);
CREATE INDEX IF NOT EXISTS users_role_user_idx
    ON task_tracker.users (role, user_id);
CREATE INDEX IF NOT EXISTS project_members_active_user_project_idx
    ON task_tracker.project_members (user_id, project_id) WHERE removed_at IS NULL;
COMMIT;
