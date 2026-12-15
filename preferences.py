"""One explicit currency preference per opaque browser identity."""
from contextlib import closing
from pathlib import Path
import sqlite3
from threading import RLock

try:
    from langgraph.store.memory import InMemoryStore
except ModuleNotFoundError:
    InMemoryStore = None  # Reduced replay installation


class Preferences:
    """A shared LangGraph Store with a small SQLite backing file for restarts."""

    def __init__(self, path):
        self.path = Path(path)
        self.store = InMemoryStore() if InMemoryStore else None
        self.lock = RLock()

    def _db(self):
        db = sqlite3.connect(self.path)
        db.execute("CREATE TABLE IF NOT EXISTS profiles (id TEXT PRIMARY KEY, currency TEXT)")
        return db

    def load(self, profile):
        if not profile:
            return None
        namespace = ("preferences", profile)
        with self.lock:
            if self.store is not None:
                item = self.store.get(namespace, "market")
                if item is not None:
                    return item.value["currency"]
            with closing(self._db()) as db:
                row = db.execute("SELECT currency FROM profiles WHERE id=?", (profile,)).fetchone()
            if not row:
                return None
            if self.store is not None:
                self.store.put(namespace, "market", {"currency": row[0]})
            return row[0]

    def save(self, profile, currency):
        namespace = ("preferences", profile)
        with self.lock:
            with closing(self._db()) as db, db:
                if currency:
                    db.execute("INSERT OR REPLACE INTO profiles VALUES (?,?)", (profile, currency))
                else:
                    db.execute("DELETE FROM profiles WHERE id=?", (profile,))
            if self.store is not None:
                if currency:
                    self.store.put(namespace, "market", {"currency": currency})
                else:
                    self.store.delete(namespace, "market")


preferences = Preferences(Path(__file__).with_name("preferences.sqlite"))
