import React, { useEffect, useRef, useState } from "react";
import { Check, ChevronLeft, ChevronRight, Table2, X } from "lucide-react";

export default function CsvPreview({ job, column, choose, api, num }) {
  const [start, setStart] = useState(1);
  const [page, setPage] = useState(null);
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const scroll = useRef(null);
  const selected = column !== "";
  const locked = job.column !== null;
  const saved = job.completed.includes(0) || job.completed.includes(1);
  const url =
    "jobs/" +
    job.id +
    "?preview=" +
    start +
    (selected ? "&column=" + column : "") +
    (saved ? "&stored=1" : "");
  const rows = page?.url === url ? page.rows : null;
  const last = Math.floor((job.total - 1) / 6) * 6 + 1;
  useEffect(() => {
    let live = true;
    setError(false);
    setDetail(null);
    api(url)
      .then((data) => {
        if (live) setPage({ url, rows: data.rows, output: data.output });
      })
      .catch(() => {
        if (live) setError(true);
      });
    return () => {
      live = false;
    };
  }, [url, retry]);
  useEffect(() => {
    if (scroll.current) scroll.current.scrollLeft = 0;
  }, [column]);
  const priority = [
    "texto",
    "text",
    "text_raw",
    "tipo",
    "author",
    "autor",
    "channel_title",
    "title",
    "published_at",
  ];
  const order = [
    ...new Set([
      ...(selected ? [column, -1] : []),
      ...priority
        .map((name) => job.headers.findIndex((h) => h.toLowerCase() === name))
        .filter((i) => i >= 0),
      ...job.headers.keys(),
    ]),
  ];
  const skipped = rows?.filter((r) => r.empty).length;
  return (
    <section className="panel csv-preview" aria-label="Prévia do CSV">
      <div className="preview-head">
        <h2>
          <Table2 />
          Prévia do CSV
        </h2>
        <div className="paging">
          <span aria-live="polite">
            {num(start)}–{num(Math.min(start + 5, job.total))} de{" "}
            {num(job.total)}
          </span>
          <button
            aria-label="Linhas anteriores"
            disabled={start === 1}
            onClick={() => setStart(start - 6)}
          >
            <ChevronLeft />
          </button>
          <button
            aria-label="Próximas linhas"
            disabled={start === last}
            onClick={() => setStart(start + 6)}
          >
            <ChevronRight />
          </button>
        </div>
      </div>
      <p className="preview-help">
        {selected ? (
          <>
            Origem <b>{job.headers[column]}</b>.{" "}
            {saved
              ? "Os modelos usam o texto normalizado salvo."
              : "A prévia mostra como a C0 vai preparar o texto."}{" "}
            Clique no original para comparar.
          </>
        ) : (
          "Clique no nome de uma coluna para escolher o conteúdo que o modelo vai avaliar."
        )}
      </p>
      {error ? (
        <p role="alert">
          Não foi possível carregar a prévia.{" "}
          <button onClick={() => setRetry(retry + 1)}>Tentar novamente</button>
        </p>
      ) : !rows ? (
        <p role="status">Carregando linhas…</p>
      ) : (
        <>
          <div
            className="table-scroll"
            ref={scroll}
            tabIndex={0}
            role="region"
            aria-label="Dados do CSV com rolagem horizontal"
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">Linha</th>
                  {order.map((i) =>
                    i === -1 ? (
                      <th key={i} scope="col" className="normalized-col">
                        {page.output}{" "}
                        <small>{saved ? "Salvo" : "Prévia"}</small>
                      </th>
                    ) : (
                      <th
                        key={i}
                        scope="col"
                        className={i === column ? "chosen" : ""}
                      >
                        <button
                          title={job.headers[i]}
                          disabled={locked}
                          aria-pressed={i === column}
                          onClick={() => choose(i)}
                        >
                          {i === column && <Check />}
                          <span>{job.headers[i]}</span>
                        </button>
                      </th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <th scope="row">{num(row.id)}</th>
                    {order.map((i) =>
                      i === -1 ? (
                        <td className="normalized-col" key={i}>
                          <span>
                            {row.empty ? "—" : row.normalized.slice(0, 240)}
                          </span>
                        </td>
                      ) : (
                        <td key={i} className={i === column ? "chosen" : ""}>
                          {i === column ? (
                            <button
                              className="inspect-text"
                              aria-expanded={detail === row}
                              onClick={() =>
                                setDetail(detail === row ? null : row)
                              }
                            >
                              <span>{row.cells[i].trim() || "Sem texto"}</span>
                              {row.empty && <small>Ignorada</small>}
                              <ChevronRight />
                            </button>
                          ) : (
                            <span title={row.cells[i]}>
                              {row.cells[i] || "—"}
                            </span>
                          )}
                        </td>
                      ),
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {selected && detail && rows.includes(detail) && (
            <div className="text-compare">
              <button
                aria-label="Fechar comparação"
                onClick={() => setDetail(null)}
              >
                <X />
              </button>
              <div>
                <strong>Original · Linha {num(detail.id)}</strong>
                <p>{detail.original || "Sem texto"}</p>
              </div>
              <div>
                <strong>Após a normalização</strong>
                <p>
                  {detail.empty
                    ? "Linha ignorada porque ficou sem texto."
                    : detail.normalized}
                </p>
              </div>
            </div>
          )}
          <div className="preview-foot">
            <small>
              {selected
                ? num(rows.length - skipped) +
                  " de " +
                  rows.length +
                  " linhas visíveis com texto após a normalização."
                : "Todas as " +
                  job.headers.length +
                  " colunas estão disponíveis."}{" "}
              A análise percorre o arquivo inteiro.
            </small>
            {last > 1 && (
              <button onClick={() => setStart(start === last ? 1 : last)}>
                {start === last ? "Primeiras linhas" : "Últimas linhas"}
              </button>
            )}
          </div>
        </>
      )}
    </section>
  );
}
