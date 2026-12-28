/**
 * The sample account's figures, built into the site by backend/scripts/bake_sample.py so that the start page never
 * waits for the server. A backend test keeps them equal to what the API answers.
 */

import type { CurvePoint, HeldRow, Overview, Point, PositionDetail } from "./api";
import baked from "./sample.json";

export const sample = baked as unknown as {
  overview: Overview;
  history: Point[];
  example: PositionDetail;
  held: HeldRow;
  curve: CurvePoint[];
  /** What each company gains or loses, at each move of the market on the curve. */
  moves: Record<string, Record<string, string>>;
  /** The MCP server's answers to questions.json, in the same order. */
  answers: any[];
};
