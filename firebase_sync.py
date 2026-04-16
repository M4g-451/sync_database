"""
cloud/firebase_sync.py
----------------------
Syncs local data to Firebase Realtime Database.

The app works fine without Firebase — if the credentials file is missing
or firebase_admin isn't installed, sync is just skipped.
"""

import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

try:
    import firebase_admin
    from firebase_admin import credentials, db as firebase_db
    _FIREBASE_AVAILABLE = True
except ImportError:
    _FIREBASE_AVAILABLE = False
    logger.warning("firebase_admin not installed. Run: pip install firebase-admin")


class FirebaseSync:
    """
    Pushes local SQLite data to Firebase Realtime Database.

    Conflict resolution is simple: whichever record has the more recent
    updated_at timestamp wins. This works for a single-user app but would
    need to be improved for concurrent multi-device use.
    """

    def __init__(self, credentials_path, database_url, root_key="db_project"):
        self._cred_path = Path(credentials_path)
        self._db_url = database_url
        self._root = root_key
        self._ref = None
        self.connected = False

    def connect(self):
        """Try to connect. Returns True on success, False otherwise."""
        if not _FIREBASE_AVAILABLE:
            return False
        if not self._cred_path.exists():
            logger.error("Firebase credentials not found: %s", self._cred_path)
            return False

        try:
            cred = credentials.Certificate(str(self._cred_path))
            if not firebase_admin._apps:
                firebase_admin.initialize_app(cred, {"databaseURL": self._db_url})
            self._ref = firebase_db.reference(self._root)
            self.connected = True
            logger.info("Connected to Firebase: %s", self._db_url)
            return True
        except Exception as e:
            logger.error("Firebase connection failed: %s", e)
            return False

    def push(self, entity_type, entity_id, data):
        """Push a single record to Firebase. Returns True on success."""
        if not self.connected:
            return False
        try:
            payload = {**data, "_synced_at": datetime.now().isoformat()}
            self._ref.child(entity_type).child(str(entity_id)).set(payload)
            return True
        except Exception as e:
            logger.error("Push failed (%s/%s): %s", entity_type, entity_id, e)
            return False

    def push_all(self, entity_type, records):
        """Push a list of records. Returns the number successfully pushed."""
        count = 0
        for record in records:
            if record.get("id") and self.push(entity_type, record["id"], record):
                count += 1
        return count

    def resolve_conflict(self, local, remote):
        """
        Pick the newer record based on updated_at.
        Falls back to local if timestamps can't be compared.
        """
        try:
            local_ts  = datetime.fromisoformat(local.get("updated_at", "1970-01-01"))
            remote_ts = datetime.fromisoformat(remote.get("updated_at", "1970-01-01"))
            return remote if remote_ts > local_ts else local
        except (ValueError, TypeError):
            return local
