/** Amounts arrive as strings and are only ever re-spaced here, never turned into floats and back. */

const MINUS = "\u2212";

export function parts(value: string): { sign: string; whole: string; rest: string } {
  const negative = value.startsWith("-") && /[1-9]/.test(value);
  const [whole = "0", fraction] = value.replace(/^[+-]/, "").split(".");
  return {
    sign: negative ? MINUS : "",
    whole: whole.replace(/\B(?=(\d{3})+(?!\d))/g, ","),
    rest: fraction ? `.${fraction}` : "",
  };
}

export function plain(value: string): string {
  const { sign, whole, rest } = parts(value);
  return sign + whole + rest;
}

export function dollars(value: string): string {
  const { sign, whole, rest } = parts(value);
  return `${sign}$${whole}${rest}`;
}

/** Whole dollars, for a place too small for cents. */
export function rounded(value: string): string {
  return dollars(Math.round(Number(value)).toString());
}

function trimmed(value: number, places: number): string {
  return plain(value.toFixed(places).replace(/\.?0+$/, ""));
}

/** A figure written the way its unit is normally written. */
export function show(value: string, unit: string): string {
  switch (unit) {
    case "usd":
    case "price":
      return dollars(value);
    case "percent":
      return `${plain(value)}%`;
    case "rate":
    case "volatility":
      return `${trimmed(Number(value) * 100, 2)}%`;
    case "delta":
      return trimmed(Number(value), 4);
    default:
      return plain(value.includes(".") ? value.replace(/\.?0+$/, "") : value);
  }
}

const DAY = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });

export function day(iso: string): string {
  return DAY.format(new Date(`${iso.slice(0, 10)}T00:00:00Z`));
}

export function count(n: number, one: string, many = `${one}s`): string {
  return `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
}

/** "12.5" typed by a person becomes the fraction the API wants, without float noise. */
export function toFraction(percent: string): string | null {
  const cleaned = percent.trim().replace(MINUS, "-").replace("%", "");
  if (cleaned === "" || cleaned === "-") return "0";
  if (!/^[+-]?\d*\.?\d*$/.test(cleaned) || !/\d/.test(cleaned)) return null;
  return (Number(cleaned) / 100).toFixed(5);
}

export function toPercent(fraction: string): string {
  return String(Number((Number(fraction) * 100).toFixed(3)));
}
