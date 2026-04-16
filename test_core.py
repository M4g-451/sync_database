"""
tests/test_core.py
------------------
Tests for the database and repository layers.
Uses a temporary SQLite file for each test so nothing is left on disk.
"""

import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database import Database, DatabaseError
from repository import UserRepository, ProjectRepository, TaskRepository


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def db(tmp_path):
    db = Database(tmp_path / "test.db")
    db.connect()
    yield db
    db.close()

@pytest.fixture
def user_repo(db):
    return UserRepository(db)

@pytest.fixture
def project_repo(db):
    return ProjectRepository(db)

@pytest.fixture
def task_repo(db):
    return TaskRepository(db)

@pytest.fixture
def sample_user(user_repo):
    return user_repo.create("alice", "alice@example.com")

@pytest.fixture
def sample_project(project_repo, sample_user):
    return project_repo.create(sample_user["id"], "Test Project", "A test project")


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

class TestDatabase:
    def test_tables_created_on_connect(self, db):
        assert db.table_exists("users")
        assert db.table_exists("projects")
        assert db.table_exists("tasks")
        assert db.table_exists("audit_log")

    def test_execute_and_fetch(self, db):
        db.execute("INSERT INTO users (username, email) VALUES (?, ?)", ("bob", "bob@test.com"))
        row = db.fetchone("SELECT * FROM users WHERE username = ?", ("bob",))
        assert row is not None
        assert row["email"] == "bob@test.com"

    def test_fetchall_returns_list(self, db):
        db.execute("INSERT INTO users (username, email) VALUES (?, ?)", ("u1", "u1@test.com"))
        db.execute("INSERT INTO users (username, email) VALUES (?, ?)", ("u2", "u2@test.com"))
        rows = db.fetchall("SELECT * FROM users")
        assert len(rows) >= 2

    def test_duplicate_raises_database_error(self, db):
        db.execute("INSERT INTO users (username, email) VALUES (?, ?)", ("dup", "dup@test.com"))
        with pytest.raises(DatabaseError):
            db.execute("INSERT INTO users (username, email) VALUES (?, ?)", ("dup", "dup@test.com"))

    def test_transaction_rollback_on_error(self, db):
        with pytest.raises(RuntimeError):
            with db.transaction():
                db.conn.execute("INSERT INTO users (username, email) VALUES (?, ?)", ("tx", "tx@test.com"))
                raise RuntimeError("forced rollback")
        row = db.fetchone("SELECT * FROM users WHERE username = ?", ("tx",))
        assert row is None


# ---------------------------------------------------------------------------
# UserRepository
# ---------------------------------------------------------------------------

class TestUserRepository:
    def test_create_and_get(self, user_repo):
        user = user_repo.create("carol", "carol@test.com")
        assert user["id"] is not None
        assert user["username"] == "carol"
        fetched = user_repo.get_by_id(user["id"])
        assert fetched["email"] == "carol@test.com"

    def test_get_by_email(self, user_repo):
        user_repo.create("dave", "dave@test.com")
        found = user_repo.get_by_email("dave@test.com")
        assert found is not None
        assert found["username"] == "dave"

    def test_get_nonexistent_returns_none(self, user_repo):
        assert user_repo.get_by_id(9999) is None

    def test_update_username(self, user_repo):
        user = user_repo.create("eve", "eve@test.com")
        updated = user_repo.update(user["id"], username="eve2")
        assert updated["username"] == "eve2"

    def test_delete(self, user_repo):
        user = user_repo.create("frank", "frank@test.com")
        assert user_repo.delete(user["id"]) is True
        assert user_repo.get_by_id(user["id"]) is None

    def test_list_all(self, user_repo):
        user_repo.create("g1", "g1@test.com")
        user_repo.create("g2", "g2@test.com")
        users = user_repo.list_all()
        assert len(users) >= 2


# ---------------------------------------------------------------------------
# ProjectRepository
# ---------------------------------------------------------------------------

class TestProjectRepository:
    def test_create_project(self, project_repo, sample_user):
        p = project_repo.create(sample_user["id"], "Alpha")
        assert p["name"] == "Alpha"
        assert p["status"] == "active"

    def test_list_by_owner(self, project_repo, sample_user):
        project_repo.create(sample_user["id"], "P1")
        project_repo.create(sample_user["id"], "P2")
        projects = project_repo.list_by_owner(sample_user["id"])
        assert len(projects) >= 2

    def test_archive(self, project_repo, sample_user):
        p = project_repo.create(sample_user["id"], "Temp")
        project_repo.update(p["id"], status="archived")
        updated = project_repo.get_by_id(p["id"])
        assert updated["status"] == "archived"

    def test_cascade_delete_removes_tasks(self, db, project_repo, task_repo, sample_user):
        p = project_repo.create(sample_user["id"], "To delete")
        task_repo.create(p["id"], "Child task")
        project_repo.delete(p["id"])
        tasks = db.fetchall("SELECT * FROM tasks WHERE project_id = ?", (p["id"],))
        assert len(tasks) == 0


# ---------------------------------------------------------------------------
# TaskRepository
# ---------------------------------------------------------------------------

class TestTaskRepository:
    def test_create_task(self, task_repo, sample_project):
        t = task_repo.create(sample_project["id"], "Write tests", priority=3)
        assert t["title"] == "Write tests"
        assert t["priority"] == 3
        assert t["status"] == "open"

    def test_update_status(self, task_repo, sample_project):
        t = task_repo.create(sample_project["id"], "Do something")
        done = task_repo.update_status(t["id"], "done")
        assert done["status"] == "done"

    def test_add_and_get_tags(self, task_repo, sample_project):
        t = task_repo.create(sample_project["id"], "Tagged task")
        task_repo.add_tag(t["id"], "backend")
        task_repo.add_tag(t["id"], "urgent")
        tags = task_repo.get_tags(t["id"])
        assert set(tags) == {"backend", "urgent"}

    def test_list_by_project(self, task_repo, sample_project):
        task_repo.create(sample_project["id"], "T1")
        task_repo.create(sample_project["id"], "T2")
        tasks = task_repo.list_by_project(sample_project["id"])
        assert len(tasks) >= 2

    def test_filter_by_status(self, task_repo, sample_project):
        t = task_repo.create(sample_project["id"], "In progress task")
        task_repo.update_status(t["id"], "in_progress")
        results = task_repo.list_by_project(sample_project["id"], status="in_progress")
        assert any(r["id"] == t["id"] for r in results)

    def test_delete_task(self, task_repo, sample_project):
        t = task_repo.create(sample_project["id"], "Deletable")
        assert task_repo.delete(t["id"]) is True
        assert task_repo.get_by_id(t["id"]) is None
