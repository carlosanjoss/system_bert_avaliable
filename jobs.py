import codecs, csv, gc, io, json, re, sqlite3, time, traceback
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from contextlib import closing
from threading import Lock, Event
import os
import engine
import inference_history
import remote_inference

DATA = Path(os.getenv("RADAR_DATA", Path(__file__).parent / "data")).resolve()
DATA.mkdir(exist_ok=True)
csv.field_size_limit(16 * 1024 * 1024)
lock = Lock()
pause = Event()
active = None


def dump(x):
    return json.dumps(x, ensure_ascii=False)


def connect(uid):
    return sqlite3.connect(DATA / (uid + ".db"), timeout=30)


def read(db):
    job = json.loads(db.execute("select data from info").fetchone()[0])
    job["normalized_header"] = normalized_header(job["headers"])
    return job


def save(db, job):
    previous = job.get("history_state")
    inference_history.record(db, job)
    db.execute("update info set data=?", (dump(job),))
    db.commit()
    if previous != job.get("history_state"):
        inference_history.wake.set()


def ingest(file, uid):
    sample = file.stream.read(65536)
    try:
        # O trecho pode terminar no meio de um caractere UTF-8, inclusive com BOM.
        codecs.getincrementaldecoder("utf-8-sig")().decode(sample, final=False)
        encoding = "utf-8-sig"
    except UnicodeDecodeError:
        if sample.startswith(codecs.BOM_UTF8):
            raise ValueError(
                "O CSV tem marca UTF-8, mas contém bytes inválidos."
            ) from None
        encoding = "cp1252"
    file.stream.seek(0)
    stream = io.TextIOWrapper(file.stream, encoding=encoding, newline="")
    first = stream.readline()
    if not first or "\0" in first:
        raise ValueError("Envie um CSV em UTF-8 ou Windows-1252.")
    delim = max(",;\t|", key=lambda d: len(next(csv.reader([first], delimiter=d))))
    stream.seek(0)
    rows = csv.reader(stream, delimiter=delim, strict=True)
    headers = next(rows)
    if (
        not headers
        or any(not h.strip() for h in headers)
        or len(set(headers)) != len(headers)
    ):
        raise ValueError("Use cabeçalhos preenchidos e sem nomes repetidos.")
    with closing(connect(uid)) as db:
        db.executescript("""create table info(data text);
        create table items(id integer primary key, original text, norm text, hate integer, c1 text,c2 text,c3 text,c4 text);
        create index positives on items(hate,id);
        insert into info values ('{}');""")
        preview = []
        n = 0
        for n, row in enumerate(rows, 1):
            if not row:
                row = [""] * len(headers)
            if len(row) != len(headers):
                raise ValueError(f"Quantidade de colunas incorreta no registro {n}.")
            if n <= 3:
                preview.append([v[:180] for v in row])
            db.execute("insert into items(id,original) values(?,?)", (n, dump(row)))
        if not n:
            raise ValueError("O arquivo contém apenas o cabeçalho.")
        j = dict(
            id=uid,
            name=Path(file.filename).name,
            headers=headers,
            normalized_header=normalized_header(headers),
            preview=preview,
            total=n,
            delimiter=delim,
            column=None,
            state="ready",
            completed=[],
            stats={},
            plan=[],
        )
        save(db, j)
        return j


def model_text(value):
    return engine.normalize_document(value) or ""


_VISIBLE = re.compile(r"[^\s\u200b-\u200f\u2060\ufeff]")


def empty_text(value):
    return _VISIBLE.search(value or "") is None


def legacy(job):
    return "1" in job["stats"] and "0" not in job["stats"]


def normalized_header(headers):
    name = "text_normalized"
    while name in headers:
        name = "radar_" + name
    return name


