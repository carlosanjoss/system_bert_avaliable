import tempfile, os, io, csv, time, secrets

temp = tempfile.TemporaryDirectory()
os.environ["RADAR_DATA"] = temp.name
import hashlib, hmac, uuid
import httpx2 as httpx
import remote_inference
import csv_worker
from app import app, jobs

os.environ["RADAR_CSV_TOKEN"] = secrets.token_hex(32)

def local_lease(job):
    execution = uuid.UUID(job["history_run"])
    return dict(id=str(execution), name="radar-csv-" + execution.hex, phase="running")

remote_inference.request_lease = local_lease

c = app.test_client()
h = {"X-Radar": "1"}
assert c.get("/api/jobs").status_code == 401
auth = dict(user="teste", password=secrets.token_urlsafe(), setup=True)
assert c.post("/api/session", headers=h, json=auth).status_code == 200
c.delete("/api/session", headers=h)
assert (
    c.post("/api/session", headers=h, json=dict(user="teste", password="x")).status_code
    == 401
)
assert c.post("/api/session", headers=h, json=auth).status_code == 200
raw = 'id;texto;status\n001;Odeio esses negros imundos;x\n002;"Bom dia,\ntudo bem?";y\n003;;z'
j = c.post(
    "/api/jobs", headers=h, data={"file": (io.BytesIO(raw.encode()), "teste.csv")}
).json
url = "/api/jobs/" + j["id"]


def start(plan):
    assert c.post(url, headers=h, json=dict(column=1, layers=plan)).status_code == 200


def wait(state):
    if state == "done":
        job = c.get(url).json
        run = uuid.UUID(job["history_run"]).hex
        name = local_lease(job)["name"]
        scope = f"{job['id']}:{run}:{name}".encode()
        token = hmac.new(os.environ["RADAR_CSV_TOKEN"].encode(), scope, hashlib.sha256).hexdigest()
        def check_response(response):
            actual = c.get(url).json
            if actual["state"] == "error":
                raise AssertionError(actual.get("error"))
        with httpx.Client(transport=httpx.WSGITransport(app=app), event_hooks={"response":[check_response]},
                          base_url=f"https://localhost/gpu/jobs/{job['id']}/{run}/",
                          headers={**h, "Authorization": "Bearer "+token, "X-Radar-Execution": name}) as worker:
            csv_worker.run(worker, name)
    for _ in range(300):
        if not jobs.active:
            break
        time.sleep(1)
    j = c.get(url).json
    print(j["state"], j["stats"], flush=True)
    assert j["state"] == state


start([1])
c.post(url, headers=h, json=dict(pause=True))
wait("paused")
start([1])
wait("done")


def download():
    return list(
        csv.DictReader(
            io.StringIO(c.get(url + "?csv").data.decode("utf-8-sig")), delimiter=";"
        )
    )


before = download()
start([2, 3, 4])
wait("done")
a, b = download()
assert (
    a["id"] == "001"
    and a["status"] == "x"
    and a["inferred_at"] == before[0]["inferred_at"]
)
assert (
    a["binary_label"] == "hate"
    and a["score_racism"]
    and a["layer3_label"]
    and a["layer4_decision"]
)
assert (
    b["binary_label"] == "nao_hate"
    and not b["layer3_label"]
    and not b["multilabel_labels"]
)
assert len(before) == 2
print("OK", len(a))
