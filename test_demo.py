import unittest
import json
from unittest.mock import patch
from Engine.synthesis import explain
from librarian_v2 import present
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

    @patch("Engine.synthesis.MODEL", "qwen3:1.7b")
    @patch("Engine.synthesis.http.client.HTTPConnection")
    def test_explanation(self, connection):
        result = {"answer": "Repairs ferries", "status": "ok", "used_model": False,
                  "evidence": [{"path": "Ferry.md", "line": 2, "heading": "Work",
                                "tier": "intro", "excerpt": "Repairs ferries"}]}
        response = connection.return_value.getresponse.return_value
        response.status = 200
        for source in [1, 5]:
            output = {"explanation": "A ferry mechanic.", "sources": [source]}
            response.read.return_value = json.dumps({"response": json.dumps(output)})
            reply = explain("Occupation?", result)
            self.assertEqual(reply["used_model"], source == 1)
            self.assertEqual(present(reply)[1][0]["first"], 2)
        connection.return_value.request.side_effect = ConnectionRefusedError()
        self.assertEqual(explain("Occupation?", result)["answer"], result["answer"])

    def test_boundary(self):
        with self.assertRaises(ValueError):
            index(ROOT)


if __name__ == "__main__":
    unittest.main()
