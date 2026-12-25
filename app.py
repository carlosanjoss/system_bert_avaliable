import csv, json, os, re, secrets, sqlite3, sys, threading, time
from contextlib import closing
from flask import Flask, request, session, Response, send_from_directory, abort
from werkzeug.security import generate_password_hash, check_password_hash
import jobs
import uuid
import inference_history
import remote_inference

app = Flask(__name__)
app.config.update(
    SECRET_KEY=secrets.token_bytes(32),
    SESSION_COOKIE_SAMESITE="Strict",
    TRUSTED_HOSTS=["localhost", "127.0.0.1", "analise.radarodioinct.tech"],
)
if os.getenv("RADAR_CSV_PUBLIC_HOST"):
    app.config["TRUSTED_HOSTS"].append(os.environ["RADAR_CSV_PUBLIC_HOST"])
app.register_blueprint(remote_inference.api)
account = jobs.DATA / "account.json"
attempts = []


@app.before_request
def protect():
    if request.method not in ("GET", "HEAD") and request.headers.get("X-Radar") != "1":
        abort(403)
    if (
        request.path.startswith("/api/")
        and request.path != "/api/session"
        and not session.get("user")
    ):
        abort(401)


@app.after_request
def secure(r):
    r.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        }
    )
    return r


@app.get("/")
def home():
    return send_from_directory("static", "index.html")


@app.route("/api/session", methods=["GET", "POST", "DELETE"])
def auth():
    if request.method == "DELETE":
        session.clear()
    if request.method == "POST":
        form = request.json
        user = form.get("user", "").strip()
        password = form.get("password", "")
        with jobs.lock:
            attempts[:] = [t for t in attempts if time.time() - t < 60]
            if len(attempts) >= 8:
                return {"error": "Aguarde um minuto e tente novamente."}, 429
            if not account.exists():
                if (
                    not form.get("setup")
                    or not 2 <= len(user) <= 60
                    or len(password) < 10
                ):
                    return {
                        "error": "Use pelo menos 2 caracteres no login e 10 na senha."
                    }, 400
                with account.open("x") as out:
                    json.dump([user, generate_password_hash(password)], out)
            else:
                name, hashed = json.loads(account.read_text())
                if not check_password_hash(hashed, password) or user != name:
                    attempts.append(time.time())
                    return {"error": "Usuário ou senha incorretos."}, 401
            session.clear()
            session["user"] = user
    return dict(user=session.get("user"), setup=not account.exists())


