BEGIN;
ALTER TABLE task_tracker.users ADD COLUMN role text NOT NULL DEFAULT 'user';

UPDATE task_tracker.users AS account
SET role = CASE
    WHEN account.is_admin THEN 'admin'
    WHEN EXISTS (
        SELECT 1 FROM task_tracker.project_members AS member
        WHERE member.user_id = account.user_id
          AND member.role = 'manager' AND member.removed_at IS NULL
    ) THEN 'manager'
    ELSE 'user'
END;

ALTER TABLE task_tracker.users
    ADD CONSTRAINT users_role_check CHECK (role IN ('user', 'manager', 'admin')),
    DROP COLUMN is_admin;
COMMIT;
