import { type ComponentProps, type ReactNode, useEffect, useId, useState } from "react";
import { Link } from "react-router";
import type { ApiError } from "./api";
import { parts } from "./format";

/** An amount with quiet cents, so whole dollars line up and scan first. */
export function Money({ value, plus = false }: { value: string | null; plus?: boolean }) {
  if (value === null) return <span className="none">not counted</span>;
  const { sign, whole, rest } = parts(value);
  const up = plus && !sign && Number(value) > 0;
  return (
    <span className={sign ? "money down" : "money"}>
      {up ? "+" : sign}
      {whole}
      <span className="cents">{rest || ".00"}</span>
    </span>
  );
}

/** A bar growing from a shared zero line: right for long or gain, left for short or loss. */
export function Bar({ value, low, high, label }: { value: string; low: number; high: number; label: string }) {
  const span = high - low || 1;
  const amount = Number(value);
  const zero = (-low / span) * 100;
  const width = (Math.abs(amount) / span) * 100;
  return (
    <span className="bar" title={label}>
      <span className="bar-zero" style={{ left: `${zero}%` }} />
      <span
        className={amount < 0 ? "bar-fill minus" : "bar-fill plus"}
        style={{ left: `${amount < 0 ? zero - width : zero}%`, width: `${width}%` }}
      />
    </span>
  );
}

/** The range that fits every value and zero. */
export function extent(values: string[]): { low: number; high: number } {
  const numbers = values.map(Number);
  return { low: Math.min(0, ...numbers), high: Math.max(0, ...numbers) };
}

export function useTitle(title: string) {
  useEffect(() => {
    document.title = title === "Unsum" ? title : `${title} | Unsum`;
  }, [title]);
}

export function Failed({ error, retry }: { error: ApiError; retry?: () => void }) {
  return (
    <div className="notice bad" role="alert">
      <p>{error.message}</p>
      {error.status === 401 && (
        <Link className="button" to="/login">
          Log in
        </Link>
      )}
      {error.status !== 401 && retry && (
        <button type="button" className="button quiet" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function Loading({ what }: { what: string }) {
  return (
    <p className="loading" role="status">
      Loading {what}
    </p>
  );
}

export function Problem({ text }: { text: string | null }) {
  return text ? (
    <p className="problem" role="alert">
      {text}
    </p>
  ) : null;
}

interface FieldProps extends ComponentProps<"input"> {
  label: string;
  hint?: ReactNode;
}

export function Field({ label, hint, ...input }: FieldProps) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} aria-describedby={hint ? `${id}-hint` : undefined} {...input} />
      {hint && (
        <p className="hint" id={`${id}-hint`}>
          {hint}
        </p>
      )}
    </div>
  );
}

interface PickProps extends ComponentProps<"select"> {
  label: string;
}

export function Pick({ label, children, ...select }: PickProps) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select id={id} {...select}>
        {children}
      </select>
    </div>
  );
}

/** A button that asks once more, in place, before doing something that cannot be undone. */
export function Confirm({ children, sure, onYes }: { children: ReactNode; sure: string; onYes: () => void }) {
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return (
      <button type="button" className="link danger" onClick={() => setAsking(true)}>
        {children}
      </button>
    );
  }
  return (
    <span className="confirm">
      {sure}{" "}
      <button type="button" className="link danger" onClick={onYes}>
        Yes
      </button>{" "}
      <button type="button" className="link" onClick={() => setAsking(false)}>
        No
      </button>
    </span>
  );
}

/** Text shown once, with a button to copy it. */
export function Once({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="once">
      <code aria-label={label}>{text}</code>
      <button
        type="button"
        className="button quiet"
        onClick={() => navigator.clipboard.writeText(text).then(() => setCopied(true))}
      >
        {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}
