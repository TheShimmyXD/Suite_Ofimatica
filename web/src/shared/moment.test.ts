import { expect, it } from "vitest";
import { momentText } from "./moment";

const NOW = new Date("2026-03-01T00:05:00");

it.each([
  ["2026-03-01T00:01:30", "hoy, 00:01"],
  ["2026-02-28T23:59:59", "ayer, 23:59"],
  ["2026-02-27T09:05:00", "27 feb 2026, 09:05"],
])("dice %s como «%s»", (iso, text) => {
  expect(momentText(iso, NOW)).toBe(text);
});
