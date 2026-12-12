-- Adjust the interval to select a realistic slice of the data.
EXPLAIN (ANALYZE, BUFFERS)
SELECT priority, count(*) AS total_tasks,
       count(*) FILTER (WHERE status = 'done') AS completed_tasks,
       count(*) FILTER (WHERE status <> 'done' AND due_at < now()) AS overdue_tasks
FROM task_tracker.tasks
WHERE due_at >= (((CURRENT_TIMESTAMP AT TIME ZONE 'UTC')::date - 6)::timestamp AT TIME ZONE 'UTC')
  AND due_at < (((CURRENT_TIMESTAMP AT TIME ZONE 'UTC')::date + 1)::timestamp AT TIME ZONE 'UTC')
GROUP BY priority;
