import { type DragEvent, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { type Counts, dataChanged, type Kind, post, type Preview, useAction } from "../api";
import { count } from "../format";
import { Field, Loading, Pick, Problem, useTitle } from "../ui";
import { Raw } from "../working";
import { FIELD, STATUS, tally } from "./files";

interface Choices {
  kind?: Kind;
  mapping?: Record<string, number>;
  as_of?: string;
  account: string;
}

const MAX_BYTES = 2_000_000;

export function ImportPage() {
  useTitle("Import a file");
  const [file, setFile] = useState<{ filename: string; text: string } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  const take = async (chosen: File | undefined) => {
    if (!chosen) return;
    if (chosen.size > MAX_BYTES) {
      setProblem("This file is over 2 MB. Export a shorter date range and try again.");
      return;
    }
    if (/\.(xlsx?|pdf|numbers)$/i.test(chosen.name)) {
      setProblem("Unsum reads CSV files. Open this one and save it as CSV, or export it from your broker as CSV.");
      return;
    }
    setProblem(null);
    setFile({ filename: chosen.name.slice(-200), text: await chosen.text() });
  };

  if (file) return <Review key={file.filename + file.text.length} file={file} back={() => setFile(null)} />;
  return (
    <>
      <h1>Import a file</h1>
      <Drop take={take} />
      <Problem text={problem} />
      <Paste use={(text) => setFile({ filename: "pasted.csv", text })} />
      <section>
        <h2>What works</h2>
        <p>
          Positions or trade history, saved as CSV. The file needs a symbol and a quantity for each row, and ideally a
          price. Unsum finds the columns by their names, and you can correct it before anything is saved.
        </p>
        <p>
          Keep each account to one kind of file. An account built from positions is replaced by a newer positions file.
          An account built from trades grows as you add more, and a trade that appears twice is counted once.
        </p>
      </section>
    </>
  );
}

function Drop({ take }: { take: (file: File | undefined) => void }) {
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const drag = (on: boolean) => (event: DragEvent) => {
    event.preventDefault();
    setOver(on);
  };
  return (
    <div
      className={over ? "drop over" : "drop"}
      onDragOver={drag(true)}
      onDragLeave={drag(false)}
      onDrop={(event) => {
        drag(false)(event);
        take(event.dataTransfer.files[0]);
      }}
    >
      <p>Drop a CSV file here</p>
      <button type="button" className="button" onClick={() => input.current?.click()}>
        Choose a file
      </button>
      <input
        ref={input}
        type="file"
        accept=".csv,.txt,.tsv,.xls,.xlsx,text/csv"
        className="unseen"
        aria-label="CSV file"
        tabIndex={-1}
        onChange={(event) => {
          take(event.target.files?.[0]);
          event.target.value = "";
        }}
      />
    </div>
  );
}

function Paste({ use }: { use: (text: string) => void }) {
  const [text, setText] = useState("");
  return (
    <details className="paste">
      <summary>Paste the rows instead</summary>
      <textarea
        aria-label="Rows, with column names on the first line"
        rows={6}
        placeholder={"Symbol,Quantity,Price\nAAPL,10,241.30"}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <button type="button" className="button quiet" disabled={!text.trim()} onClick={() => use(text)}>
        Read these
      </button>
    </details>
  );
}

function Review({ file, back }: { file: { filename: string; text: string }; back: () => void }) {
  const go = useNavigate();
  const [choices, setChoices] = useState<Choices>({ account: "" });
  const [preview, setPreview] = useState<Preview | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [choosing, setChoosing] = useState(false);
  const { busy, error, run } = useAction();
  const body = JSON.stringify({ ...file, ...choices });

  useEffect(() => {
    let current = true;
    const wait = setTimeout(() => {
      post<Preview>("/book/imports/preview", JSON.parse(body)).then(
        (found) => {
          if (!current) return;
          setPreview(found);
          setProblem(null);
        },
        (failure: Error) => current && setProblem(failure.message),
      );
    }, 150);
    return () => {
      current = false;
      clearTimeout(wait);
    };
  }, [body]);

  const save = () =>
    void run(async () => {
      const made = await post<{ counts: Counts }>("/book/imports", JSON.parse(body));
      dataChanged();
      go(made.counts.held ? "/book/held" : "/book");
    });

  if (!preview) {
    return (
      <>
        <h1>{file.filename}</h1>
        {problem ? <Problem text={problem} /> : <Loading what="the file" />}
        <button type="button" className="button quiet" onClick={back}>
          Choose another file
        </button>
      </>
    );
  }
  const { kind, headers, mapping, missing } = preview;
  const good = (preview.counts.ok ?? 0) + (preview.counts.held ?? 0);
  const map = (field: string, column: string) => {
    const next = { ...mapping };
    if (column === "") delete next[field];
    else next[field] = Number(column);
    setChoices({ ...choices, mapping: next });
  };
  const holds = (next: Kind) => {
    // Columns the person chose stay chosen. The rest are guessed again for the other kind of file.
    const chosen = choices.mapping;
    const used = Object.values(chosen ?? {});
    const guessed = Object.entries(preview.guessed).filter(([, column]) => !used.includes(column));
    setChoices({ ...choices, kind: next, mapping: chosen && { ...Object.fromEntries(guessed), ...chosen } });
  };
  return (
    <>
      <h1>{file.filename}</h1>
      <p className="lead">
        {missing.length > 0
          ? `Unsum could not find every column it needs. Choose one for: ${missing.map((f) => (FIELD[f] ?? f).toLowerCase()).join(", ")}.`
          : `This is how Unsum reads it: ${tally(preview.counts)}. Nothing is saved until you press Import.`}
      </p>
      <div className="filters">
        <Pick
          label="What it holds"
          value={kind}
          onChange={(event) => holds(event.target.value as Kind)}
        >
          <option value="positions">Positions on one day</option>
          <option value="trades">Trades over time</option>
        </Pick>
        <Field
          label={kind === "trades" ? "Includes trades up to" : "Positions as of"}
          type="date"
          value={choices.as_of ?? preview.as_of}
          onChange={(event) => setChoices({ ...choices, as_of: event.target.value || undefined })}
          hint={preview.as_of_found || choices.as_of ? undefined : "The file does not say, so this is today"}
        />
        {!("account" in mapping) && (
          <Field
            label="Account name"
            placeholder="Main account"
            maxLength={80}
            value={choices.account}
            onChange={(event) => setChoices({ ...choices, account: event.target.value })}
          />
        )}
      </div>
      <details
        className="mapping"
        open={choosing || missing.length > 0}
        onToggle={(event) => setChoosing(event.currentTarget.open)}
      >
        <summary>Which column is which</summary>
        <div className="filters">
          {preview.fields[kind].map((field) => (
            <Pick
              key={field}
              label={FIELD[field] ?? field}
              value={mapping[field] ?? ""}
              onChange={(event) => map(field, event.target.value)}
            >
              <option value="">{preview.required[kind].includes(field) ? "Choose" : "Not in this file"}</option>
              {headers.map((header, i) => (
                <option key={`${i}`} value={i}>
                  {header || `Column ${i + 1}`}
                </option>
              ))}
            </Pick>
          ))}
        </div>
      </details>
      <Problem text={problem ?? error} />
      <div className="buttons">
        <button type="button" className="button" disabled={busy || !good || problem !== null} onClick={save}>
          Import {count(good, "row")}
        </button>
        <button type="button" className="button quiet" onClick={back}>
          Choose another file
        </button>
      </div>
      <ol className="lines">
        {preview.rows.map((row) => (
          <li key={row.line} className={`line ${row.status}`}>
            <span className="line-number">{row.line}</span>
            <Raw text={row.text} />
            <span className="line-status">
              {STATUS[row.status]}
              {row.status === "held" && `. ${row.reason}`}
            </span>
          </li>
        ))}
      </ol>
      {(preview.counts.held ?? 0) > 0 && (
        <p className="hint">
          You can import now and settle the rows that are held back after. <Link to="/how#rows">Why rows are held</Link>
        </p>
      )}
    </>
  );
}
