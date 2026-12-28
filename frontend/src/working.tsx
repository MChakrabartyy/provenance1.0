/** The heart of Unsum: a number, set out as the sum it came from, with every part openable in place. */

import { Fragment, type ReactNode, useEffect, useState } from "react";
import { get, type Line, type Node, useLoad } from "./api";
import { count, show } from "./format";
import { Failed, Loading, Problem } from "./ui";

/** Fetches the children of a part that was sent without them. */
export type Fetch = (path: string[]) => Promise<Node>;

const SIGNS: Record<string, string> = { product: "×", difference: "\u2212", quotient: "÷" };

/** A total of one thing says nothing, so its only part stands in for it. */
function useful(node: Node, path: string[]): { node: Node; path: string[] } {
  let here = { node, path };
  while (here.node.op === "sum" && here.node.children.length === 1) {
    const only = here.node.children[0] as Node;
    here = { node: only, path: [...here.path, only.key] };
  }
  return here;
}

/** A raw line of a file, allowed to wrap after a comma. */
export function Raw({ text }: { text: string }) {
  return (
    <code>
      {text.split(/(?<=,)/).map((piece, i) => (
        <Fragment key={`${i}`}>
          {piece}
          <wbr />
        </Fragment>
      ))}
    </code>
  );
}

export function SourceLine({ line, about }: { line: Line; about?: string }) {
  return (
    <figure className="source">
      <figcaption>
        {line.file}, line {line.line}
        {about && <span> ({about})</span>}
      </figcaption>
      <Raw text={line.text} />
    </figure>
  );
}

function Parts({ node, path, fetch, at }: { node: Node; path: string[]; fetch?: Fetch; at: string[] }) {
  if (node.children.length === 0) {
    return (
      <div className="leaf">
        {node.note && <p>{node.note}</p>}
        {node.lines.map((line) => (
          <SourceLine key={`${line.row}`} line={line} />
        ))}
        {node.lines.length === 0 && !node.note && <p>{node.assumed ? "Assumed" : "Fixed by the contract"}</p>}
      </div>
    );
  }
  const solved = node.op.startsWith("option_");
  return (
    <div className="parts">
      {solved && <p className="method">{METHOD[node.op] ?? "Black-Scholes, from:"}</p>}
      {node.children.map((child, i) => (
        <Row
          key={child.key}
          node={child}
          path={[...path, child.key]}
          sign={i > 0 ? SIGNS[node.op] : undefined}
          fetch={fetch}
          at={at}
        />
      ))}
      <div className="result">
        <span>{node.op === "absolute" ? "Ignoring direction" : solved ? node.label : "Makes"}</span>
        <strong>{show(node.value, node.unit)}</strong>
      </div>
    </div>
  );
}

const METHOD: Record<string, string> = {
  option_delta: "Black-Scholes delta, worked out from:",
  option_volatility: "The volatility that makes Black-Scholes give this option's price:",
  option_value: "Black-Scholes value, worked out from:",
};

function Row({
  node,
  path,
  sign,
  fetch,
  at,
}: {
  node: Node;
  path: string[];
  sign?: string;
  fetch?: Fetch;
  at: string[];
}) {
  const wanted = at.length >= path.length && path.every((key, i) => key === at[i]);
  const [open, setOpen] = useState(wanted);
  const [full, setFull] = useState({ node, path });
  const [error, setError] = useState<string | null>(null);
  const inner = useful(full.node, full.path);
  const missing = inner.node.hidden > 0 && inner.node.children.length === 0;

  useEffect(() => setFull({ node, path }), [node]);
  useEffect(() => {
    if (wanted) setOpen(true);
  }, [wanted]);
  useEffect(() => {
    if (!open || !missing || !fetch) return;
    let current = true;
    fetch(inner.path).then(
      (found) => current && setFull({ node: found, path: inner.path }),
      (problem: Error) => current && setError(problem.message),
    );
    return () => {
      current = false;
    };
  }, [open, missing, fetch, inner.path.join("/")]);

  const traced = wanted && at.length <= inner.path.length;
  return (
    <div className={traced ? "part traced" : "part"}>
      <button type="button" className="part-head" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className="sign" aria-hidden="true">
          {sign}
        </span>
        <span className="part-name">
          {node.label}
          {node.account && <small>{node.account}</small>}
          {node.assumed && <small className="assumed">Assumed</small>}
        </span>
        <span className={node.value.startsWith("-") ? "part-value down" : "part-value"}>
          {show(node.value, node.unit)}
        </span>
      </button>
      {open && (
        <div className="part-body">
          <Problem text={error} />
          {missing && !error ? (
            <Loading what="its parts" />
          ) : (
            <Parts node={inner.node} path={inner.path} fetch={fetch} at={at} />
          )}
        </div>
      )}
    </div>
  );
}

/** A working already in hand. If it is cut short, `fetch` reads the parts below as they are opened. */
export function Working({ node, at = [], fetch }: { node: Node; at?: string[]; fetch?: Fetch }) {
  return (
    <div className="working">
      <p className="working-total">
        <span>{node.label}</span>
        <strong className={node.value.startsWith("-") ? "down" : undefined}>{show(node.value, node.unit)}</strong>
      </p>
      <Parts node={node} path={[]} fetch={fetch} at={at} />
    </div>
  );
}

/** A total of the whole portfolio, read a level at a time as it is opened. */
export function TotalWorking({ base, measure, at, on }: { base: string; measure: string; at: string[]; on: string }) {
  const [fetch] = useState<{ of: Fetch | null }>({ of: null });
  const query = `${base}/working?measure=${measure}${on ? `&as_of=${on}` : ""}`;
  const { data, error, reload } = useLoad<Node>(`${query}&depth=2`);
  fetch.of = (path) => get<Node>(`${query}&depth=3${path.map((key) => `&path=${encodeURIComponent(key)}`).join("")}`);
  if (error) return <Failed error={error} retry={reload} />;
  if (!data) return <Loading what="the working" />;
  return <Working key={query} node={data} at={at} fetch={fetch.of} />;
}

export function Lines({ lines, children }: { lines: Line[]; children?: ReactNode }) {
  return (
    <section>
      <h2>{count(lines.length, "line")} from your files</h2>
      {children}
      {lines.map((line) => (
        <SourceLine key={line.row} line={line} />
      ))}
    </section>
  );
}
