import tempfile
import unittest
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.core.exceptions import StorageError
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.transactions import transaction


class TestDatabaseFailure(unittest.TestCase):
    def test_transaction_rolls_back_atomically_on_error(self):
        with tempfile.TemporaryDirectory() as td:
            db = Database(Path(td) / "tx.db")
            with db.connect() as conn:
                conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY)")
                conn.commit()
            try:
                with transaction(db) as conn:
                    conn.execute("INSERT INTO items (id) VALUES (1)")
                    raise RuntimeError("simulated mid-transaction crash")
            except RuntimeError:
                pass
            with db.connect(readonly=True) as conn:
                cnt = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
            self.assertEqual(cnt, 0)

            with self.assertRaises(StorageError):
                with Database(Path(td) / "nonexistent.db").connect(readonly=True):
                    pass
