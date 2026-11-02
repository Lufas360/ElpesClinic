import { api, unwrap } from './client';
import type { Schemas } from './client';

export const bookingOptions = async () => {
  const [calendars, services, staff] = await Promise.all([
    unwrap(api.GET('/api/v1/calendars')),
    unwrap(api.GET('/api/v1/services')),
    unwrap(api.GET('/api/v1/me')),
  ]);
  return { calendars, services, staffId: staff.id };
};

export const bookAppointment = (body: Schemas['BookRequest']) =>
  unwrap(api.POST('/api/v1/appointments', { body }));

/** Persist only a SHA-256 fingerprint and request UUID, never booking/contact contents.
 * A lost server response must retain the same identity even after a page reload.
 */
export async function bookingRequest(fingerprint: string, staffId: string) {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(fingerprint));
  const storageKey = `elpes-booking:${staffId}:${Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('')}`;
  const requestKey = localStorage.getItem(storageKey) ?? crypto.randomUUID();
  localStorage.setItem(storageKey, requestKey);
  return { requestKey, confirmed: () => localStorage.removeItem(storageKey) };
}

/** Convert Lisbon wall time explicitly, independently of the browser's timezone.
 * Reject nonexistent/ambiguous DST times instead of silently moving a booking.
 */
export function lisbonInstant(date: string, time: string): string {
  const desired = `${date}T${time}`;
  const wall = Date.parse(`${desired}:00Z`);
  const formatter = new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Europe/Lisbon', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  });
  const candidates = [wall, wall - 3600000].filter((instant) =>
    Number.isFinite(instant) && formatter.format(instant).replace(' ', 'T') === desired);
  if (candidates.length !== 1) throw new Error('Hora inválida ou ambígua em Europe/Lisbon. Escolha outra hora.');
  return new Date(candidates[0]).toISOString();
}

export const syncCalendars = () => unwrap(api.POST('/api/v1/calendars/sync'));

export const rescheduleAppointment = (id: string, body: Schemas['RescheduleRequest']) =>
  unwrap(api.POST('/api/v1/appointments/{appointment_id}/reschedule', { params: { path: { appointment_id: id } }, body }));
export const cancelAppointment = (id: string, body: Schemas['CancelRequest']) =>
  unwrap(api.POST('/api/v1/appointments/{appointment_id}/cancel', { params: { path: { appointment_id: id } }, body }));
export const recordAttendance = (id: string, body: Schemas['AttendanceRequest']) =>
  unwrap(api.POST('/api/v1/appointments/{appointment_id}/attendance', { params: { path: { appointment_id: id } }, body }));
export const retryAppointment = (id: string, version: number) =>
  unwrap(api.POST('/api/v1/appointments/{appointment_id}/retry', { params: { path: { appointment_id: id } }, body: { version } }));

export const exportReconciliation = (id: string, body: Schemas['ReconciliationExportRequest']) =>
  unwrap(api.POST('/api/v1/appointments/{appointment_id}/reconciliation/export', { params: { path: { appointment_id: id } }, body }));

export const importReconciliation = (body: Schemas['ReconciliationImportRequest']) =>
  unwrap(api.POST('/api/v1/appointments/reconciliation/import', { body }));
