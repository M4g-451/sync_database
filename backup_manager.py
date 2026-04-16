"""
backup/manager.py
-----------------
Handles periodic SQLite backups.

Creates a compressed, timestamped copy of the database at a set interval.
Old backups are deleted automatically once the retention limit is reached.
"""

import gzip
import logging
import shutil
import threading
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


class BackupManager:
    """
    Runs SQLite backups on a background thread.

    Usage:
        manager = BackupManager("data/app.db", backup_dir="backups", interval=3600)
        manager.start()
        # ... app runs ...
        manager.stop()
    """

    def __init__(self, db_path, backup_dir="backups", interval=3600, keep=10):
        self.db_path = Path(db_path)
        self.backup_dir = Path(backup_dir)
        self.interval = interval   # seconds between backups
        self.keep = keep           # how many backups to retain

        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        """Start the background scheduler."""
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        logger.info("Backup scheduler started (every %ds, keeping %d)", self.interval, self.keep)

    def stop(self):
        """Stop the background scheduler."""
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("Backup scheduler stopped")

    def backup_now(self):
        """Run an immediate backup and return the path, or None on failure."""
        return self._do_backup()

    def list_backups(self):
        """Return a list of backup file paths, newest first."""
        backups = sorted(self.backup_dir.glob("backup_*.db.gz"), reverse=True)
        return backups

    # ------------------------------------------------------------------

    def _loop(self):
        self._do_backup()
        while not self._stop.wait(timeout=self.interval):
            self._do_backup()

    def _do_backup(self):
        if not self.db_path.exists():
            logger.error("Database not found: %s", self.db_path)
            return None

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = self.backup_dir / f"backup_{timestamp}.db.gz"

        try:
            with open(self.db_path, "rb") as src, gzip.open(dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
            size_kb = dest.stat().st_size / 1024
            logger.info("Backup created: %s (%.1f KB)", dest.name, size_kb)
            self._prune()
            return dest
        except OSError as e:
            logger.error("Backup failed: %s", e)
            return None

    def _prune(self):
        """Delete old backups beyond the retention limit."""
        backups = sorted(self.backup_dir.glob("backup_*.db.gz"), reverse=True)
        for old in backups[self.keep:]:
            try:
                old.unlink()
                logger.debug("Deleted old backup: %s", old.name)
            except OSError as e:
                logger.warning("Could not delete %s: %s", old.name, e)
