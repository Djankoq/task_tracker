-- Run with psql on a representative database after ANALYZE. Set audit_project_id
-- with -v if the database uses a different project to demonstrate scope.
\if :{?audit_project_id}
\else
\set audit_project_id 1
\endif

\echo 'Foreign key coverage (all FK columns must lead a B-tree index)'
SELECT fk.conrelid::regclass AS source_table, fk.conname AS foreign_key,
       string_agg(idx.indexrelid::regclass::text, ', ' ORDER BY idx.indexrelid) AS supporting_indexes
FROM pg_constraint AS fk
LEFT JOIN pg_index AS idx
    ON idx.indrelid = fk.conrelid AND idx.indisvalid
    AND idx.indnkeyatts >= cardinality(fk.conkey)
    AND (SELECT am.amname FROM pg_class AS cls JOIN pg_am AS am ON cls.relam = am.oid
         WHERE cls.oid = idx.indexrelid) = 'btree'
    AND ARRAY(
        SELECT col
        FROM unnest(idx.indkey::smallint[]) WITH ORDINALITY AS columns(col, position)
        WHERE position <= cardinality(fk.conkey) ORDER BY col
    ) = ARRAY(SELECT col FROM unnest(fk.conkey) AS columns(col) ORDER BY col)
WHERE fk.contype = 'f' AND fk.connamespace = 'task_tracker'::regnamespace
GROUP BY fk.conrelid, fk.conname
ORDER BY fk.conrelid::regclass::text, fk.conname;

\echo 'Task pagination by project'
EXPLAIN (ANALYZE, BUFFERS)
SELECT task_id, project_id, assignee_id, title, description, due_at, priority, status
FROM task_tracker.tasks
WHERE project_id = :audit_project_id
ORDER BY task_id DESC LIMIT 10 OFFSET 0;

\echo 'User pagination by role'
EXPLAIN (ANALYZE, BUFFERS)
SELECT user_id, login, display_name, role, is_active
FROM task_tracker.users
WHERE role = 'manager'
ORDER BY user_id DESC LIMIT 10 OFFSET 0;

\echo 'Project counts computed once per project'
EXPLAIN (ANALYZE, BUFFERS)
SELECT p.project_id, p.name, p.description
FROM task_tracker.projects AS p
LEFT JOIN (
    SELECT project_id, count(*) AS task_count
    FROM task_tracker.tasks GROUP BY project_id
) AS counts ON counts.project_id = p.project_id
WHERE coalesce(counts.task_count, 0) >= 1 AND coalesce(counts.task_count, 0) <= 100
ORDER BY p.project_id LIMIT 10 OFFSET 0;

\echo 'Project member pagination'
EXPLAIN (ANALYZE, BUFFERS)
SELECT m.project_id, m.user_id, m.role, m.removed_at, u.login, u.display_name
FROM task_tracker.project_members AS m
JOIN task_tracker.users AS u ON u.user_id = m.user_id
WHERE m.project_id = :audit_project_id AND m.removed_at IS NULL
ORDER BY m.user_id LIMIT 10 OFFSET 0;
