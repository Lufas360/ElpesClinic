// Synthetic contacts and slots from frontend-preview/app.js; no provider data.
import { demoContacts } from './demoContacts';
export const appointmentStates = ['Confirmado', 'Cancelado', 'Compareceu', 'Não compareceu', 'Expirado'] as const;
export type AppointmentStatus = (typeof appointmentStates)[number];
export const isAppointmentStatus = (value: string): value is AppointmentStatus => appointmentStates.some((state) => state === value);

export interface DemoAppointment {
  id: string;
  contact: string;
  contactId?: string;
  service: string;
  startsAt: string;
  status: AppointmentStatus;
  syncLabel?: string;
  durationMinutes?: number;
  owner?: string;
  calendar?: string;
  guests?: readonly string[];
  room?: string;
  origin?: string;
}

function appointment(day: number, utcHour: number, contactIndex: number,
  status: DemoAppointment['status'] = 'Confirmado', minute = 0, service?: string): DemoAppointment {
  const startsAt = new Date(Date.UTC(2026, 8, day, utcHour, minute)).toISOString().replace('.000Z', 'Z');
  const contact = demoContacts[contactIndex];
  return { id: `demo-${startsAt}`, startsAt, contact: contact.name, contactId: contact.id,
    service: service ?? contact.interest, status, durationMinutes: 30,
    owner: 'Equipa clínica', calendar: 'Consultas · Google Calendar',
    guests: [contact.name], room: 'Gabinete 01', origin: 'Marcação pela receção' };
}

// These September fixtures use UTC instants; Lisbon's display offset is handled by Intl.
export const demoAppointments: readonly DemoAppointment[] = [
  appointment(24, 8, 0), appointment(24, 9, 1, 'Confirmado', 0, 'Primeira consulta'),
  appointment(24, 10, 2, 'Confirmado', 30), appointment(24, 13, 4),
  ...[1, 3, 7, 9, 10, 14, 16, 17, 21, 23, 28, 30].flatMap((day, index) =>
    Array.from({ length: index % 3 + 1 }, (_, slot) =>
      appointment(day, 8 + slot * 2, (index + slot) % demoContacts.length,
        index === 0 ? 'Compareceu' : 'Confirmado'))),
].sort((a, b) => a.startsAt.localeCompare(b.startsAt));
