"""Testes de importação em uma pasta temporária, sem carregar modelos."""
import codecs
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import jobs
from app import app


class UploadTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.data = Path(folder)
        self.enterContext(patch.object(jobs, "DATA", self.data))
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["user"] = "teste"

    def upload(self, data):
        return self.client.post(
            "/api/jobs",
            data={"file": (io.BytesIO(data), "amostra.csv")},
            headers={"X-Radar": "1"},
        )

    def test_no_fixed_file_size(self):
        self.assertIsNone(app.config["MAX_CONTENT_LENGTH"])

    def test_utf8_split_at_sample_boundary(self):
        for bom in (b"", codecs.BOM_UTF8):
            prefix = bom + b"id;texto\n1;"
            raw = prefix + b"a" * (65535 - len(prefix)) + "á\n2;“teste”".encode()
            result = self.upload(raw)
            self.assertEqual(result.status_code, 200, result.json)
            self.assertEqual(result.json["preview"][1], ["2", "“teste”"])

    def test_legacy_encoding(self):
        result = self.upload("texto\nação".encode("cp1252"))
        self.assertEqual(result.json["preview"], [["ação"]])

    def test_no_partial_db_on_error(self):
        result = self.upload(b"id;texto\n1;ok\n2;too;many")
        self.assertEqual(result.status_code, 400)
        self.assertFalse(list(self.data.iterdir()))

    def test_preview_pages_and_normalization(self):
        text = "  Teste    " + "á" * 300
        raw = "tipo;texto\ncanal;\nvideo;" + text + "\n" + "comentario;oi\n" * 5
        job = self.upload(raw.encode()).json
        url = "/api/jobs/" + job["id"] + "?preview="
        self.assertEqual(app.test_client().get(url + "1").status_code, 401)
        first = self.client.get(url + "1&column=1").json["rows"]
        self.assertEqual(len(first), 6)
        self.assertEqual(first[0]["normalized"], "")
        self.assertEqual(first[1]["original"], text)
        self.assertEqual(first[1]["normalized"], jobs.model_text(text))
        self.assertTrue(first[1]["cells"][1].endswith("…"))
        last = self.client.get(url + "7").json["rows"]
        self.assertEqual([r["id"] for r in last], [7])
        for query in ["0", "8", "1&column=-1", "1&column=2", "x"]:
            self.assertEqual(self.client.get(url + query).status_code, 400)


if __name__ == "__main__":
    unittest.main()
