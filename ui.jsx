import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Radar,
  History,
  Layers,
  LogOut,
  UploadCloud,
  FileSpreadsheet,
  ArrowRight,
  Check,
  Play,
  Download,
  Pause,
  ChartColumn,
  UserRound,
  LockKeyhole,
  Eye,
  EyeOff,
  Plus,
  ChevronRight,
  Info,
} from "lucide-react";
import "./style.css";

const layers = [
  "",
  "Detecção de ódio",
  "Tipos de ódio",
  "Intensidade",
  "Ambivalência discursiva",
];
const desc = [
  "",
  "Classifica em hate ou não hate",
  "Identifica até 10 categorias por texto",
  "Estima o nível de N1 a N5 · Revisão humana",
  "Avalia 5 dimensões · Experimental",
];
const labels = {
  hate: "Hate",
  nao_hate: "Não hate",
  empty: "Sem texto",
  ageism: "Etarismo",
  aporophobia: "Aporofobia",
  body_shame: "Discriminação corporal",
  capacitism: "Capacitismo",
  lgbtphobia: "LGBTfobia",
  political: "Político",
  racism: "Racismo",
  religious_intolerance: "Intolerância religiosa",
  sexism: "Sexismo",
  xenophobia: "Xenofobia",
  none: "Sem rótulo positivo",
  authoritarianism: "Autoritarismo",
  dehumanization: "Desumanização",
  factualization: "Factualização",
  social_dominance: "Dominância social",
  revictimization: "Revitimização",
  ABSTAIN: "Abstenção",
  PENDING: "Revisão pendente",
  CANDIDATE_AUTO: "Candidato automático",
  EXPERIMENTAL: "Sem abstenção",
  EXPERIMENTAL_WITH_ABSTENTION: "Com abstenção",
};
const states = {
  ready: "Importado",
  running: "Em andamento",
  paused: "Pausada",
  done: "Concluída",
  error: "Interrompida",
};
const num = (n) => n.toLocaleString("pt-BR");
const duration = (s) =>
  s == null
    ? "Calculando…"
    : s < 60
      ? s + " s"
      : s < 3600
        ? Math.floor(s / 60) + " min " + (s % 60) + " s"
        : Math.floor(s / 3600) + " h " + Math.floor((s % 3600) / 60) + " min";
