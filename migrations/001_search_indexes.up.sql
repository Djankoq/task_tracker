BEGIN;
CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;
-- The title GIN index is already present in 01_schema.sql.
CREATE INDEX IF NOT EXISTS tasks_description_trgm_idx ON task_tracker.tasks USING gin (description public.gin_trgm_ops);
CREATE INDEX IF NOT EXISTS projects_name_trgm_idx ON task_tracker.projects USING gin (name public.gin_trgm_ops);
CREATE INDEX IF NOT EXISTS projects_description_trgm_idx ON task_tracker.projects USING gin (description public.gin_trgm_ops);
CREATE INDEX IF NOT EXISTS users_login_trgm_idx ON task_tracker.users USING gin (login public.gin_trgm_ops);
CREATE INDEX IF NOT EXISTS users_display_name_trgm_idx ON task_tracker.users USING gin (display_name public.gin_trgm_ops);
COMMIT;
