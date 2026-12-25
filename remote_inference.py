"""Lotes duráveis na VPS e comunicação autenticada com uma única reserva por execução."""

import hashlib
import hmac
import json
import os
import re
import threading
import time
import uuid
from contextlib import closing
from urllib.parse import urlsplit

import httpx2 as httpx
from flask import Blueprint, abort, request

import engine

api = Blueprint("csv_executor", __name__)
changed = threading.Event()


def exists(db):
    return db.execute("select 1 from sqlite_master where name='gpu_runs'").fetchone() is not None


def unfinished(db, run):
    return run and exists(db) and db.execute(
        "select 1 from gpu_runs where run=? and saved=0 and aborted=0", (run,)
    ).fetchone() is not None


def stage(db, job, layer, texts):
    db.execute("""create table if not exists gpu_runs(
        run text primary key, plan text not null, execution text, ticket text,
        layer integer, texts text, answer text, failed integer default 0,
        saved integer default 0, aborted integer default 0, committed integer default 0)""")
    run = job["history_run"]
    db.execute("insert or ignore into gpu_runs(run,plan) values(?,?)", (run, json.dumps(job["plan"])))
    payload = json.dumps(texts, ensure_ascii=False)
    old = db.execute("select layer,texts,failed from gpu_runs where run=?", (run,)).fetchone()
    if old != (layer, payload, 0):
        db.execute("update gpu_runs set layer=?,ticket=?,texts=?,answer=null,failed=0 where run=?",
                   (layer, uuid.uuid4().hex, payload, run))
    db.commit()


def request_lease(job):
    origin = os.getenv("RADAR_GPU_CONTROLLER_URL", "").rstrip("/")
    token = os.getenv("RADAR_CSV_TOKEN", "")
    if urlsplit(origin).scheme != "https" or len(token) < 32 or not os.getenv("RADAR_HISTORY_TOKEN"):
        raise RuntimeError("Configure a conexão do servidor CSV com o controlador.")
    response = httpx.post(origin + "/api/csv/inference",
                          headers={"Authorization": "Bearer " + token, "X-Radar-Request": "1"},
                          json={"job": str(uuid.UUID(job["id"])), "run": job["history_run"]}, timeout=45)
    if response.status_code == 409 or response.status_code >= 500:
        return None
    if not response.is_success:
        raise RuntimeError("O controlador recusou a solicitação. Confira a configuração do serviço.")
    return response.json()["lease"]


def predict(db, job, layer, texts, pause):
    stage(db, job, layer, texts)
    run = job["history_run"]
    bound = db.execute("select execution from gpu_runs where run=?", (run,)).fetchone()[0]
    next_check = time.monotonic() + 12 if bound else 0
    while not pause.is_set():
        execution, answer, failed = db.execute(
            "select execution,answer,failed from gpu_runs where run=?", (run,)).fetchone()
        if failed:
            raise RuntimeError("Falha no executor remoto. Retome a análise para repetir o lote.")
        if answer is not None:
            return json.loads(answer)
        if time.monotonic() >= next_check:
            next_check = time.monotonic() + 12
            try:
                lease = request_lease(job)
            except httpx.TransportError:
                lease = None
            if lease:
                identity = uuid.UUID(lease["id"]).hex
                if lease["name"] != "radar-csv-" + identity or execution not in (None, identity):
                    raise RuntimeError("Identidade da reserva CSV divergente.")
                if lease["phase"] in ("destroying", "destroyed", "rejected"):
                    db.execute("update gpu_runs set aborted=1 where run=?", (run,))
                    db.commit()
                    raise RuntimeError("A reserva foi encerrada. Retome a análise pelo histórico.")
                if not execution:
                    db.execute("update gpu_runs set execution=? where run=?", (identity, run))
                    db.commit()
        changed.wait(1)
        changed.clear()
    return None


def commit_batch(db, job, count):
    updated = db.execute("""update gpu_runs set ticket=null,texts=null,answer=null,committed=committed+?
                  where run=? and answer is not null""", (count, job["history_run"]))
    if updated.rowcount != 1:
        raise RuntimeError("Resposta do lote ausente durante a gravação.")


def authenticate(uid, run, scope):
    if not all(re.fullmatch("[0-9a-f]{32}", value) for value in (uid, run)):
        abort(404)
    secret = os.getenv("RADAR_CSV_TOKEN", "")
    mac = hmac.new(secret.encode(), f"{uid}:{run}:{scope}".encode(), hashlib.sha256).hexdigest()
    if len(secret) < 32 or not hmac.compare_digest(request.headers.get("Authorization","").encode(), ("Bearer "+mac).encode()):
        abort(403)


def database(uid):
    import jobs
    if not (jobs.DATA / (uid + ".db")).is_file():
        abort(404)
    return closing(jobs.connect(uid))


@api.get("/gpu/jobs/<uid>/<run>/status")
def status(uid, run):
    import jobs
    authenticate(uid, run, "verify")
    with database(uid) as db:
        db.execute("begin")
        key = str(uuid.UUID(run))
        row = db.execute("select execution,saved,committed,plan,ticket,aborted from gpu_runs where run=?", (key,)).fetchone() if exists(db) else None
        if not row:
            abort(404)
        execution, saved, count, plan, ticket, aborted = row
        job = jobs.read(db)
        if saved:
            for layer in json.loads(plan):
                if layer in (1,2,3,4):
                    eligible = "" if layer == 1 else " and hate=1"
                    if db.execute(f"select 1 from items where c{layer} is null{eligible} limit 1").fetchone():
                        saved = False
                        break
        return dict(run=key, execution=str(uuid.UUID(execution)) if execution else None,
                    pending=bool(ticket and not aborted and job["history_run"] == key and job["state"] == "running"),
                    saved=bool(saved and ticket is None and not aborted), committed=count)


@api.route("/gpu/jobs/<uid>/<run>/batch", methods=["GET","POST"])
def batch(uid, run):
    import jobs
    name = request.headers.get("X-Radar-Execution", "")
    if not re.fullmatch("radar-csv-[0-9a-f]{32}", name):
        abort(403)
    authenticate(uid, run, name)
    with database(uid) as db:
        db.execute("begin immediate" if request.method == "POST" else "begin")
        key = str(uuid.UUID(run))
        row = db.execute("""select execution,ticket,layer,texts,answer,failed,saved,committed,aborted
                            from gpu_runs where run=?""", (key,)).fetchone() if exists(db) else None
        if not row or row[0] != name.removeprefix("radar-csv-") or row[8]:
            abort(409)
        _, ticket, layer, encoded, answer, failed, saved, count, _ = row
        if request.method == "GET":
            if saved:
                return {"done": True, "committed": count}
            if not ticket or answer is not None or failed or jobs.read(db)["state"] != "running":
                return {"wait": True}
            return {"ticket": ticket, "layer": layer, "texts": json.loads(encoded)}
        body = request.get_json()
        if not isinstance(body, dict) or not isinstance(body.get("ticket"), str):
            abort(422)
        if ticket == body["ticket"] and answer is None and not failed:
            if body.get("failed") is True:
                db.execute("update gpu_runs set failed=1 where run=?", (key,))
            else:
                values = body.get("predictions")
                if not isinstance(values,list) or len(values) != len(json.loads(encoded)):
                    abort(422)
                for value in values:
                    try:
                        engine.result(layer, value, "")
                    except (KeyError, TypeError, ValueError):
                        abort(422)
                db.execute("update gpu_runs set answer=? where run=?", (json.dumps(values),key))
            db.commit()
            changed.set()
        return {"received": True}
