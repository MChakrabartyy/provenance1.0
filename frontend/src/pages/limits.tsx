import { type FormEvent, useCallback, useState } from "react";
import { call, dataChanged, get, type Limit, type LimitMeasure, useAction, useLoad } from "../api";
import { PageHead, useBook, useDated } from "../book";
import { dollars, plain } from "../format";
import { Confirm, Failed, Field, Loading, Pick, Problem, useTitle } from "../ui";
import { type Fetch, Working } from "../working";

const RULES: Record<LimitMeasure, string> = {
  company: "No company or fund above",
  sector: "No sector above",
  gross: "Long and short together no more than",
  net: "Net exposure no more than",
};

export function LimitsPage() {
  const { mine, overview } = useBook();
  useTitle("Limits");
  const { data, error, reload } = useLoad<Limit[]>(useDated("/limits"));
  if (error) return <Failed error={error} retry={reload} />;
  if (!data) return <Loading what="limits" />;
  return (
    <>
      <PageHead title="Limits" />
      <p className="lead">
        Rules you set for yourself, measured against your net worth. Unsum shows where you are past them. It does not
        suggest what they should be.
      </p>
      {mine && <Add />}
      {data.length === 0 && <p>You have not set a limit yet.</p>}
      {data.map((limit) => (
        <One key={limit.id} limit={limit} empty={overview.empty} />
      ))}
    </>
  );
}

function One({ limit, empty }: { limit: Limit; empty: boolean }) {
  const { mine } = useBook();
  const { run, error } = useAction();
  const single = limit.measure === "gross" || limit.measure === "net";
  const top = Math.max(Number(limit.percent), ...limit.readings.map((r) => Number(r.percent))) * 1.08;
  const shown = limit.readings.slice(0, Math.max(limit.over, 4));
  return (
    <section className="limit panel">
      <div className="title-row">
        <h2>
          {RULES[limit.measure]} {plain(limit.percent)}%
        </h2>
        {mine && (
          <Confirm
            sure="Remove this limit?"
            onYes={() =>
              void run(async () => {
                await call("DELETE", `/book/limits/${limit.measure}`);
                dataChanged();
              })
            }
          >
            Remove
          </Confirm>
        )}
      </div>
      <Problem text={error} />
      {empty && <p>Import a file to measure it.</p>}
      {!empty && (
        <p>
          {!limit.measurable
            ? "This cannot be checked, because your net worth is zero or less. It does not mean you are within it."
            : limit.over === 0
              ? "You are within it."
              : single
                ? "You are over it."
                : `${limit.over} ${limit.over === 1 ? "is" : "are"} over it.`}
        </p>
      )}
      {shown.map((r) => {
        const over = !r.over_by.startsWith("-") && Number(r.over_by) > 0;
        return (
          <details key={r.subject} className="reading">
            <summary>
              <span className="reading-name">{r.subject}</span>
              <span className="meter">
                <span
                  className={over ? "meter-fill over" : "meter-fill"}
                  style={{ width: `${(Number(r.percent) / top) * 100}%` }}
                />
                <span className="meter-limit" style={{ left: `${(Number(limit.percent) / top) * 100}%` }} />
              </span>
              <span className="reading-value">{plain(r.percent)}%</span>
              <span className="reading-gap">
                {over ? `${dollars(r.over_by)} over` : `${dollars(r.over_by.replace("-", ""))} left`}
              </span>
            </summary>
            <ReadingWorking measure={limit.measure} reading={r} />
          </details>
        );
      })}
    </section>
  );
}

function ReadingWorking({ measure, reading }: { measure: LimitMeasure; reading: Limit["readings"][number] }) {
  const { base, on } = useBook();
  const query = `${base}/limits/${measure}/working?subject=${encodeURIComponent(reading.subject)}${on ? `&as_of=${on}` : ""}`;
  const fetch: Fetch = useCallback(
    (path) => get(query + path.map((key) => `&path=${encodeURIComponent(key)}`).join("")),
    [query],
  );
  return <Working node={reading.working} fetch={fetch} />;
}

function Add() {
  const [measure, setMeasure] = useState<LimitMeasure>("company");
  const [percent, setPercent] = useState("");
  const { busy, error, run } = useAction();
  const save = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await call("PUT", "/book/limits", { measure, percent: percent.replace("%", "").trim() });
      setPercent("");
      dataChanged();
    });
  };
  return (
    <form className="filters" onSubmit={save}>
      <Pick label="Rule" value={measure} onChange={(event) => setMeasure(event.target.value as LimitMeasure)}>
        {Object.entries(RULES).map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </Pick>
      <Field
        label="Percent of net worth"
        inputMode="decimal"
        required
        value={percent}
        onChange={(event) => setPercent(event.target.value)}
      />
      <button type="submit" className="button" disabled={busy}>
        Set limit
      </button>
      <Problem text={error} />
    </form>
  );
}
