import hashlib
import hmac
import io
import os
import tempfile
import time
import unittest
import uuid
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import httpx2 as httpx
import csv_worker
import jobs
import remote_inference
from app import app


class RemoteInferenceTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(jobs, "DATA", Path(folder)))
        self.secret = "a" * 32
        self.enterContext(patch.dict(os.environ, RADAR_CSV_TOKEN=self.secret))
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["user"] = "teste"
        self.headers = {"X-Radar":"1"}
        self.lease = uuid.uuid4()
        self.name = "radar-csv-" + self.lease.hex
        self.start = self.enterContext(patch.object(remote_inference, "request_lease",
            return_value={"id":str(self.lease),"name":self.name,"phase":"running"}))

    def launch(self, data):
        response = self.client.post("/api/jobs", headers=self.headers,
                                    data={"file": (io.BytesIO(data.encode()), "teste.csv")})
        self.uid = response.json["id"]
        self.path = "/api/jobs/" + self.uid
        self.plan = {"column":0, "layers":[1,2,3,4]}
        self.run_id = self.client.post(self.path, headers=self.headers, json=self.plan).json["history_run"]
        self.base = f"/gpu/jobs/{self.uid}/{uuid.UUID(self.run_id).hex}/"

    def auth(self, scope):
        value = f"{self.uid}:{uuid.UUID(self.run_id).hex}:{scope}".encode()
        token = hmac.new(self.secret.encode(), value, hashlib.sha256).hexdigest()
        return {**self.headers, "Authorization":"Bearer "+token, "X-Radar-Execution":self.name}

    def wait(self, check):
        for _ in range(300):
            if check():
                return
            time.sleep(.02)
        self.fail("Tempo esgotado")

    def test_empty_without_provisioning(self):
        self.launch("texto\n  \n")
        self.wait(lambda: jobs.active is None)
        self.assertEqual(self.client.get(self.path).json["completed"], [0,1,2,3,4])
        self.start.assert_not_called()

    def test_remote_layers_pause_and_committed_receipt(self):
        self.launch("texto\nOi @Maria\n")
        worker, verifier = self.auth(self.name), self.auth("verify")
        self.wait(lambda: self.client.get(self.base+"batch", headers=worker).status_code == 200)
        self.assertEqual(self.client.get(self.base+"status", headers=worker).status_code,403)
        self.assertFalse(self.client.get(self.base+"status", headers=verifier).json["saved"])
        self.client.post(self.path, headers=self.headers, json={"pause":True})
        self.wait(lambda: jobs.active is None)
        resumed = self.client.post(self.path, headers=self.headers, json=self.plan)
        self.assertEqual(resumed.json["history_run"], self.run_id)
        layers = []
        def load(layer):
            layers.append(layer)
            def predict(texts):
                self.assertEqual(texts, ["Oi <USER>"])
                return [{1:dict(label="hate", score=.9, hate_probability=.9),
                         2:dict(labels=[], scores=dict.fromkeys(jobs.engine.TYPES,0)),
                         3:dict(label="x",confidence=.9,probabilities={},decision="PENDING",protocol_id="v15"),
                         4:dict(labels=[],details={},decision="x",hypothesis_set_id="v2",model_revision="r")
                         }[layer] | dict(original_content_tokens=2,truncated_policy_b=False)]
            return predict
        with httpx.Client(transport=httpx.WSGITransport(app=app), headers=worker,
                          base_url="https://localhost"+self.base) as client:
            receipt = csv_worker.run(client, self.name, load)
        self.assertEqual(layers, [1,2,3,4])
        self.assertEqual(self.client.get(self.path).json["state"], "done")
        status = self.client.get(self.base+"status",headers=verifier).json
        self.assertTrue(status["saved"])
        self.assertEqual(status["committed"], receipt["expected"])
        self.assertEqual(status["execution"], str(self.lease))
        with closing(jobs.connect(self.uid)) as db:
            db.execute("update items set c2=null")
            db.commit()
        self.assertFalse(self.client.get(self.base+"status",headers=verifier).json["saved"])
