const lisbon = { timeZone: 'Europe/Lisbon' } as const;
const dayFormat = new Intl.DateTimeFormat('sv-SE', lisbon);
const timeFormat = new Intl.DateTimeFormat('pt-PT', { ...lisbon, hour: '2-digit', minute: '2-digit' });
const weekdayFormat = new Intl.DateTimeFormat('pt-PT', { ...lisbon, weekday: 'long' });
const monthFormat = new Intl.DateTimeFormat('pt-PT', { ...lisbon, month: 'short' });

/** The day in Lisbon, as YYYY-MM-DD. */
export const lisbonDay = (instant: number = Date.now()) => dayFormat.format(instant);

/** A YYYY-MM-DD day as staff read it: 24/09/2026. */
export const shownDay = (day: string) => day.split('-').reverse().join('/');

/** Today in full: "quinta-feira, 24 set 2026". Built from its parts, because browsers join them
 * differently. */
export function longDay(instant: number = Date.now()) {
  const [year, , day] = lisbonDay(instant).split('-');
  return `${weekdayFormat.format(instant)}, ${Number(day)} ${monthFormat.format(instant).replace('.', '')} ${year}`;
}

/** The day and the time in Lisbon: "24/09/2026, 10:00". */
export function dayAndTime(iso: string) {
  const instant = Date.parse(iso);
  return `${shownDay(lisbonDay(instant))}, ${timeFormat.format(instant)}`;
}

/** When something happened, seen from `now`: "Há 5 min", "Hoje, 09:20", "Ontem, 18:05" or the day. */
export function since(iso: string, now: number) {
  const instant = Date.parse(iso);
  const minutes = Math.floor((now - instant) / 60_000);
  if (minutes < 1) return 'Agora';
  if (minutes < 60) return `Há ${minutes} min`;
  const day = lisbonDay(instant);
  // Between days, not hours: a day has 23 or 25 of them when the clock changes.
  const daysAgo = (Date.parse(lisbonDay(now)) - Date.parse(day)) / 86_400_000;
  if (daysAgo > 1) return shownDay(day);
  return `${daysAgo === 1 ? 'Ontem' : 'Hoje'}, ${timeFormat.format(instant)}`;
}
