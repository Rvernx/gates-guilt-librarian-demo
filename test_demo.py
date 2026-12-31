import unittest
from uuid import uuid4
from pathlib import Path

from Engine.index import ROOT, index
from Engine.router import ask


class Demo(unittest.TestCase):
    def test_snapshot(self):
        folder = ROOT / "Index"
        folder.mkdir(exist_ok=True)
        db = folder / f"{uuid4()}.sqlite"
        try:
            self.assertEqual(index(database=db)["malformed"], 0)
            self.assertEqual(index(database=db, audit=True)["reparsed"], 0)
            result = ask("Who is Vela Moss?", database=db)
            self.assertIn("cloud ferries", str(result["answer"]))
            self.assertEqual(result["evidence"][0]["path"], "Vela Moss.md")
            self.assertEqual(ask("Who is Zint?", database=db)["status"], "unknown")
        finally:
            for suffix in ("", "-wal", "-shm"):
                Path(str(db) + suffix).unlink(missing_ok=True)

    def test_boundary(self):
        with self.assertRaises(ValueError):
            index(ROOT)


if __name__ == "__main__":
    unittest.main()
