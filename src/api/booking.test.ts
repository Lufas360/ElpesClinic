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
  const first = await bookingRequest('same fictional booking', 'staff-a', 'clinic-calendar');
  const other = await bookingRequest('same fictional booking', 'staff-b', null);
  expect(other.requestKey).not.toBe(first.requestKey);
  expect(await bookingRequest('same fictional booking', 'staff-a', null)).toMatchObject({ requestKey: first.requestKey, calendar: 'clinic-calendar' });
  expect(await bookingRequest('same fictional booking', 'staff-b', 'clinic-calendar')).toMatchObject({ requestKey: other.requestKey, calendar: null });
  first.confirmed();
  other.confirmed();
  expect(localStorage.length).toBe(0);
});

it('migrates a pending clinic request from the previous fingerprint after connecting a personal account', async () => {
  localStorage.clear();
  const legacy = { fingerprint: JSON.stringify({ contact_name: 'Contacto Teste', calendar: 'clinic-calendar', service: 'service-test', starts_at: '2026-09-24T08:00:00.000Z', ends_at: '2026-09-24T08:30:00.000Z' }), calendar: 'clinic-calendar' };
  const current = JSON.stringify({ contact_name: 'Contacto Teste', service: 'service-test', starts_at: '2026-09-24T08:00:00.000Z', ends_at: '2026-09-24T08:30:00.000Z' });
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(legacy.fingerprint));
  const oldKey = `elpes-booking:staff-a:${Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('')}`;
  localStorage.setItem(oldKey, 'legacy-request-key');
  const request = await bookingRequest(current, 'staff-a', null, legacy);
  expect(request).toMatchObject({ requestKey: 'legacy-request-key', calendar: 'clinic-calendar' });
  expect(await bookingRequest(current, 'staff-a', null, legacy)).toMatchObject({ requestKey: 'legacy-request-key', calendar: 'clinic-calendar' });
  request.confirmed();
  expect(localStorage.length).toBe(0);
});
