import { expect, it } from 'vitest';
import { bookingRequest, lisbonInstant } from './booking';

it('uses Lisbon summer and winter offsets rather than the browser timezone', () => {
  expect(lisbonInstant('2026-09-24', '09:00')).toBe('2026-09-24T08:00:00.000Z');
  expect(lisbonInstant('2026-12-24', '09:00')).toBe('2026-12-24T09:00:00.000Z');
});
it('rejects nonexistent and ambiguous daylight saving times', () => {
  expect(() => lisbonInstant('2026-03-29', '01:30')).toThrow();
  expect(() => lisbonInstant('2026-10-25', '01:30')).toThrow();
});

it('isolates unresolved request identities between staff and retains each across reloads', async () => {
  localStorage.clear();
  const first = await bookingRequest('same fictional booking', 'staff-a');
  const other = await bookingRequest('same fictional booking', 'staff-b');
  expect(other.requestKey).not.toBe(first.requestKey);
  expect((await bookingRequest('same fictional booking', 'staff-a')).requestKey).toBe(first.requestKey);
  expect((await bookingRequest('same fictional booking', 'staff-b')).requestKey).toBe(other.requestKey);
  first.confirmed();
  other.confirmed();
  expect(localStorage.length).toBe(0);
});
