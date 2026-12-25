import csv
import json
import httpx2 as httpx
import inference_history
import io
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import jobs
from app import app


class NormalizationTests(unittest.TestCase):
    def setUp(self):
        path = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(jobs, "DATA", Path(path)))
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["user"] = "test"

    def upload(self, raw):
        j = self.client.post(
            "/api/jobs",
            headers={"X-Radar": "1"},
            data={"file": (io.BytesIO(raw.encode()), "teste.csv")},
        ).json
        self.uid = j["id"]
        self.url = "/api/jobs/" + self.uid

    def execute(self, layers, **kwargs):
        r = self.client.post(
            self.url, headers={"X-Radar": "1"}, json={"layers": layers, **kwargs}
        )
        self.assertEqual(r.status_code, 200, r.json)
        for _ in range(500):
            if not jobs.active:
                break
            time.sleep(0.01)
        self.assertIsNone(jobs.active)
        return self.client.get(self.url).json

    def download(self):
        content = self.client.get(self.url + "?csv").data.decode("utf-8-sig")
        return list(csv.reader(io.StringIO(content, newline=""), delimiter=";"))

    def test_exact_c0_and_automatic_model_input(self):
        raw = "  @ana   https://example.com oi@example.org (11) 99999-0000 529.982.247-25 <URL>  "
        self.upload("id;texto\n1;" + raw + "\n2;  \n3;Olá!\n")
        with patch("jobs.engine.load", side_effect=AssertionError("model in C0")):
            job = self.execute([0], column=1)
        self.assertEqual(job["completed"], [0])
        counts = job["stats"]["0"]["counts"]
        self.assertEqual(
            counts,
            dict(
                USER=1, URL=1, EMAIL=1, PHONE=1, ID=1, changed=1, empty=1, unchanged=1
            ),
        )
        norm = " <USER> <URL> <EMAIL> <PHONE> <ID> <URL> "
        self.assertEqual(
            self.download(),
            [
                ["id", "texto", "text_normalized"],
                ["1", raw, norm],
                ["3", "Olá!", "Olá!"],
            ],
        )
        received = {}

        def fake_load(layer, progress):
            def predict(texts):
                received[layer] = texts
                if layer == 1:
                    return [{"label": "hate"}, {"label": "nao_hate"}]
                return [{"labels": [], "decision": "EXPERIMENTAL", "details": {}}]

            return predict

        with (
            patch(
                "jobs.engine.normalize_document",
                side_effect=AssertionError("duplicate C0"),
            ),
            patch("remote_inference.predict", side_effect=lambda db, j, layer, texts, pause: fake_load(layer, None)(texts)),
            patch("remote_inference.commit_batch"),
            patch("jobs.engine.result", side_effect=lambda l, p, now: {
                "multilabel_labels": ["political"],
                "multilabel_below_threshold": True,
            } if l == 2 else {}),
        ):
            self.assertEqual(
                self.client.get(self.url + "?preview=1").json["rows"][0]["normalized"],
                norm,
            )
            self.assertEqual(self.execute([2, 4])["completed"], [0, 1, 2, 4])
        self.assertEqual(received, {1: [norm, "Olá!"], 2: [norm], 4: [norm]})
        self.assertEqual(self.download()[0].count("text_normalized"), 1)

    def test_history_retries_after_run_completes(self):
        self.upload("id;texto\n1;teste\n")
        with patch("remote_inference.predict", return_value=[{"label":"hate"}]), patch("remote_inference.commit_batch"), patch("jobs.engine.result", return_value={}):
            job = self.execute([1], column=1)
        self.assertEqual(job["state"], "done")
        received = []
        def reply(request):
            received.append(json.loads(request.content))
            return httpx.Response(503 if len(received) == 1 else 200, json={"saved": True, "id": received[-1]["id"]})
        path = jobs.DATA / (self.uid + ".db")
        with httpx.Client(base_url="https://history.invalid", transport=httpx.MockTransport(reply)) as client:
            with self.assertRaises(httpx.HTTPStatusError):
                inference_history.deliver(path, client)
            inference_history.deliver(path, client)
            inference_history.deliver(path, client)
        self.assertEqual([e["state"] for e in received], ["running", "running", "done"])
        self.assertEqual(received[0], received[1])
        self.assertEqual(received[0]["runId"], received[2]["runId"])

    def test_multilabel_and_below_threshold(self):
        self.upload("id;texto\n1;primeiro\n2;segundo\n3;terceiro\n")
        meta = dict(original_content_tokens=1, truncated_policy_b=False)
        scores = dict.fromkeys(jobs.engine.TYPES, 0.01)
        def load(layer, progress):
            if layer == 1:
                return lambda texts: [
                    dict(meta, label=label, score=0.9, hate_probability=prob)
                    for label, prob in [("hate", 0.9), ("hate", 0.9), ("nao_hate", 0.1)]
                ]
            return lambda texts: [
                dict(meta, labels=["racism", "sexism"], scores=dict(scores, racism=0.7, sexism=0.8)),
                dict(meta, labels=[], scores=dict(scores, political=0.35)),
            ]
        with (
            patch("remote_inference.predict", side_effect=lambda db, job, layer, texts, pause: load(layer, None)(texts)),
            patch("remote_inference.commit_batch"),
        ):
            job = self.execute([2], column=1)
        stat = job["stats"]["2"]
        self.assertEqual(set(stat["counts"]), set(jobs.engine.TYPES))
        self.assertEqual(stat["below_threshold"], 1)
        self.assertEqual(sum(stat["counts"].values()), 3)
        head, first, second, third = self.download()
        labels = head.index("multilabel_labels")
        flag = head.index("multilabel_below_threshold")
        self.assertEqual([r[flag] for r in (first, second, third)], ["False", "True", ""])
        self.assertEqual(first[labels], '["racism", "sexism"]')
        self.assertEqual(second[labels], '["political"]')
        self.assertEqual(second[head.index("score_political")], "0.35")
        self.assertEqual(third[labels], "")
        page = self.client.get(self.url + "?results=1").json
        self.assertEqual(page["headers"], head)
        self.assertEqual([r["cells"] for r in page["rows"]], [first, second, third])

    def test_results_navigation(self):
        self.upload("texto;text_normalized\n" + "".join(
            f"{'abc' if i % 2 else ''};{i}\n" for i in range(1, 84)
        ))
        url = self.url + "?results="
        self.assertEqual(self.client.get(url + "1").status_code, 400)
        self.execute([0], column=0)
        for start in ("0", "invalid", "84"):
            self.assertEqual(self.client.get(url + start).status_code, 400)
        self.assertEqual(app.test_client().get(url + "1").status_code, 401)
        first = self.client.get(url + "1").json
        self.assertEqual(first["headers"][-1], "radar_text_normalized")
        self.assertIsNone(first["previous"])
        self.assertEqual(first["next"], 41)
        second = self.client.get(url + "41").json
        last = self.client.get(url + "81").json
        self.assertIsNone(last["next"])
        self.assertEqual(self.client.get(url + "39&back=1").json, first)
        self.assertEqual(self.client.get(url + "40").json, second)
        self.assertEqual([r["cells"] for p in [first, second, last] for r in p["rows"]],
                         self.download()[1:])

    def test_results_all_empty(self):
        self.upload("id;texto\n1; \n2;\n")
        self.execute([0], column=1)
        self.assertEqual(self.client.get(self.url + "?results=2").json["rows"], [])

    def test_mentions(self):
        for raw, expected in [
            ("oi@João-abc.23!", "oi<USER>!"),
            ("@ana@bia.silva.", "<USER><USER>."),
            ("@@José_123, texto.@ação", "<USER>, texto.<USER>"),
            ("＠\u200bCanal-09 e @ma\u200bria", "<USER> e <USER>"),
            ("@Ana-Luísa 😊 #ação @", "<USER> 😊 #ação @"),
            ("a+b@exemplo.com https://youtube.com/@nome", "<EMAIL> <URL>"),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(jobs.model_text(raw), expected)
                self.assertEqual(jobs.model_text(expected), expected)

    def test_export_filters_rows_only(self):
        self.upload("id;texto;vazia\n1;;\n2; \u200b\u00a0\t;\n3;oi@João-123;\n4;0;\n")
        job = self.execute([0], column=1)
        self.assertEqual(job["stats"]["0"]["counts"]["empty"], 2)
        self.assertEqual(job["total"], 4)
        self.assertEqual(self.download(), [
            ["id", "texto", "vazia", "text_normalized"],
            ["3", "oi@João-123", "", "oi<USER>"],
            ["4", "0", "", "0"],
        ])

    def test_pause_resume_and_collision(self):
        self.upload("texto;text_normalized\n" + "@teste;original\n" * 1010)
        real_save = jobs.save

        def pause_on_save(db, j):
            real_save(db, j)
            if j["stats"].get("0", {}).get("n") == 1000:
                jobs.pause.set()

        with patch("jobs.save", pause_on_save):
            self.assertEqual(self.execute([0], column=0)["state"], "paused")
        with patch(
            "jobs.engine.normalize_document", wraps=jobs.engine.normalize_document
        ) as normalize:
            j = self.execute([0])
            self.assertEqual(normalize.call_count, 10)
        self.assertEqual(j["stats"]["0"]["counts"]["USER"], 1010)
        self.assertEqual(
            self.download()[0], ["texto", "text_normalized", "radar_text_normalized"]
        )

    def test_legacy_export(self):
        self.upload("id;texto\n1;  abc  ")
        with closing(jobs.connect(self.uid)) as db:
            j = jobs.read(db)
            j.update(column=1, completed=[1], stats={"1": {"n": 1}}, state="done")
            db.execute(
                "update items set norm='abc',c1=?",
                (jobs.dump({"text_normalized": "abc", "binary_label": "nao_hate"}),),
            )
            jobs.save(db, j)
        self.assertEqual(self.download()[1][:4], ["1", "  abc  ", "abc", "nao_hate"])


if __name__ == "__main__":
    unittest.main()
