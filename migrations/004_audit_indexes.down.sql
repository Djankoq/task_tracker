BEGIN;
DROP INDEX IF EXISTS task_tracker.project_members_active_user_project_idx;
DROP INDEX IF EXISTS task_tracker.users_role_user_idx;
DROP INDEX IF EXISTS task_tracker.tasks_project_task_idx;
COMMIT;
