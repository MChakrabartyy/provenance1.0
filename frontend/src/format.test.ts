import assert from "node:assert/strict";
import { test } from "node:test";
import { day, dollars, rounded, show, toFraction, toPercent } from "./format.ts";

test("amounts keep every digit", () => {
  assert.equal(dollars("299681.09"), "$299,681.09");
  assert.equal(dollars("-32966.08"), "\u2212$32,966.08");
  assert.equal(dollars("9007199254740993.01"), "$9,007,199,254,740,993.01");
  assert.equal(dollars("0"), "$0");
});

test("a negative zero has no sign", () => assert.equal(dollars("-0.00"), "$0.00"));

test("units are written the usual way", () => {
  assert.equal(show("0.460038", "volatility"), "46%");
  assert.equal(show("0.0375", "rate"), "3.75%");
  assert.equal(show("0.478386", "delta"), "0.4784");
  assert.equal(show("100", "quantity"), "100");
  assert.equal(show("120.500", "quantity"), "120.5");
  assert.equal(show("27.08", "percent"), "27.08%");
});

test("rounding is only for tight places", () => assert.equal(rounded("-1234.56"), "\u2212$1,235"));

test("dates do not shift with the time zone", () => assert.equal(day("2026-12-22"), "Dec 22, 2026"));

test("percentages typed by a person", () => {
  assert.equal(toFraction("-10"), "-0.10000");
  assert.equal(toFraction("\u22122.5%"), "-0.02500");
  assert.equal(toFraction("ten"), null);
  assert.equal(toFraction(""), "0");
  assert.equal(toPercent("-0.10000"), "-10");
});
