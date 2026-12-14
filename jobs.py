import csv, gc, io, json, sqlite3, time, traceback
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from contextlib import closing
from threading import Lock, Event
import os
import engine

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
    return json.loads(db.execute("select data from info").fetchone()[0])


def save(db, job):
    db.execute("update info set data=?", (dump(job),))
    db.commit()


def ingest(file, uid):
    sample = file.stream.read(65536)
    try:
        sample.decode("utf-8-sig")
        encoding = "utf-8-sig"
    except UnicodeDecodeError as e:
        encoding = "utf-8-sig" if e.end == len(sample) else "cp1252"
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
            except Exception as e:
                traceback.print_exc()
                db.rollback()
                j = read(db)
                j.update(state="error", error=f"{type(e).__name__} — {str(e)[:320]}")
            save(db, j)
    finally:
        with lock:
            active = None


def process(db, j, l):
    col = f"c{l}"
    total = j["total"] if l == 1 else j["stats"]["1"]["counts"].get("hate", 0)
    stat = j["stats"].setdefault(str(l), dict(n=0, counts={}))
    counts = Counter(stat["counts"])
    j.update(layer=l, eligible=total, eta=None, phase="Carregando modelo", rate=0)
    save(db, j)
    if stat["n"] == total:
        return True

    def progress(message):
        j.update(phase=message)
        save(db, j)

    predict = engine.load(l, progress)
    start = time.monotonic()
    initial = stat["n"]
    last = 0
    batch = {1: 16, 2: 16, 3: 8, 4: 2}[l]
    condition = "and hate=1" if l > 1 else ""
    while stat["n"] < total:
        if pause.is_set():
            return False
        rows = db.execute(
            f"select id, {'original' if l == 1 else 'norm'} from items where id>? and {col} is null {condition} order by id limit ?",
            (last, batch),
        ).fetchall()
        if not rows:
            raise RuntimeError("Contagem de registros inconsistente.")
        last = rows[-1][0]
        texts = [
            (engine.normalize_document(json.loads(s)[j["column"]]) or "").strip()
            if l == 1
            else s
            for _, s in rows
        ]
        unique = list(dict.fromkeys(t for t in texts if t))
        outputs = dict(zip(unique, predict(unique), strict=True)) if unique else {}
        now = datetime.now(timezone.utc).isoformat()
        for (idx, _), t in zip(rows, texts):
            p = outputs.get(t)
            data = engine.result(l, p, t, now) if p else {"status": "empty"}
            if l == 1:
                label = p["label"] if p else "empty"
                counts[label] += 1
                db.execute(
                    "update items set norm=?,hate=?,c1=? where id=?",
                    (t, label == "hate", dump(data), idx),
                )
            else:
                if l == 3:
                    counts[p["label"]] += 1
                else:
                    counts.update(p["labels"])
                    if not p["labels"]:
                        counts["none"] += 1
                    for k in engine.TYPES if l == 2 else p["details"]:
                        counts[k] += 0
                if l >= 3:
                    counts[p["decision"]] += 1
                db.execute(f"update items set {col}=? where id=?", (dump(data), idx))
        stat["n"] += len(rows)
        stat["counts"] = dict(counts)
        speed = (stat["n"] - initial) / max(0.001, time.monotonic() - start)
        j.update(phase="Analisando", rate=speed, eta=round((total - stat["n"]) / speed))
        save(db, j)
    return True


def export(uid):
    with closing(connect(uid)) as db:
        db.execute("begin")
        j = read(db)
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=j["delimiter"])
        fields = [f for l in sorted(j["completed"]) for f in engine.FIELDS[l]]
        head = j["headers"].copy()
        for f in fields:
            while f in head:
                f = "radar_" + f
            head.append(f)
        writer.writerow(head)
        yield "\ufeff" + buf.getvalue()
        for original, *layers in db.execute(
            "select original,c1,c2,c3,c4 from items order by id"
        ):
            data = {}
            for l in j["completed"]:
                if layers[l - 1] is not None:
                    data.update(json.loads(layers[l - 1]))
            buf.seek(0)
            buf.truncate()
            writer.writerow(
                json.loads(original)
                + [
                    dump(data[f])
                    if isinstance(data.get(f), (list, dict))
                    else data.get(f)
                    for f in fields
                ]
            )
            yield buf.getvalue()
