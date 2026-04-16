"""
core/repository.py
------------------
Data-access objects for each entity. All SQL lives here.
Each method returns plain dicts so the rest of the app doesn't
need to know about sqlite3.Row.
"""

import json
import logging

from database import Database, DatabaseError

logger = logging.getLogger(__name__)


def _row_to_dict(row):
    return dict(row) if row is not None else None


class UserRepository:
    def __init__(self, db):
        self._db = db

    def create(self, username, email):
        self._db.execute(
            "INSERT INTO users (username, email) VALUES (?, ?)",
            (username, email),
        )
        user_id = self._db.last_insert_id()
        self._audit("INSERT", "users", user_id, {"username": username, "email": email})
        return self.get_by_id(user_id)

    def get_by_id(self, user_id):
        row = self._db.fetchone("SELECT * FROM users WHERE id = ?", (user_id,))
        return _row_to_dict(row)

    def get_by_email(self, email):
        row = self._db.fetchone("SELECT * FROM users WHERE email = ?", (email,))
        return _row_to_dict(row)

    def list_all(self):
        rows = self._db.fetchall("SELECT * FROM users ORDER BY created_at DESC")
        return [dict(r) for r in rows]

    def update(self, user_id, **fields):
        allowed = {"username", "email"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            raise DatabaseError("No valid fields to update.")
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        self._db.execute(
            f"UPDATE users SET {set_clause} WHERE id = ?",
            (*updates.values(), user_id),
        )
        self._audit("UPDATE", "users", user_id, updates)
        return self.get_by_id(user_id)

    def delete(self, user_id):
        cursor = self._db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        self._audit("DELETE", "users", user_id, {})
        return cursor.rowcount > 0

    def _audit(self, op, table, row_id, payload):
        self._db.execute(
            """INSERT INTO audit_log (table_name, row_id, operation, payload)
               VALUES (?, ?, ?, ?)""",
            (table, row_id, op, json.dumps(payload)),
        )



class ProjectRepository:
    def __init__(self, db):
        self._db = db

    def create(self, owner_id, name, description=""):
        self._db.execute(
            "INSERT INTO projects (owner_id, name, description) VALUES (?, ?, ?)",
            (owner_id, name, description),
        )
        return self.get_by_id(self._db.last_insert_id())

    def get_by_id(self, project_id):
        row = self._db.fetchone("SELECT * FROM projects WHERE id = ?", (project_id,))
        return _row_to_dict(row)

    def list_by_owner(self, owner_id, status="active"):
        rows = self._db.fetchall(
            """SELECT p.*,
                      COUNT(t.id) AS task_count,
                      SUM(CASE WHEN t.status = 'done' THEN 1 END) AS done_count
               FROM projects p
               LEFT JOIN tasks t ON t.project_id = p.id
               WHERE p.owner_id = ? AND p.status = ?
               GROUP BY p.id
               ORDER BY p.created_at DESC""",
            (owner_id, status),
        )
        return [dict(r) for r in rows]

    def update(self, project_id, **fields):
        allowed = {"name", "description", "status"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            raise DatabaseError("No valid fields to update.")
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        self._db.execute(
            f"UPDATE projects SET {set_clause} WHERE id = ?",
            (*updates.values(), project_id),
        )
        return self.get_by_id(project_id)

    def delete(self, project_id):
        cursor = self._db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        return cursor.rowcount > 0


class TaskRepository:
    def __init__(self, db):
        self._db = db

    def create(self, project_id, title, description="", priority=2,
               assigned_to=None, due_date=None):
        self._db.execute(
            """INSERT INTO tasks
               (project_id, title, description, priority, assigned_to, due_date)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (project_id, title, description, priority, assigned_to, due_date),
        )
        return self.get_by_id(self._db.last_insert_id())

    def get_by_id(self, task_id):
        row = self._db.fetchone(
            """SELECT t.*,
                      u.username AS assignee_name,
                      p.name AS project_name
               FROM tasks t
               LEFT JOIN users u ON u.id = t.assigned_to
               LEFT JOIN projects p ON p.id = t.project_id
               WHERE t.id = ?""",
            (task_id,),
        )
        return _row_to_dict(row)

    def list_by_project(self, project_id, status=None, priority=None):
        filters = [project_id]
        where = "t.project_id = ?"
        if status:
            where += " AND t.status = ?"
            filters.append(status)
        if priority:
            where += " AND t.priority = ?"
            filters.append(priority)

        rows = self._db.fetchall(
            f"""SELECT t.*, u.username AS assignee_name
                FROM tasks t
                LEFT JOIN users u ON u.id = t.assigned_to
                WHERE {where}
                ORDER BY t.priority DESC, t.due_date ASC""",
            filters,
        )
        return [dict(r) for r in rows]

    def list_overdue(self):
        rows = self._db.fetchall(
            """SELECT t.*, u.username AS assignee_name, p.name AS project_name
               FROM tasks t
               LEFT JOIN users u ON u.id = t.assigned_to
               LEFT JOIN projects p ON p.id = t.project_id
               WHERE t.due_date < date('now')
                 AND t.status NOT IN ('done', 'cancelled')
               ORDER BY t.due_date ASC"""
        )
        return [dict(r) for r in rows]

    def update_status(self, task_id, status):
        self._db.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))
        return self.get_by_id(task_id)

    def update(self, task_id, **fields):
        allowed = {"title", "description", "priority", "status", "assigned_to", "due_date"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            raise DatabaseError("No valid fields to update.")
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        self._db.execute(
            f"UPDATE tasks SET {set_clause} WHERE id = ?",
            (*updates.values(), task_id),
        )
        return self.get_by_id(task_id)

    def delete(self, task_id):
        cursor = self._db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return cursor.rowcount > 0

    def add_tag(self, task_id, tag_name):
        self._db.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (tag_name,))
        tag = self._db.fetchone("SELECT id FROM tags WHERE name = ?", (tag_name,))
        self._db.execute(
            "INSERT OR IGNORE INTO task_tags (task_id, tag_id) VALUES (?, ?)",
            (task_id, tag["id"]),
        )

    def get_tags(self, task_id):
        rows = self._db.fetchall(
            """SELECT t.name FROM tags t
               JOIN task_tags tt ON tt.tag_id = t.id
               WHERE tt.task_id = ?""",
            (task_id,),
        )
        return [r["name"] for r in rows]
