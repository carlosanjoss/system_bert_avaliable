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
  Table2,
  ChevronLeft,
  ChevronsLeft,
  ChevronsRight,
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
import CsvPreview from "./CsvPreview";

const layers = [
  "Normalização e anonimização",
  "Detecção de ódio",
  "Tipos de ódio",
  "Intensidade",
  "Ambivalência discursiva",
];
const desc = [
  "Cria text_normalized sem carregar modelos",
  "Classifica em hate ou não hate",
  "Avalia 10 categorias e permite múltiplos rótulos",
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
  none: "Nenhuma dimensão ativa",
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
  const r = await fetch("/api/" + path, {
    method: method || (body ? "POST" : "GET"),
    headers: {
      "X-Radar": "1",
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: JSON.stringify(body),
  });
  if (r.status === 401 && path !== "session") location.reload();
  if (!r.ok)
    throw Error(
      (await r.json().catch(() => ({}))).error ||
        "Não foi possível concluir a operação.",
    );
  return r.json();
}
function sendCsv(file, progress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const form = new FormData();
    form.append("file", file);
    xhr.open("POST", "/api/jobs");
    xhr.setRequestHeader("X-Radar", "1");
    xhr.responseType = "json";
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable)
        progress(Math.floor((100 * event.loaded) / event.total));
    };
    xhr.upload.onload = () => progress(100);
    xhr.onload = () => {
      if (xhr.status === 401) location.reload();
      if (xhr.status === 200 && xhr.response?.id) resolve(xhr.response);
      else
        reject(
          Error(
            xhr.response?.error ||
              (xhr.status === 413
                ? "O servidor recusou o tamanho do arquivo. Confira os limites do proxy."
                : "Não foi possível importar o CSV."),
          ),
        );
    };
    xhr.onerror = () =>
      reject(
        Error("Conexão interrompida. Confira o servidor e o espaço em disco."),
      );
    xhr.send(form);
  });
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
function NormalizationStats({ stat }) {
  const entries = [
    ["changed", "Modificados"],
    ["unchanged", "Inalterados"],
    ["empty", "Sem texto · fora do CSV"],
    ["USER", "Menções"],
    ["URL", "Links"],
    ["EMAIL", "E-mails"],
    ["PHONE", "Telefones"],
    ["ID", "CPFs"],
  ];
  return (
    <article className="norm-stats">
      <h3>C0 · {layers[0]}</h3>
      <p>
        {num(stat.n)} linhas processadas · Tempo ativo{" "}
        {stat.seconds < 1 ? "< 1 s" : duration(Math.floor(stat.seconds))}
      </p>
      <div className="norm-groups">
        {[entries.slice(0, 3), entries.slice(3)].map((group, i) => (
          <div key={i}>
            <strong>
              {i ? "Marcadores inseridos" : "Situação das linhas"}
            </strong>
            <dl>
              {group.map(([key, name]) => (
                <div key={key}>
                  <dt>{name}</dt>
                  <dd>{num(stat.counts[key] || 0)}</dd>
                </div>
              ))}
            </dl>
          </div>
        ))}
      </div>
      <small>
        As substituições incluem conversões de marcadores antigos. Uma linha
        pode ter várias substituições.
      </small>
    </article>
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
          if (l === "0") return <NormalizationStats key={l} stat={s} />;
          const c = s.counts,
            base = s.n - (c.empty || 0),
            keys =
              l == 1
                ? ["hate", "nao_hate"]
                : l == 3
                  ? ["N1", "N2", "N3", "N4", "N5", "ABSTAIN"]
                  : Object.keys(c)
                      .filter((k) => !k.startsWith("EXPERIMENTAL") && !(l == 2 && k === "none"))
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
function Results({ job, path }) {
  const [cursor, go] = useState({ start: 1 });
  const [page, setPage] = useState(null);
  const [error, setError] = useState(false);
  const [expanded, expand] = useState(null);
  useEffect(() => {
    let live = true;
    setPage(null);
    setError(false);
    expand(null);
    api(path + "?results=" + cursor.start + (cursor.back ? "&back=1" : ""))
      .then(data => { if (live) setPage(data); })
      .catch(() => { if (live) setError(true); });
    return () => { live = false; };
  }, [path, cursor]);
  const priority = ["text_normalized", "binary_label", "hate_probability",
    "multilabel_labels", "layer3_label", "layer4_labels"];
  const order = page ? [...new Set([
    job.column,
    ...priority.filter(k => page.fields.includes(k))
      .map(k => job.headers.length + page.fields.indexOf(k)),
    ...page.fields.map((_, i) => job.headers.length + i),
    ...job.headers.keys(),
  ])] : [];
  const rows = page?.rows;
  return (
    <section className="panel results" aria-label="Dados avaliados">
      <div className="preview-head">
        <h2><Table2 />Dados avaliados</h2>
        <a className="primary" href={"/api/" + path + "?csv"}>
          <Download />Baixar CSV
        </a>
      </div>
      <p className="preview-help">
        Camadas concluídas · {job.completed.map(l => "C" + l).join(", ")}
        {page && " · " + num(page.headers.length) + " colunas"}
        {" · "}O download inclui todas as páginas.
      </p>
      {error ? (
        <p role="alert">Não foi possível carregar os resultados.{" "}
          <button onClick={() => go({...cursor})}>Tentar novamente</button>
        </p>
      ) : !page ? <p role="status">Carregando resultados…</p>
        : !rows.length ? <p>Não há linhas com texto para exibir.</p> : (
        <>
          <div className="preview-head results-tools">
            <form onSubmit={event => {
              event.preventDefault();
              go({ start: Number(event.currentTarget.elements.line.value) });
            }}>
              <label>Ir à linha original
                <input name="line" type="number" min="1" max={job.total} required
                  placeholder={String(rows[0].id)} />
              </label>
              <button type="submit">Ir</button>
            </form>
            <div className="paging">
              <span aria-live="polite">
                Linhas {num(rows[0].id)}–{num(rows.at(-1).id)}
              </span>
              <button aria-label="Primeiros resultados" disabled={!page.previous}
                onClick={() => go({start: 1})}><ChevronsLeft /></button>
              <button aria-label="Resultados anteriores" disabled={!page.previous}
                onClick={() => go({start: page.previous, back: true})}><ChevronLeft /></button>
              <button aria-label="Próximos resultados" disabled={!page.next}
                onClick={() => go({start: page.next})}><ChevronRight /></button>
              <button aria-label="Últimos resultados" disabled={!page.next}
                onClick={() => go({start: job.total, back: true})}><ChevronsRight /></button>
            </div>
          </div>
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Tabela de resultados">
            <table>
              <thead><tr>
                <th scope="col">Linha</th>
                {order.map(i => <th key={i} scope="col"
                  className={i >= job.headers.length ? "generated" : ""}>
                  {page.headers[i]}
                </th>)}
              </tr></thead>
              <tbody>
                {rows.map(({id, cells}) => (
                  <tr key={id} className={expanded === id ? "expanded" : ""}
                    onClick={() => expand(expanded === id ? null : id)}>
                    <th scope="row">
                      <button aria-expanded={expanded === id} aria-label={"Detalhes da linha " + id}>
                        <ChevronRight />{num(id)}
                      </button>
                    </th>
                    {order.map(i => <td key={i}><span>{cells[i] || "—"}</span></td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="preview-help">Clique em uma linha para ler o conteúdo completo.
            {" "}Role para o lado para ver as demais colunas. Linhas sem texto ficam fora da tabela.</p>
        </>
      )}
    </section>
  );
}
function Workspace({ user, setAuth }) {
  const [j, setJ] = useState(null),
    [history, list] = useState(null),
    [col, column] = useState(""),
    [plan, select] = useState([0, 1]),
    [error, fail] = useState(""),
    [busy, set] = useState(false),
    [stopping, stop] = useState(false),
    [sent, setSent] = useState(null);
  const running = j?.state === "running",
    done = j?.completed || [],
    legacy = !!j?.stats["1"] && !j.stats["0"],
    layerCount = legacy ? 4 : 5,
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
    const suggested = item?.headers.findIndex(
      (h) => h.trim().toLowerCase() === "texto",
    );
    column(item?.column ?? (suggested >= 0 ? suggested : ""));
    select(
      !item || item.state === "ready"
        ? [0, 1]
        : item.plan.filter((l) => !item.completed.includes(l)),
    );
  }
  function toggleLayer(l) {
    if (plan.includes(l)) {
      select(plan.filter((n) => n !== l && (l !== 1 || n === 0)));
    } else {
      const next = new Set([...plan, l]);
      if (l >= 2 && !done.includes(1)) next.add(1);
      if (!legacy && !done.includes(0)) next.add(0);
      select([...next].sort());
    }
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
    if (!f || busy || j || sent !== null) return;
    if (!/\.csv$/i.test(f.name)) return fail("Selecione um arquivo CSV.");
    setSent(0);
    act(async () => {
      try {
        open(await sendCsv(f, setSent));
      } finally {
        setSent(null);
      }
    });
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
                {num(item.total)} linhas · {item.completed.length}/
                {item.completed.includes(1) && !item.completed.includes(0)
                  ? 4
                  : 5}{" "}
                camadas <span>{states[item.state]}</span>
                <ChevronRight />
              </button>
            ))}
          </section>
        ) : (
          <>
            {j && !running && (
              <CsvPreview
                key={j.id}
                job={j}
                column={col}
                choose={column}
                api={api}
                num={num}
              />
            )}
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
                      disabled={busy || sent !== null}
                      onChange={(e) => {
                        upload(e.target.files[0]);
                        e.target.value = "";
                      }}
                    />
                    <UploadCloud />
                    {sent === null ? (
                      <>
                        <strong>Arraste seu arquivo CSV aqui</strong>
                        <p>
                          ou <u>selecione no computador</u>
                        </p>
                        <small>CSV sem limite fixo de tamanho</small>
                      </>
                    ) : (
                      <>
                        <strong role="status">
                          {sent === 100
                            ? "Importando registros…"
                            : `Enviando arquivo · ${sent}%`}
                        </strong>
                        <progress
                          style={{ width: "70%" }}
                          aria-label="Envio do CSV"
                          max={100}
                          value={sent === 100 ? undefined : sent}
                        />
                        <small>Mantenha a página aberta até concluir.</small>
                      </>
                    )}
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
                  Coluna de origem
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
                <p className="note">
                  <Info />
                  {!j
                    ? "A primeira linha deve conter os nomes das colunas."
                    : "As colunas originais permanecem no CSV. A normalização não garante anonimato completo."}
                </p>
                {j && !legacy && (
                  <div className="auto-route">
                    <strong>Entrada automática dos modelos</strong>
                    <div>
                      <span>
                        {col === "" ? "Coluna de origem" : j.headers[col]}
                      </span>
                      <ArrowRight />
                      <b>{j.normalized_header || "text_normalized"}</b>
                    </div>
                    <p>
                      {done.includes(0)
                        ? "C0 concluída. As próximas camadas reutilizam o texto salvo."
                        : "A C0 prepara os textos e as camadas selecionadas continuam em sequência."}
                    </p>
                  </div>
                )}
              </section>
              <section className="panel">
                <h2>
                  <span>2</span>Camadas de análise
                </h2>
                {!legacy && !done.includes(0) && !running && (
                  <div className="presets">
                    <button
                      aria-pressed={plan.length === 1 && plan.includes(0)}
                      onClick={() => select([0])}
                    >
                      Só normalizar
                    </button>
                    <button
                      aria-pressed={plan.length === 5}
                      onClick={() => select([0, 1, 2, 3, 4])}
                    >
                      Todas as camadas
                    </button>
                  </div>
                )}
                {(legacy ? [1, 2, 3, 4] : [0, 1, 2, 3, 4]).map((l) => (
                  <button
                    key={l}
                    className="layer"
                    role="switch"
                    aria-checked={done.includes(l) || plan.includes(l)}
                    disabled={l === 0 || running || done.includes(l)}
                    onClick={() => toggleLayer(l)}
                  >
                    <div>
                      <strong>
                        <span className="idx">C{l}</span>
                        {layers[l]}
                      </strong>
                      <small>
                        {l === 0 && j?.normalized_header
                          ? "Cria " +
                            j.normalized_header +
                            " sem carregar modelos"
                          : desc[l]}
                      </small>
                    </div>
                    {done.includes(l) ? <Check color="#12856c" /> : <i />}
                  </button>
                ))}
                <p className="note">
                  <Info />
                  {legacy
                    ? "Análise anterior à C0. A normalização original foi mantida. "
                    : ""}
                  Ativar C2, C3 ou C4 inclui a C1 automaticamente. Apenas textos
                  classificados como hate seguem para essas camadas.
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
                        " de " +
                        layerCount +
                        " camadas concluídas. " +
                        (done.includes(0)
                          ? num(j.total - (j.stats["0"].counts.empty || 0)) +
                            " linhas com texto no CSV."
                          : "Os resultados ficam salvos no histórico.")
                      : "O CSV mantém todas as colunas e exclui linhas sem texto após a C0."}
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
                  {done.length < layerCount && (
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
                        : plan.length === 1 && plan[0] === 0
                          ? "Normalizar CSV"
                          : done.length
                            ? "Executar camadas"
                            : "Iniciar análise"}
                    </button>
                  )}
                </div>
              )}
            </section>
            {running && (
              <CsvPreview
                key={j.id}
                job={j}
                column={col}
                choose={column}
                api={api}
                num={num}
              />
            )}
            {j?.error && <p role="alert">{j.error}</p>}
            {j && Object.keys(j.stats).length > 0 && <Stats job={j} />}
            {j && !running && done.length > 0 && (
              <Results key={j.id + "-" + done.join("-")} job={j} path={path} />
            )}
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
