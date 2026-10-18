import type { AppointmentRecord } from '../api/queries';

export const agendaFixtures = [
  { name: 'Rita Martins', day: '24', time: '08:00', service: 'Consulta de avaliação' },
  { name: 'João Silva', day: '25', time: '10:30', service: 'Consulta de seguimento' },
  { name: 'Inês Costa', day: '28', time: '14:00', service: 'Primeira consulta' },
].map((item, index): AppointmentRecord => ({
  id: `00000000-0000-4000-8000-00000000000${index + 1}`,
  contact: `00000000-0000-4000-8000-00000000001${index + 1}`,
  calendar: '00000000-0000-4000-8000-000000000020', service: null,
  contact_name: item.name, service_name: item.service,
  contact_source: 'WHATSAPP', contact_stage: 'NOVO_CONTACTO',
  calendar_name: 'Consultas · Google Calendar', owner_name: 'Equipa clínica',
  starts_at: `2026-09-${item.day}T${item.time}:00Z`,
  ends_at: new Date(Date.parse(`2026-09-${item.day}T${item.time}:00Z`) + 1800000).toISOString(),
  state: 'CONFIRMED', sync_state: 'SYNCED', is_first_consultation: false,
  time_zone: 'Europe/Lisbon', version: 1,
}));