def preview_page(db, job, start, column):
    """Read a small window by primary key, including for pre-existing jobs."""
    rows = []
    for index, original, stored in db.execute(
        "select id, original, norm from items where id >= ? order by id limit 6",
        (start,),
    ):
        values = json.loads(original)
        text = stored
        if text is None and column is not None:
            text = model_text(values[column])
            if legacy(job):
                text = text.strip()
        rows.append(
            {
                "id": index,
                "cells": [v if len(v) <= 240 else v[:240] + "…" for v in values],
                "original": values[column] if column is not None else None,
                "normalized": text,
                "empty": empty_text(text),
            }
        )
    return {
        "rows": rows,
        "total": job["total"],
        "output": normalized_header(job["headers"]),
    }


def run(uid):
    global active
    try:
        with closing(connect(uid)) as db:
            j = read(db)
            try:
                for layer in j["plan"]:
                    if layer in j["completed"]:
                        continue
                    if not process(db, j, layer):
                        j["state"] = "paused"
                        break
                    j["completed"].append(layer)
                    save(db, j)
                    gc.collect()
                else:
                    j["state"] = "done"
                    if remote_inference.exists(db):
                        db.execute("update gpu_runs set saved=1 where run=? and ticket is null and aborted=0",
                                   (j.get("history_run"),))
            except Exception as e:
                traceback.print_exc()
                db.rollback()
                j = read(db)
                j.update(state="error", error=f"{type(e).__name__} — {str(e)[:320]}")
            save(db, j)
    finally:
        with lock:
            active = None


def normalize_rows(db, j):
    """Persist exact BERT inputs and counters in the same transaction per batch."""
    stat = j["stats"].setdefault("0", {"n": 0, "counts": {}, "seconds": 0})
    counts = Counter(stat["counts"])
    total = j["total"]
    j.update(layer=0, eligible=total, eta=None, phase="Normalizando", rate=0)
    save(db, j)
    initial, elapsed = stat["n"], stat["seconds"]
    start = time.monotonic()
    while stat["n"] < total:
        if pause.is_set():
            return False
        updates = []
        for idx, original in db.execute(
            "select id,original from items where id>? order by id limit 1000",
            (stat["n"],),
        ):
            raw = json.loads(original)[j["column"]]
            norm = model_text(raw)
            counts[
                "empty"
                if empty_text(norm)
                else "changed"
                if norm != raw
                else "unchanged"
            ] += 1
            if norm != raw and "<" in norm:
                for kind in ("USER", "URL", "EMAIL", "PHONE", "ID"):
                    marker = f"<{kind}>"
                    counts[kind] += max(0, norm.count(marker) - raw.count(marker))
            updates.append((norm, idx))
        if not updates or updates[-1][1] != stat["n"] + len(updates):
            raise RuntimeError("Sequência de registros inconsistente na C0.")
        db.executemany("update items set norm=? where id=?", updates)
        seconds = time.monotonic() - start
        stat.update(n=updates[-1][1], counts=dict(counts), seconds=elapsed + seconds)
        speed = (stat["n"] - initial) / max(0.001, seconds)
        j.update(rate=speed, eta=round((total - stat["n"]) / speed))
        save(db, j)
    return True


