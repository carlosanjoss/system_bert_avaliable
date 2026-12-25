"""Fila transacional de eventos. Somente a thread de entrega acessa o controlador."""

import json
import logging
import os
import sqlite3
import threading
import uuid
from contextlib import closing
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx2 as httpx

wake = threading.Event()


def record(db, job):
    state = job["state"]
    run = job.get("history_run")
    if not run or state == job.get("history_state"):
        return
    event = dict(id=str(uuid.uuid4()), runId=run, jobId=str(uuid.UUID(job["id"])),
                 occurredAt=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), state=state,
                 layers=",".join(str(n) for n in job["plan"] if n), total=job["total"],
                 layer=job["layer"], processed=job["stats"].get(str(job["layer"]), {}).get("n", 0))
    db.execute("create table if not exists history_outbox(id text primary key, payload text not null)")
    db.execute("insert into history_outbox values (?,?)", (event["id"], json.dumps(event)))
    job["history_state"] = state


def deliver(path, client):
    with closing(sqlite3.connect(path, timeout=5)) as db:
        if not db.execute("select 1 from sqlite_master where name='history_outbox'").fetchone():
            return
        for event_id, payload in db.execute("select id,payload from history_outbox order by rowid").fetchall():
            response = client.post("api/inference-history", json=json.loads(payload))
            response.raise_for_status()
            ack = response.json()
            if not isinstance(ack, dict) or ack.get("id") != event_id or ack.get("saved") is not True:
                raise ValueError("Recibo do histórico inválido")
            db.execute("delete from history_outbox where id=?", (event_id,))
            db.commit()


def publish(directory):
    origin = os.getenv("RADAR_GPU_CONTROLLER_URL", "").rstrip("/")
    token = os.getenv("RADAR_HISTORY_TOKEN", "")
    if not origin or not token:
        return
    if urlsplit(origin).scheme != "https":
        logging.error("Configure uma origem HTTPS para sincronizar o histórico.")
        return
    headers = {"Authorization": "Bearer " + token, "X-Radar-Request": "1"}
    with httpx.Client(base_url=origin + "/", headers=headers, timeout=8) as client:
        while True:
            wake.clear()
            for path in directory.glob("?" * 32 + ".db"):
                try:
                    deliver(path, client)
                except (httpx.HTTPError, sqlite3.Error, ValueError) as error:
                    logging.warning("Entrega do histórico pendente (%s).", type(error).__name__)
            wake.wait(30)
