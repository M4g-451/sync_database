# database

A task management database application built without an ORM. Every SQL query is written by hand — the goal was to understand how data management works at a lower level rather than relying on abstractions. The project also includes an automated backup system and optional Firebase Realtime Database synchronisation for persistent state across sessions.

---

## Features

- Hand-written SQL schema with referential integrity, indexes, and auto-update triggers
- Clean separation between the database layer, query logic, and application logic
- Automated backups that run on a configurable interval, generate timestamped compressed snapshots, and prune old ones automatically
- Firebase Realtime Database integration for cloud sync — optional, the app runs fine without it
- Full command-line interface covering all operations
- Conflict resolution for sync using a last-write-wins strategy based on `updated_at` timestamps
- pytest suite covering the database layer and all three repositories

---

## Project structure

```
sync_database/
├── main.py             # Entry point — run commands from here
├── cli_main.py         # Argument parsing and command routing
├── service.py          # Business logic layer
├── database.py         # SQLite connection wrapper, transactions, query helpers
├── repository.py       # All SQL lives here — UserRepo, ProjectRepo, TaskRepo
├── schema.sql          # Hand-written table definitions, indexes, and triggers
├── backup_manager.py   # Background thread that creates and prunes backups
├── firebase_sync.py    # Firebase RTDB push/pull and conflict resolution
├── settings.py         # Loads config.json
├── config.json         # Application settings
├── data/               # Database file is created here at runtime
├── test_core.py        # pytest suite
├── requirements.txt
├── .gitignore
└── README.md
```

---

## Getting started

**Requirements:** Python 3.10 or newer

```bash
cd sync_database

python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

The database file (`data/app.db`) is created automatically the first time you run any command. No setup step needed.

---

## Usage

All commands are run with `python main.py`.

### Users

```bash
# Create a user
python main.py user create alice alice@example.com

# Get a user by ID
python main.py user get 1
```

### Projects

```bash
# Create a project (owner_id is the user's ID)
python main.py project create 1 "Backend API" "REST service for the mobile app"

# List all active projects for a user
python main.py project list 1

# Archive a project
python main.py project archive 1
```

### Tasks

```bash
# Add a task to a project
python main.py task add 1 "Write unit tests"

# Add a task with all options
python main.py task add 1 "Write unit tests" --priority 4 --due 2025-06-01 --tag backend --tag testing

# List tasks in a project
python main.py task list 1

# Filter by status
python main.py task list 1 --status in_progress

# Mark a task as done
python main.py task done 3

# Show all overdue tasks across all projects
python main.py task overdue
```

Priority runs from 1 (lowest) to 5 (highest). Task status values are: `open`, `in_progress`, `review`, `done`, `cancelled`.

### Backups

```bash
# Trigger an immediate backup
python main.py backup now

# List existing backups
python main.py backup list
```

Backups are compressed `.db.gz` files saved to the `backups/` directory. The scheduler also runs automatically in the background while the app is open, at the interval set in `config.json`.

### Cloud sync

```bash
python main.py sync
```

Pushes all local data to Firebase. Skipped silently if Firebase is not configured.

---

## Configuration

Edit `config.json` to change any of these settings:

```json
{
  "db_path": "data/app.db",
  "backup_dir": "backups",
  "backup_interval": 3600,
  "backup_retention": 10,
  "firebase": {
    "credentials_path": "firebase-credentials.json",
    "database_url": "https://YOUR_PROJECT.firebaseio.com",
    "root_key": "db_project"
  }
}
```

| Setting | Default | Description |
|---------|---------|-------------|
| `db_path` | `data/app.db` | Where the SQLite file is stored |
| `backup_interval` | `3600` | Seconds between automatic backups |
| `backup_retention` | `10` | How many backups to keep |

---

## Firebase setup (optional)

1. Go to the [Firebase Console](https://console.firebase.google.com) and create a project
2. Enable **Realtime Database** in the project
3. Go to Project Settings → Service Accounts → Generate new private key
4. Save the downloaded JSON file as `firebase-credentials.json` inside the `sync_database` folder
5. Update `database_url` in `config.json` with your project's URL

The app works completely without Firebase. If credentials are missing or `firebase-admin` is not installed, sync is skipped.

---

## Running the tests

```bash
pytest test_core.py -v
```

The test suite uses a temporary database file that is deleted after each test, so nothing is written to `data/`.

---

## Database schema

```
users ──< projects ──< tasks >── task_tags ──< tags
│
audit_log
```

- Foreign keys are enforced at the SQLite level with `PRAGMA foreign_keys = ON`
- Deleting a user cascades to their projects, which cascades to tasks
- `updated_at` is kept current automatically via triggers
- `audit_log` records every insert, update, and delete with a JSON payload of the changed fields

---

## How it fits together

main.py
└── cli_main.py        parses the command and calls the right handler
└── service.py   business logic — coordinates everything
├── database.py       connection, transactions, raw queries
├── repository.py     all SQL — one class per entity
├── backup_manager.py runs on a background thread
└── firebase_sync.py  optional cloud push

---

## Ongoing work

- Query optimisation — planning to run `EXPLAIN QUERY PLAN` on the heavier join queries in `TaskRepository`
- Better conflict resolution for the sync layer — the current last-write-wins approach is fine for a single user but would need a proper vector clock for concurrent sessions
- REST API wrapper around the service layer
