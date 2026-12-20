import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def set_manager_actor(db):
    db.execute(
        text("SELECT set_config('task_tracker.actor_id', '2', true)")
    )


def insert_test_task(db, assignee_id=3):
    set_manager_actor(db)
    db.execute(
        text("""
            INSERT INTO task_tracker.tasks (
                project_id,
                assignee_id,
                title,
                description,
                due_at,
                priority,
                status
            )
            VALUES (
                1,
                :assignee_id,
                'Trigger test task',
                'Task for database trigger test',
                '2099-01-01 00:00:00+00',
                'medium',
                'todo'
            )
        """),
        {"assignee_id": assignee_id},
    )


@pytest.mark.parametrize(
    "change_sql",
    [
        """
        UPDATE task_tracker.project_members
        SET removed_at = now()
        WHERE project_id = 1 AND user_id = 3
        """,
        """
        UPDATE task_tracker.project_members
        SET role = 'observer'
        WHERE project_id = 1 AND user_id = 3
        """,
    ],
    ids=["remove_executor", "downgrade_executor"],
)
def test_active_executor_with_open_tasks_cannot_be_removed_or_downgraded(
    db, change_sql
):
    insert_test_task(db, assignee_id=3)

    with pytest.raises(IntegrityError) as exc:
        with db.begin_nested():
            db.execute(text(change_sql))

    assert "Reassign open tasks before removing the executor role" in str(
        exc.value.orig
    )


@pytest.mark.parametrize(
    "assignee_id, deactivate",
    [
        (5, False),  # active observer
        (7, False),  # removed executor
        (3, True),   # inactive user
    ],
    ids=["observer", "removed_executor", "inactive_user"],
)
def test_task_cannot_be_assigned_to_ineligible_user(
    db, assignee_id, deactivate
):
    with pytest.raises(IntegrityError) as exc:
        with db.begin_nested():
            if deactivate:
                db.execute(
                    text("""
                        UPDATE task_tracker.users
                        SET is_active = false
                        WHERE user_id = :user_id
                    """),
                    {"user_id": assignee_id},
                )

            insert_test_task(db, assignee_id=assignee_id)

    assert "The assignee must be an active executor of the project" in str(
        exc.value.orig
    )
