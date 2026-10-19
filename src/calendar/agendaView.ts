import type { Schemas } from '../api/client';
import type { DemoAppointment, AppointmentStatus } from './demoAppointments';

export const stateLabels: Record<Schemas['AppointmentStateEnum'], AppointmentStatus> = {
  CONFIRMED: 'Confirmado', CANCELLED: 'Cancelado', ATTENDED: 'Compareceu', NO_SHOW: 'Não compareceu', EXPIRED: 'Expirado',
};
export function appointmentView(row: Schemas['Appointment']): DemoAppointment {
  return { id: row.id, contactId: row.contact, contact: row.contact_name, service: row.service_name || 'Consulta',
    startsAt: row.starts_at, durationMinutes: (Date.parse(row.ends_at) - Date.parse(row.starts_at)) / 60000,
    owner: row.owner_name, calendar: row.calendar_name, status: stateLabels[row.state],
    syncLabel: row.sync_state === 'SYNCED' ? undefined : 'Sincronização por confirmar' };
}
