import { type FormEvent, useState } from "react";
import { Link, useParams } from "react-router";
import {
  call,
  type Counts,
  dataChanged,
  type HeldRow,
  type Import,
  type ImportRow,
  post,
  useAction,
  useLoad,
} from "../api";
import { PageHead, useBook, useDated } from "../book";
import { count, day } from "../format";
import { Raw } from "../working";
import { Confirm, Failed, Field, Loading, Problem, useTitle } from "../ui";

export const STATUS: Record<keyof Counts, string> = {
  ok: "Counted",
  held: "Held back",
  ignored: "Not a holding or trade",
  duplicate: "Already imported",
  dismissed: "Dismissed",
};

export const FIELD: Record<string, string> = {
  symbol: "Symbol",
  quantity: "Quantity",
  price: "Price",
  value: "Value",
  average_cost: "Average cost",
  total_cost: "Total cost",
  account: "Account",
  sector: "Sector",
  description: "Description",
  date: "Date",
  action: "Action",
  trade_id: "Trade number",
  order_id: "Order number",
};

export function tally(counts: Counts): string {
  return (Object.keys(STATUS) as (keyof Counts)[])
    .filter((s) => counts[s])
    .map((s) => `${counts[s]} ${STATUS[s].toLowerCase()}`)
    .join(", ");
}

export function FilesPage() {
  const { base, mine, to, overview } = useBook();
  useTitle("Files");
  const { data, error, reload } = useLoad<Import[]>(`${base}/imports`);
  const { run, error: failed } = useAction();
  if (error) return <Failed error={error} retry={reload} />;
  if (!data) return <Loading what="files" />;
  return (
    <>
      <PageHead title="Files">
        {mine && (
          <Link className="button" to="/book/import">
            Import a file
          </Link>
        )}
      </PageHead>
      {overview.held > 0 && (
        <p className="notice">
          {count(overview.held, "row")} held back. <Link to={to("/held")}>{mine ? "Look at them" : "See why"}</Link>
        </p>
      )}
      <Problem text={failed} />
      {data.length === 0 && <p>No files yet. Export a CSV from your broker and import it here.</p>}
      {data.length > 0 && (
        <div className="panel">
          <table className="ledger files">
            <thead>
              <tr>
                <th scope="col">File</th>
                <th scope="col">Covers</th>
                <th scope="col" className="narrow-hide">
                  Accounts
                </th>
                <th scope="col" className="narrow-hide">
                  Lines
                </th>
                {mine && <td />}
              </tr>
            </thead>
            <tbody>
              {data.map((file) => (
                <tr key={file.id} className="file">
                  <th scope="row">
                    <Link to={to(`/files/${file.id}`)}>{file.filename}</Link>
                  </th>
                  <td>
                    {file.kind === "trades" ? "Trades to " : ""}
                    {day(file.as_of)}
                  </td>
                  <td className="narrow-hide">{file.accounts.join(", ")}</td>
                  <td className="narrow-hide">{tally(file.counts)}</td>
                  {mine && (
                    <td className="number">
                      <Confirm
                        sure="Take this file and its rows out?"
                        onYes={() =>
                          void run(async () => {
                            await call("DELETE", `/book/imports/${file.id}`);
                            dataChanged();
                          })
                        }
                      >
                        Undo import
                      </Confirm>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

export function FilePage() {
  const { id } = useParams();
  const { base, mine, to } = useBook();
  const files = useLoad<Import[]>(`${base}/imports`);
  const { data, error, reload } = useLoad<ImportRow[]>(`${base}/imports/${id}/rows`);
  const { run, error: failed } = useAction();
  const file = files.data?.find((f) => String(f.id) === id);
  useTitle(file?.filename ?? "File");
  if (error) return <Failed error={error} retry={reload} />;
  if (!data) return <Loading what="the file" />;
  return (
    <>
      <p className="back">
        <Link to={to("/files")}>All files</Link>
      </p>
      <h1>{file?.filename}</h1>
      <p className="lead">Every line, and what became of it.</p>
      <Problem text={failed} />
      <ol className="lines">
        {data.map((row) => (
          <li key={row.id} value={row.line} className={`line ${row.status}`}>
            <span className="line-number">{row.line}</span>
            <Raw text={row.text} />
            <span className="line-status">
              {STATUS[row.status]}
              {row.edited && ", after your correction"}
              {row.reason && ["held", "duplicate"].includes(row.status) && `. ${row.reason}`}
              {mine && row.status === "held" && (
                <>
                  {" "}
                  <Link to="/book/held">Fix it</Link>
                </>
              )}
              {mine && row.status === "dismissed" && (
                <>
                  {" "}
                  <button
                    type="button"
                    className="link"
                    onClick={() =>
                      void run(async () => {
                        await post(`/book/rows/${row.id}/restore`);
                        dataChanged();
                      })
                    }
                  >
                    Bring back
                  </button>
                </>
              )}
            </span>
          </li>
        ))}
      </ol>
    </>
  );
}

export function HeldPage() {
  const { mine, to } = useBook();
  useTitle("Rows held back");
  const { data, error, reload } = useLoad<HeldRow[]>(useDated("/held"));
  if (error) return <Failed error={error} retry={reload} />;
  if (!data) return <Loading what="the rows" />;
  return (
    <>
      <p className="back">
        <Link to={to("/files")}>All files</Link>
      </p>
      <h1>{data.length === 0 ? "Nothing is held back" : `${count(data.length, "row")} held back`}</h1>
      <p className="lead">
        {data.length === 0
          ? "Every row that describes this portfolio is counted."
          : "Unsum does not guess. A row that does not make sense stays out of every total until someone settles it."}
      </p>
      {data.map((row) => (
        <Held key={row.id} row={row} mine={mine} />
      ))}
    </>
  );
}

function Held({ row, mine }: { row: HeldRow; mine: boolean }) {
  const editable = Object.keys(row.fields).filter((name) => name !== "account" && name !== "description");
  const [fields, setFields] = useState(row.fields);
  const { busy, error, run } = useAction();
  const send = (accept: boolean) =>
    void run(async () => {
      const changed = Object.fromEntries(
        editable.filter((name) => fields[name] !== row.fields[name]).map((name) => [name, fields[name]]),
      );
      await call("PATCH", `/book/rows/${row.id}`, { fields: changed, accept_value: accept });
      dataChanged();
    });
  return (
    <article className="held-row">
      <p className="held-reason">{row.reason}.</p>
      <figure className="source">
        <figcaption>
          {row.file}, line {row.line}
        </figcaption>
        <Raw text={row.text} />
      </figure>
      {mine && (
        <form
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            send(false);
          }}
        >
          <div className="filters">
            {editable.map((name) => (
              <Field
                key={name}
                label={FIELD[name] ?? name}
                value={fields[name] ?? ""}
                onChange={(event) => setFields({ ...fields, [name]: event.target.value })}
              />
            ))}
          </div>
          <Problem text={error} />
          <div className="buttons">
            <button type="submit" className="button" disabled={busy}>
              Check again
            </button>
            {row.rule === "value_mismatch" && (
              <button type="button" className="button quiet" disabled={busy} onClick={() => send(true)}>
                Use quantity and price as they are
              </button>
            )}
            <button
              type="button"
              className="button quiet"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  await post(`/book/rows/${row.id}/dismiss`);
                  dataChanged();
                })
              }
            >
              Leave it out
            </button>
          </div>
        </form>
      )}
      {!mine && <p className="hint">In your own portfolio you would correct it, accept it or leave it out here.</p>}
    </article>
  );
}
