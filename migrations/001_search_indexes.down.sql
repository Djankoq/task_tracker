BEGIN;
DROP INDEX IF EXISTS task_tracker.tasks_description_trgm_idx;
DROP INDEX IF EXISTS task_tracker.projects_name_trgm_idx;
DROP INDEX IF EXISTS task_tracker.projects_description_trgm_idx;
DROP INDEX IF EXISTS task_tracker.users_login_trgm_idx;
DROP INDEX IF EXISTS task_tracker.users_display_name_trgm_idx;
COMMIT;