async function api(path, body, method) {
  const file = body instanceof FormData;
  const r = await fetch("/api/" + path, {
    method: method || (body ? "POST" : "GET"),
    headers: {
      "X-Radar": "1",
      ...(!file && body ? { "Content-Type": "application/json" } : {}),
    },
    body: file ? body : JSON.stringify(body),
  });
  if (r.status === 401 && path !== "session") location.reload();
  if (!r.ok)
    throw Error(
      (await r.json().catch(() => ({}))).error ||
        (r.status === 413
          ? "Arquivo maior que 512 MB."
          : "Não foi possível concluir a operação."),
    );
  return r.json();
}
const Brand = () => (
  <div className="brand">
    <Radar size={34} strokeWidth={2.2} />
    Radar Ódio
  </div>
);
function Login({ setup, setAuth }) {
  const [show, toggle] = useState(false),
    [error, fail] = useState(""),
    [busy, set] = useState(false);
  async function submit(e) {
    e.preventDefault();
    set(true);
    try {
      setAuth(
        await api("session", {
          setup,
          ...Object.fromEntries(new FormData(e.target)),
        }),
      );
    } catch (e) {
      fail(e.message);
    } finally {
      set(false);
    }
  }
  return (
    <main className="login">
      <section className="art">
        <Brand />
        <div className="orbit">
          {Array.from({ length: 10 }, (_, i) => (
            <i key={i} style={{ inset: i * 4.6 + "%" }} />
          ))}
          <div className="beam" />
          {[
            [23, 35],
            [58, 28],
            [78, 52],
            [63, 66],
            [42, 44],
            [39, 76],
            [54, 15],
            [70, 36],
            [15, 60],
            [50, 50],
          ].map(([x, y], i) => (
            <b key={i} style={{ left: x + "%", top: y + "%" }} />
          ))}
        </div>
        <div className="caption">
          <small>PLATAFORMA DE PESQUISA</small>
          <h1>
            Análise de discurso
            <br />
            de ódio
          </h1>
          <p>
            Da detecção à ambivalência discursiva, em quatro camadas de análise.
          </p>
        </div>
      </section>
      <section className="access">
        <form onSubmit={submit}>
          <Brand />
          <h1>{setup ? "Crie seu acesso" : "Entrar no Radar"}</h1>
          <p>
            {setup
              ? "Defina o usuário e a senha desta instalação local."
              : "Use suas credenciais para acessar as análises."}
          </p>
          <label>
            Usuário
            <div className="input">
              <UserRound />
              <input
                name="user"
                autoComplete="username"
                placeholder="Seu usuário"
                required
                minLength={2}
                maxLength={60}
              />
            </div>
          </label>
          <label>
            Senha
            <div className="input">
              <LockKeyhole />
              <input
                type={show ? "text" : "password"}
                autoComplete={setup ? "new-password" : "current-password"}
                name="password"
                placeholder={setup ? "Mínimo de 10 caracteres" : "Sua senha"}
                required
                minLength={setup ? 10 : 1}
              />
              <button
                type="button"
                aria-label="Mostrar ou ocultar senha"
                onClick={() => toggle(!show)}
              >
                {show ? <EyeOff /> : <Eye />}
              </button>
            </div>
          </label>
          {error && <p role="alert">{error}</p>}
          <button className="primary" disabled={busy}>
            {setup ? "Criar acesso" : "Entrar"}
            <ArrowRight />
          </button>
        </form>
      </section>
    </main>
  );
}
function Stats({ job }) {
  return (
    <section className="panel metrics">
      <h2>
        <ChartColumn />
        Resultados por camada
      </h2>
      <div className="grid">
        {Object.entries(job.stats).map(([l, s]) => {
          const c = s.counts,
            base = s.n - (c.empty || 0),
            keys =
              l == 1
                ? ["hate", "nao_hate"]
                : l == 3
                  ? ["N1", "N2", "N3", "N4", "N5", "ABSTAIN"]
                  : Object.keys(c)
                      .filter((k) => !k.startsWith("EXPERIMENTAL"))
                      .sort((a, b) => c[b] - c[a]);
          return (
            <article key={l}>
              <h3>
                {l}. {layers[l]}
              </h3>
              <p>
                {num(base)} textos avaliados{" "}
                {l == 1
                  ? " · " + num(c.empty || 0) + " sem texto"
                  : l == 3
                    ? " · " + num(c.PENDING || 0) + " para revisão"
                    : l == 4
                      ? " · Experimental · " +
                        num(c.EXPERIMENTAL_WITH_ABSTENTION || 0) +
                        " com abstenção"
                      : " · Múltiplos rótulos possíveis"}
              </p>
              {base === 0 ? (
                <p>Sem textos avaliados nesta camada.</p>
              ) : (
                keys.map((k) => {
                  const pct = (100 * (c[k] || 0)) / base;
                  return (
                    <div className="metric" key={k}>
                      <div>
                        {labels[k] || k}
                        <strong>
                          {num(c[k] || 0)} ·{" "}
                          {pct.toLocaleString("pt-BR", {
                            maximumFractionDigits: 1,
                          })}
                          %
                        </strong>
                      </div>
                      <progress max="100" value={pct} />
                    </div>
                  );
                })
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}
function Workspace({ user, setAuth }) {
  const [j, setJ] = useState(null),
    [history, list] = useState(null),
    [col, column] = useState(""),
    [plan, select] = useState([1]),
    [error, fail] = useState(""),
    [busy, set] = useState(false),
    [stopping, stop] = useState(false);
  const running = j?.state === "running",
    done = j?.completed || [],
    path = "jobs/" + j?.id;
  async function act(fn) {
    fail("");
    set(true);
    try {
      await fn();
    } catch (e) {
      fail(e.message);
    } finally {
      set(false);
    }
  }
  function open(item) {
    setJ(item);
    list(null);
    fail("");
    stop(false);
    column(item?.column ?? "");
    select(
      !item || item.state === "ready"
        ? [1]
        : item.plan.filter((l) => !item.completed.includes(l)),
    );
  }
  useEffect(() => {
    if (!running) return;
    let live = true;
    const timer = setInterval(async () => {
      try {
        const next = await api(path);
        if (live) {
          setJ(next);
          fail("");
          if (next.state !== "running") open(next);
        }
      } catch {
        if (live) fail("Reconectando ao servidor…");
      }
    }, 1500);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [path, running]);
  function upload(f) {
    if (!f || busy || j) return;
    const form = new FormData();
    form.append("file", f);
    act(async () => open(await api("jobs", form)));
  }
  const count = j?.stats[j.layer]?.n || 0,
    pct = j?.eligible ? Math.floor((100 * count) / j.eligible) : 0;
  const canStart = j && col !== "" && plan.length > 0 && !busy;
  return (
    <>
      <header>
        <div className="wrap">
          <Brand />
          <nav>
            <button
              className={!history ? "active" : ""}
              onClick={() => list(null)}
            >
              <Layers />
              Análise
            </button>
            <button
              className={history ? "active" : ""}
              onClick={() => act(async () => list(await api("jobs")))}
            >
              <History />
              Histórico
            </button>
          </nav>
          <div className="profile">
            <b>{user[0].toUpperCase()}</b>
            <span>{user}</span>
            <button
              title="Sair"
              onClick={() =>
                act(async () =>
                  setAuth(await api("session", undefined, "DELETE")),
                )
              }
            >
              <LogOut />
            </button>
          </div>
        </div>
      </header>
      <main className="wrap">
        <div className="heading">
          <div>
            <h1>
              {history
                ? "Histórico de análises"
                : j
                  ? "Análise de textos"
                  : "Nova análise"}
            </h1>
            <p>
              {history
                ? "Abra um arquivo para acompanhar a análise ou adicionar camadas."
                : "Importe um CSV, escolha a coluna de texto e configure as camadas."}
            </p>
          </div>
          {(j || history) && (
            <button className="outline" onClick={() => open(null)}>
              <Plus />
              Nova análise
            </button>
          )}
        </div>
        {error && <p role="alert">{error}</p>}
        {history ? (
          <section className="panel">
            {!history.length && <p>Nenhum arquivo importado.</p>}
            {history.map((item) => (
              <button
                className="row"
                key={item.id}
                onClick={() =>
                  act(async () => open(await api("jobs/" + item.id)))
                }
              >
                <FileSpreadsheet />
                <strong>{item.name}</strong>
                {num(item.total)} linhas · {item.completed.length}/4 camadas{" "}
                <span>{states[item.state]}</span>
                <ChevronRight />
              </button>
            ))}
          </section>
        ) : (
          <>
            <div className="grid">
              <section className="panel">
                <h2>
                  <span>1</span>Dados de entrada
                </h2>
                {!j ? (
                  <label
                    className="drop"
                    onDragOver={(e) => e.preventDefault()}
                    onDrop={(e) => {
                      e.preventDefault();
                      upload(e.dataTransfer.files[0]);
                    }}
                  >
                    <input
                      type="file"
                      accept=".csv"
                      disabled={busy}
                      onChange={(e) => upload(e.target.files[0])}
                    />
                    <UploadCloud />
                    <strong>
                      {busy ? "Importando…" : "Arraste seu arquivo CSV aqui"}
                    </strong>
                    <p>
                      ou <u>selecione no computador</u>
                    </p>
                    <small>CSV de até 512 MB</small>
                  </label>
                ) : (
                  <div className="file">
                    <FileSpreadsheet />
                    <div>
                      <strong>{j.name}</strong>
                      <p>
                        {num(j.total)} linhas · {j.headers.length} colunas
                      </p>
                    </div>
                    <Check />
                  </div>
                )}
                <label>
                  Coluna de texto
                  <select
                    disabled={!j || j.column !== null}
                    value={col}
                    onChange={(e) => column(Number(e.target.value))}
                  >
                    <option disabled value="">
                      {j
                        ? "Selecione uma coluna"
                        : "Importe um arquivo primeiro"}
                    </option>
                    {j?.headers.map((h, i) => (
                      <option key={i} value={i}>
                        {h}
                      </option>
                    ))}
                  </select>
                </label>
                {col !== "" ? (
                  <div className="preview">
                    <small>Prévia da coluna</small>
                    {j.preview.map((r, i) => (
                      <div key={i}>{r[col] || "—"}</div>
                    ))}
                  </div>
                ) : (
                  <p className="note">
                    <Info />A primeira linha deve conter os nomes das colunas.
                  </p>
                )}
              </section>
              <section className="panel">
                <h2>
                  <span>2</span>Camadas de análise
                </h2>
                {[1, 2, 3, 4].map((l) => (
                  <button
                    key={l}
                    className="layer"
                    role="switch"
                    aria-checked={done.includes(l) || plan.includes(l)}
                    disabled={l === 1 || running || done.includes(l)}
                    onClick={() =>
                      select(
                        plan.includes(l)
                          ? plan.filter((x) => x !== l)
                          : [...plan, l],
                      )
                    }
                  >
                    <div>
                      <strong>
                        <span className="idx">C{l}</span>
                        {layers[l]}
                      </strong>
                      <small>{desc[l]}</small>
                    </div>
                    {done.includes(l) ? <Check color="#12856c" /> : <i />}
                  </button>
                ))}
                <p className="note">
                  <Info />
                  As camadas 2 a 4 analisam apenas os textos classificados como
                  hate na camada 1.
                </p>
              </section>
            </div>
            <section className="panel actions">
              {running ? (
                <div className="progress">
                  <strong>
                    {j.phase} · Camada {j.layer} · {layers[j.layer]} · {pct}%
                  </strong>
                  <progress max="100" value={pct} />
                  <small>
                    {num(count)} de {num(j.eligible)} linhas ·{" "}
                    {j.rate.toLocaleString("pt-BR", {
                      maximumFractionDigits: 2,
                    })}{" "}
                    linhas/s · Tempo restante nesta camada: {duration(j.eta)}
                  </small>
                </div>
              ) : (
                <div>
                  <strong>
                    {j && j.state !== "ready"
                      ? states[j.state]
                      : plan.length === 1
                        ? "1 camada selecionada"
                        : plan.length + " camadas selecionadas"}
                  </strong>
                  <p>
                    {done.length
                      ? done.length +
                        " de 4 camadas concluídas. Os resultados ficam salvos no histórico."
                      : "As colunas originais serão preservadas no CSV."}
                  </p>
                </div>
              )}
              {running ? (
                <button
                  className="outline"
                  disabled={stopping}
                  onClick={() =>
                    act(async () => {
                      await api(path, { pause: true });
                      stop(true);
                    })
                  }
                >
                  <Pause />
                  {stopping ? "Pausando…" : "Pausar"}
                </button>
              ) : (
                <div className="buttons">
                  {done.length > 0 && (
                    <a className="outline" href={"/api/" + path + "?csv"}>
                      <Download />
                      Baixar CSV
                    </a>
                  )}
                  {done.length < 4 && (
                    <button
                      disabled={!canStart}
                      className="primary"
                      onClick={() =>
                        act(async () =>
                          open(await api(path, { column: col, layers: plan })),
                        )
                      }
                    >
                      <Play />
                      {j?.state === "paused"
                        ? "Retomar análise"
                        : done.length
                          ? "Executar camadas"
                          : "Iniciar análise"}
                    </button>
                  )}
                </div>
              )}
            </section>
            {j?.error && <p role="alert">{j.error}</p>}
            {j && Object.keys(j.stats).length > 0 && <Stats job={j} />}
          </>
        )}
      </main>
    </>
  );
}
function App() {
  const [auth, setAuth] = useState(null);
  useEffect(() => {
    api("session")
      .then(setAuth)
      .catch(() => setAuth({}));
  }, []);
  return !auth ? null : auth.user ? (
    <Workspace user={auth.user} setAuth={setAuth} />
  ) : (
    <Login setup={auth.setup} setAuth={setAuth} />
  );
}
createRoot(document.getElementById("root")).render(<App />);
