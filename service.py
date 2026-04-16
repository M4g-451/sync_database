"""
core/service.py
---------------
Application service layer.

Sits between the CLI and the repositories.
Business logic lives here — the CLI and repositories stay thin.
"""

import logging
from database import Database
from repository import UserRepository, ProjectRepository, TaskRepository
from backup_manager import BackupManager

logger = logging.getLogger(__name__)


class AppService:
    """
    Wires together the database, repositories, and backup manager.
    Firebase sync is optional — pass a FirebaseSync instance or leave it out.
    """

    def __init__(self, db_path="data/app.db", backup_dir="backups",
                 backup_interval=3600, firebase=None):
        self._db_path = db_path
        self._backup_dir = backup_dir
        self._backup_interval = backup_interval
        self._firebase = firebase

        self._db = None
        self._backup = None
        self.users = None
        self.projects = None
        self.tasks = None

    def start(self):
        self._db = Database(self._db_path)
        self._db.connect()

        self.users    = UserRepository(self._db)
        self.projects = ProjectRepository(self._db)
        self.tasks    = TaskRepository(self._db)

        self._backup = BackupManager(
            db_path=self._db_path,
            backup_dir=self._backup_dir,
            interval=self._backup_interval,
        )
        self._backup.start()

        if self._firebase:
            self._firebase.connect()

        logger.info("AppService started")

    def stop(self):
        if self._backup:
            self._backup.stop()
        if self._db:
            self._db.close()
        logger.info("AppService stopped")

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *args):
        self.stop()

    # --- Users ---

    def register_user(self, username, email):
        user = self.users.create(username, email)
        self._sync("users", user)
        return user

    def get_user(self, user_id):
        return self.users.get_by_id(user_id)

    # --- Projects ---

    def create_project(self, owner_id, name, description=""):
        project = self.projects.create(owner_id, name, description)
        self._sync("projects", project)
        return project

    def get_project_summary(self, owner_id):
        return self.projects.list_by_owner(owner_id)

    def archive_project(self, project_id):
        project = self.projects.update(project_id, status="archived")
        if project:
            self._sync("projects", project)
        return project

    # --- Tasks ---

    def add_task(self, project_id, title, description="", priority=2,
                 assigned_to=None, due_date=None, tags=None):
        task = self.tasks.create(project_id, title, description,
                                 priority, assigned_to, due_date)
        if tags:
            for tag in tags:
                self.tasks.add_tag(task["id"], tag)
        task["tags"] = self.tasks.get_tags(task["id"])
        self._sync("tasks", task)
        return task

    def complete_task(self, task_id):
        task = self.tasks.update_status(task_id, "done")
        if task:
            self._sync("tasks", task)
        return task

    def get_overdue_tasks(self):
        return self.tasks.list_overdue()

    # --- Backup ---

    def backup_now(self):
        path = self._backup.backup_now()
        return str(path) if path else None

    def list_backups(self):
        return [str(p) for p in self._backup.list_backups()]

    # --- Cloud sync ---

    def sync_to_cloud(self):
        if not self._firebase or not self._firebase.connected:
            logger.info("Sync skipped — Firebase not connected")
            return {}
        users    = self.users.list_all()
        projects = [dict(r) for r in self._db.fetchall("SELECT * FROM projects")]
        return {
            "users":    self._firebase.push_all("users", users),
            "projects": self._firebase.push_all("projects", projects),
        }

    def _sync(self, entity_type, entity):
        if self._firebase and self._firebase.connected and entity.get("id"):
            self._firebase.push(entity_type, entity["id"], entity)
