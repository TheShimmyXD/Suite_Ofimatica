const TIME: Intl.DateTimeFormatOptions = { hour: "2-digit", minute: "2-digit", hour12: false };
const DAY: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric" };

/** "hoy, 10:31", "ayer, 10:31" o "3 mar 2026, 10:31", de una hora local en ISO 8601. */
export function momentText(iso: string, now = new Date()): string {
  const moment = new Date(iso);
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  const time = moment.toLocaleTimeString("es", TIME);
  for (const [name, day] of [
    ["hoy", now],
    ["ayer", yesterday],
  ] as const) {
    if (moment.toDateString() === day.toDateString()) {
      return `${name}, ${time}`;
    }
  }
  return `${moment.toLocaleDateString("es", DAY)}, ${time}`;
}