def process(db, j, l):
    if l == 0:
        return normalize_rows(db, j)
    old_binary = l == 1 and legacy(j)
    col = f"c{l}"
    total = j["total"] if l == 1 else j["stats"]["1"]["counts"].get("hate", 0)
    stat = j["stats"].setdefault(str(l), dict(n=0, counts={}))
    counts = Counter(stat["counts"])
    j.update(layer=l, eligible=total, eta=None, phase="Aguardando processamento", rate=0)
    save(db, j)
    if stat["n"] == total:
        return True

    start = time.monotonic()
    initial = stat["n"]
    last = 0
    batch = {1: 16, 2: 16, 3: 8, 4: 2}[l]
    condition = "and hate=1" if l > 1 else ""
    while stat["n"] < total:
        if pause.is_set():
            return False
        rows = db.execute(
            f"select id, {'original' if old_binary else 'norm'} from items where id>? and {col} is null {condition} order by id limit ?",
            (last, batch),
        ).fetchall()
        if not rows:
            raise RuntimeError("Contagem de registros inconsistente.")
        last = rows[-1][0]
        texts = [
            model_text(json.loads(s)[j["column"]]).strip() if old_binary else s
            for _, s in rows
        ]
        unique = list(dict.fromkeys(t for t in texts if not empty_text(t)))
        predictions = remote_inference.predict(db, j, l, unique, pause) if unique else []
        if predictions is None:
            return False
        outputs = dict(zip(unique, predictions, strict=True))
        now = datetime.now(timezone.utc).isoformat()
        for (idx, _), t in zip(rows, texts):
            p = outputs.get(t)
            data = engine.result(l, p, now) if p else {"status": "empty"}
            if l == 1:
                label = p["label"] if p else "empty"
                counts[label] += 1
                db.execute(
                    "update items set norm=coalesce(norm,?),hate=?,c1=? where id=?",
                    (t, label == "hate", dump(data), idx),
                )
            else:
                if l == 2:
                    counts.update(data["multilabel_labels"])
                    if data["multilabel_below_threshold"]:
                        stat["below_threshold"] = stat.get("below_threshold", 0) + 1
                    for k in engine.TYPES:
                        counts[k] += 0
                elif l == 3:
                    counts[p["label"]] += 1
                else:
                    counts.update(p["labels"])
                    if not p["labels"]:
                        counts["none"] += 1
                    for k in p["details"]:
                        counts[k] += 0
                if l >= 3:
                    counts[p["decision"]] += 1
                db.execute(f"update items set {col}=? where id=?", (dump(data), idx))
        stat["n"] += len(rows)
        stat["counts"] = dict(counts)
        speed = (stat["n"] - initial) / max(0.001, time.monotonic() - start)
        if unique:
            remote_inference.commit_batch(db, j, len(rows))
        j.update(phase="Analisando", rate=speed, eta=round((total - stat["n"]) / speed))
        save(db, j)
    return True


def result_columns(j):
    fields = ["text_normalized"] + [
        f for l in sorted(j["completed"]) if l != 0 for f in engine.FIELDS[l]
    ]
    head = j["headers"].copy()
    for f in fields:
        while f in head:
            f = "radar_" + f
        head.append(f)
    return head, fields


def result_row(j, fields, original, norm, *layers):
    data = {}
    for l in j["completed"]:
        if l and layers[l - 1] is not None:
            data.update(json.loads(layers[l - 1]))
    data["text_normalized"] = norm
    return json.loads(original) + [
        dump(value) if isinstance(value, (list, dict)) else value
        for value in (data.get(f) for f in fields)
    ]


def result_page(db, j, start, backwards):
    head, fields = result_columns(j)
    # Seek by original row ID even when the CSV contains millions of records.
    op, order = ("<=", "desc") if backwards else (">=", "asc")
    db.create_function("has_text", 1, lambda s: not empty_text(s))
    rows = []
    for idx, *values in db.execute(
        f"select id,original,norm,c1,c2,c3,c4 from items "
        f"where id {op} ? and has_text(norm) order by id {order} limit 20",
        (start,),
    ):
        cells = result_row(j, fields, *values)
        rows.append({"id": idx, "cells": ["" if v is None else str(v) for v in cells]})
    if backwards:
        rows.reverse()
    if not rows and start > 1 and not backwards:
        return result_page(db, j, j["total"], True)
    def adjacent(op, order, idx):
        row = db.execute(
            f"select id from items where id {op} ? and has_text(norm) order by id {order} limit 1",
            (idx,),
        ).fetchone()
        return row[0] if row else None
    return dict(
        headers=head, fields=fields, rows=rows,
        previous=adjacent("<", "desc", rows[0]["id"]) if rows else None,
        next=adjacent(">", "asc", rows[-1]["id"]) if rows else None,
    )


def export(uid):
    with closing(connect(uid)) as db:
        db.execute("begin")
        j = read(db)
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=j["delimiter"])
        head, fields = result_columns(j)
        writer.writerow(head)
        yield "\ufeff" + buf.getvalue()
        for original, norm, *layers in db.execute(
            "select original,norm,c1,c2,c3,c4 from items order by id"
        ):
            if empty_text(norm):
                continue
            buf.seek(0)
            buf.truncate()
            writer.writerow(result_row(j, fields, original, norm, *layers))
            yield buf.getvalue()
