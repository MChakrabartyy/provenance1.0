import { useCallback, useEffect, useState } from "react";
import { sample } from "./sample";

export interface Line {
  row: number;
  file: string;
  line: number;
  text: string;
}

export interface Node {
  key: string;
  label: string;
  value: string;
  unit: string;
  op: string;
  note: string | null;
  assumed: boolean;
  account: string | null;
  lines: Line[];
  children: Node[];
  hidden: number;
}

export type Measure = "net" | "gross" | "long" | "short" | "value" | "leverage";

export interface Slice {
  name: string;
  net: string;
  gross: string;
  long: string;
  short: string;
  positions: number;
  share_of_worth: string | null;
  value?: string | null;
  sector?: string;
  title?: string | null;
}

export interface Account {
  name: string;
  value: string;
}

/** The portfolio on one date. */
export interface Point {
  on: string;
  value: string;
  net: string;
}

export interface Problem {
  code: string;
  message: string;
  position: string | null;
  symbol: string | null;
  excluded: boolean;
}

export interface Overview {
  empty: boolean;
  as_of: string;
  dates: string[];
  figures: Record<Measure, string>;
  cash: string;
  sectors: Slice[];
  names: Slice[];
  accounts: Account[];
  problems: Problem[];
  held: number;
}

export interface Position {
  id: string;
  account: string;
  symbol: string;
  name: string;
  title: string | null;
  kind: "stock" | "option" | "cash";
  sector: string;
  quantity: string;
  price: string | null;
  price_date: string | null;
  value: string | null;
  exposure: string | null;
  share_of_worth: string | null;
  gain: string | null;
  gain_percent: string | null;
  delta: string | null;
}

export interface PositionDetail extends Position {
  as_of: string;
  realized: string | null;
  working: { value?: Node; exposure?: Node; gain?: Node };
  lines: Line[];
  problems: Problem[];
}

export interface Shock {
  market: string;
  sectors: Record<string, string>;
  names: Record<string, string>;
  volatility: string;
}

export interface ScenarioResult {
  as_of: string;
  result: string;
  share_of_worth: string | null;
  worth_after: string;
  sectors: { name: string; result: string }[];
  names: { name: string; sector: string; result: string }[];
  working: Node;
  curve: CurvePoint[];
  left_out: string[];
}

/** The scenario at one market move, and what a straight line from today's exposure would have said. */
export interface CurvePoint {
  move: string;
  result: string;
  straight: string;
}

export type Sensitivities = Record<"delta" | "gamma" | "vega" | "theta", Node>;

export type LimitMeasure = "company" | "sector" | "gross" | "net";

export interface Limit {
  id: string;
  measure: LimitMeasure;
  percent: string;
  /** False when net worth is zero or less, so that nothing could be checked. */
  measurable: boolean;
  over: number;
  readings: { subject: string; percent: string; over_by: string; working: Node }[];
}

export interface Changes {
  start: string;
  end: string;
  net_before: string;
  net_after: string;
  traded: string;
  market: string;
  not_compared: string;
  skipped: string[];
  changes: {
    account: string;
    symbol: string;
    quantity_before: string;
    quantity_after: string;
    before: string;
    after: string;
    traded: string;
    market: string;
    total: string;
  }[];
}

export type Kind = "positions" | "trades";
export type Counts = Partial<Record<"ok" | "held" | "ignored" | "duplicate" | "dismissed", number>>;

export interface Import {
  id: number;
  filename: string;
  kind: Kind;
  as_of: string;
  accounts: string[];
  counts: Counts;
}

export interface ImportRow {
  id: number;
  line: number;
  text: string;
  account: string;
  status: keyof Counts;
  reason: string | null;
  edited: boolean;
}

export interface HeldRow {
  id: number;
  import_id: number;
  file: string;
  kind: Kind;
  line: number;
  text: string;
  account: string;
  fields: Record<string, string>;
  rule: string;
  reason: string;
}

export interface Preview {
  kind: Kind;
  headers: string[];
  mapping: Record<string, number>;
  guessed: Record<string, number>; // for either kind of file
  missing: string[]; // needed before the file can be read
  fields: Record<Kind, string[]>;
  required: Record<Kind, string[]>;
  as_of: string;
  as_of_found: boolean;
  counts: Counts;
  accounts: string[];
  rows: { line: number; text: string; status: keyof Counts; reason: string | null; account: string }[];
}

export interface Me {
  email: string;
  default_volatility: string;
  default_rate: string;
  has_tiingo_key: boolean;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Unsum could not be reached. Check your connection and try again.");
  }
  if (response.status === 204) return undefined as T;
  const answer = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof answer?.detail === "string" ? answer.detail : "Something went wrong on our side. Try again.";
    throw new ApiError(response.status, detail);
  }
  return answer as T;
}

export const get = <T>(path: string) => call<T>("GET", path);
export const post = <T>(path: string, body?: unknown) => call<T>("POST", path, body);

/** Tells every mounted `useLoad` that saved data changed, so all of them read it again. */
const changed = new EventTarget();
export const dataChanged = () => changed.dispatchEvent(new Event("change"));

export interface Loaded<T> {
  data: T | null;
  error: ApiError | null;
  reload: () => void;
}

/** Answers built into the site. The sample account never changes, so these are never fetched. */
const known = new Map<string, unknown>([
  ["/sample/overview", sample.overview],
  ["/sample/history", sample.history],
]);

/** Reads a path, and keeps showing the last answer while a new one is on its way. */
export function useLoad<T>(path: string | null): Loaded<T> {
  const [state, setState] = useState<{ data: T | null; error: ApiError | null }>(() => ({
    data: ((path && known.get(path)) as T | undefined) ?? null,
    error: null,
  }));
  const [turn, setTurn] = useState(0);
  const reload = useCallback(() => setTurn((n) => n + 1), []);

  useEffect(() => {
    changed.addEventListener("change", reload);
    return () => changed.removeEventListener("change", reload);
  }, [reload]);

  useEffect(() => {
    if (path === null) return;
    if (known.has(path)) {
      setState({ data: known.get(path) as T, error: null });
      return;
    }
    let current = true;
    get<T>(path).then(
      (data) => current && setState({ data, error: null }),
      (error: ApiError) => current && setState({ data: null, error }),
    );
    return () => {
      current = false;
    };
  }, [path, turn]);

  return { ...state, reload };
}

/** Runs a change, and holds its error and whether it is still going. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = useCallback(async (change: () => Promise<void>): Promise<boolean> => {
    setBusy(true);
    setError(null);
    try {
      await change();
      return true;
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Something went wrong. Try again.");
      return false;
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, error, run, setError };
}
