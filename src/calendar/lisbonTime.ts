const wallClock = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Europe/Lisbon', year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23', era: 'short',
});

function localKey(instant: Date) {
  const parts = Object.fromEntries(wallClock.formatToParts(instant).map(({ type, value }) => [type, value]));
  const wall = new Date(0);
  const year = parts.era === 'BC' ? 1 - Number(parts.year) : Number(parts.year);
  wall.setUTCFullYear(year, Number(parts.month) - 1, Number(parts.day));
  wall.setUTCHours(Number(parts.hour), Number(parts.minute), Number(parts.second), 0);
  return wall.toISOString().slice(0, -5);
}

// Discover both offsets around a transition and round-trip every candidate.
// Never infer Lisbon time from the browser zone, or silently pick a repeated hour.
export function parseLisbonTime(date: string, time: string): { startsAt: string } | { error: 'date' | 'time' | 'transition' } {
  const day = new Date(`${date}T12:00:00Z`);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || date.startsWith('0000') || !Number.isFinite(day.getTime()) || day.toISOString().slice(0, 10) !== date) return { error: 'date' };
  if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(time)) return { error: 'time' };
  const requested = `${date}T${time}:00`;
  const nominal = new Date(`${requested}Z`).getTime();
  const offsets = new Set([-36, 0, 36].map((hours) => {
    const sample = new Date(nominal + hours * 3_600_000);
    return new Date(`${localKey(sample)}Z`).getTime() - sample.getTime();
  }));
  const candidates = [...offsets].map((offset) => new Date(nominal - offset))
    .filter((instant) => localKey(instant) === requested);
  return candidates.length === 1 ? { startsAt: candidates[0].toISOString() } : { error: 'transition' };
}
