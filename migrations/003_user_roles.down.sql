BEGIN;
ALTER TABLE task_tracker.users ADD COLUMN is_admin boolean NOT NULL DEFAULT false;
UPDATE task_tracker.users SET is_admin = true WHERE role = 'admin';
ALTER TABLE task_tracker.users DROP COLUMN role;
COMMIT;