@app.route("/api/jobs", methods=["GET", "POST"])
def collection():
    if request.method in ("GET", "HEAD"):
        result = []
        for path in sorted(
            jobs.DATA.glob("?" * 32 + ".db"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        ):
            with closing(jobs.connect(path.stem)) as db:
                j = jobs.read(db)
                result.append(
                    {k: j[k] for k in ("name", "total", "state", "completed", "id")}
                )
        return result
    f = request.files["file"]
    if not f.filename.lower().endswith(".csv"):
        return {"error": "Selecione um arquivo CSV."}, 400
    uid = secrets.token_hex(16)
    try:
        j = jobs.ingest(f, uid + ".tmp")
        j["id"] = uid
        with closing(jobs.connect(uid + ".tmp")) as db:
            jobs.save(db, j)
        (jobs.DATA / (uid + ".tmp.db")).replace(jobs.DATA / (uid + ".db"))
        return j
    except (ValueError, csv.Error) as e:
        return {"error": str(e)}, 400
    except (OSError, sqlite3.OperationalError):
        return {
            "error": "Falha ao gravar a análise. Confira o espaço livre em disco."
        }, 507
    finally:
        (jobs.DATA / (uid + ".tmp.db")).unlink(missing_ok=True)


@app.route("/api/jobs/<uid>", methods=["GET", "POST"])
def job(uid):
    if (
        not re.fullmatch("[0-9a-f]{32}", uid)
        or not (jobs.DATA / (uid + ".db")).exists()
    ):
        abort(404)
    if request.method in ("GET", "HEAD") and "results" in request.args:
        with closing(jobs.connect(uid)) as db:
            db.execute("begin")
            j = jobs.read(db)
            start = request.args.get("results", type=int)
            if not j["completed"] or start is None or not 1 <= start <= j["total"]:
                abort(400)
            return jobs.result_page(db, j, start, request.args.get("back") == "1")
    with jobs.lock, closing(jobs.connect(uid)) as db:
        j = jobs.read(db)
        if request.method in ("GET", "HEAD"):
            if "preview" in request.args:
                start = request.args.get("preview", type=int)
                column = request.args.get("column", type=int)
                if start is None or not 1 <= start <= j["total"]:
                    abort(400)
                if "column" in request.args and (
                    column is None
                    or not 0 <= column < len(j["headers"])
                    or j["column"] not in (None, column)
                ):
                    abort(400)
                return jobs.preview_page(
                    db, j, start, j["column"] if column is None else column
                )
            if "csv" in request.args:
                if not j["completed"]:
                    abort(400)
                return Response(
                    jobs.export(uid),
                    mimetype="text/csv",
                    headers={
                        "Content-Disposition": f'attachment; filename="radar_{uid[:8]}.csv"'
                    },
                )
            return j
        form = request.json
        if form.get("pause") and jobs.active == uid:
            jobs.pause.set()
            return j
        if jobs.active:
            return {"error": "Aguarde ou pause a análise em andamento."}, 409
        column = form.get("column", j["column"])
        if (
            type(column) != int
            or not 0 <= column < len(j["headers"])
            or j["column"] not in (None, column)
        ):
            return {"error": "Selecione uma coluna válida."}, 400
        requested = form.get("layers", [])
        if not isinstance(requested, list) or any(
            type(n) is not int or n not in range(5) for n in requested
        ):
            return {"error": "Camada inválida."}, 400
        pending = set(requested).difference(j["completed"])
        if pending and max(pending) >= 2 and 1 not in j["completed"]:
            pending.add(1)
        if jobs.legacy(j):
            # Never overwrite inputs previously used for predictions.
            pending.discard(0)
        elif pending and 0 not in j["completed"]:
            pending.add(0)
        plan = sorted(pending)
        if not plan:
            return {"error": "Selecione uma camada ainda não concluída."}, 400
        resume = remote_inference.unfinished(db, j.get("history_run"))
        if resume and plan != [l for l in j["plan"] if l not in j["completed"]]:
            return {"error": "Retome as camadas pendentes desta análise."}, 409
        j.update(
            column=column,
            state="running",
            plan=plan,
            history_run=j["history_run"] if resume else str(uuid.uuid4()) if any(plan) else None,
            history_state=None,
            layer=plan[0],
            phase="Preparando",
            eta=None,
            rate=0,
            error=None,
            eligible=0,
        )
        jobs.save(db, j)
        jobs.active = uid
        jobs.pause.clear()
        threading.Thread(target=jobs.run, args=(uid,), daemon=True).start()
        return j


if __name__ == "__main__":
    from waitress import create_server

    server = create_server(
        app,
        host=os.getenv("RADAR_HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8765")),
        # Waitress exige um inteiro. Use a capacidade da plataforma.
        max_request_body_size=sys.maxsize,
    )

    for path in jobs.DATA.glob("?" * 32 + ".db"):
        with closing(jobs.connect(path.stem)) as db:
            j = jobs.read(db)
            if j["state"] == "running" and remote_inference.unfinished(db, j.get("history_run")) and not jobs.active:
                jobs.active = j["id"]
                threading.Thread(target=jobs.run, args=(j["id"],), daemon=True).start()
            elif j["state"] == "running":
                j["state"] = "paused"
                jobs.save(db, j)

    threading.Thread(target=inference_history.publish, args=(jobs.DATA,), daemon=True).start()
    server.run()
