import { lisbonDay } from '../ui/time';

export const periods = [['month', 'Este mês'], ['previous', 'Mês passado'], ['quarter', 'Últimos 90 dias']] as const;
export type PeriodName = (typeof periods)[number][0];

/** The first and the last day of a period in Lisbon, both included, as YYYY-MM-DD. */
export function periodOf(name: PeriodName, now: number) {
  const end = lisbonDay(now);
  const month = Number(end.slice(5, 7)), year = Number(end.slice(0, 4));
  // Calendar days, counted in UTC so that no clock change is in the way.
  const day = (...parts: [number, number, number]) => new Date(Date.UTC(...parts)).toISOString().slice(0, 10);
  if (name === 'month') return { start: day(year, month - 1, 1), end };
  if (name === 'previous') return { start: day(year, month - 2, 1), end: day(year, month - 1, 0) };
  return { start: day(year, month - 1, Number(end.slice(8)) - 89), end };
}
