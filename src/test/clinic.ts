import { fakeApi, pageOf } from './fakeApi';

const calendar = { id: 'calendar-1', label: 'Clínica', time_zone: 'Europe/Lisbon' };
export const appointmentId = '00000000-0000-4000-8000-000000000001', conversationId = '00000000-0000-4000-8000-000000000002';

/** A clinic that remembers: one contact, with an appointment and a conversation, as each page reads
 * them. `changes` is what is different about the conversation. */
export function clinic(changes: object = {}) {
  const saved = { display_name: 'Ana Fictícia', version: 1 };
  const contact = () => ({
    id: 'contact-1', phone: '+351910000001', email: null, address: null, has_citizen_card: false, source: 'LANDING_PAGE', campaign: null,
    entered_at: '2026-09-20T09:00:00Z', last_activity_at: '2026-09-24T08:55:00Z', archived_at: null, ...saved,
  });
  const card = () => ({
    id: 'card-1', contact: 'contact-1', contact_name: saved.display_name, contact_source: 'LANDING_PAGE', last_activity_at: '2026-09-24T08:55:00Z',
    stage: 'PRIMEIRA_CONSULTA_MARCADA', stage_entered_at: '2026-09-20T09:00:00Z', service_of_interest: null, owner: null, owner_name: null, withdrawal_reason: '', version: 1,
  });
  const appointment = () => ({
    id: appointmentId, contact: 'contact-1', contact_name: saved.display_name, contact_source: 'LANDING_PAGE', contact_stage: 'PRIMEIRA_CONSULTA_MARCADA',
    service: null, service_name: 'Consulta de avaliação', calendar: calendar.id, calendar_name: 'Clínica', owner_name: 'Equipa Receção', state: 'CONFIRMED', sync_state: 'SYNCED',
    starts_at: '2026-09-24T14:00:00Z', ends_at: '2026-09-24T14:45:00Z', time_zone: 'Europe/Lisbon', version: 1, has_pending_change: false, is_first_consultation: true, client_request_key: 'key-1',
  });
  const conversation = () => ({
    id: conversationId, channel_identity: 'identity-1', identity_version: 1, provider: 'WHATSAPP', handle: 'Ana WA', display_name: saved.display_name,
    contact: 'contact-1', contact_name: saved.display_name, link_state: 'LINKED', state: 'OPEN', waiting_on: 'CLINIC', unread_count: 0, unread_revision: 0, assignment_version: 1,
    last_message_at: '2026-09-24T08:55:00Z', last_inbound_at: '2026-09-24T08:55:00Z', assigned_to: null, last_message: { preview: 'Bom dia.', direction: 'INBOUND', state: 'RECEIVED' }, ...changes,
  });
  return fakeApi({
    'GET /me': { id: 'staff-1', username: 'rececao', display_name: 'Equipa Receção', role: 'STAFF' }, 'GET /staff': [], 'GET /services': [],
    'GET /contacts': () => pageOf([{ ...contact(), stage: 'PRIMEIRA_CONSULTA_MARCADA', service_of_interest: null }]),
    'GET /contacts/contact-1/record': () => ({ contact: contact(), card: card(), conversations: [conversation()], appointments: [appointment()] }),
    'PATCH /contacts/contact-1': ({ body }) => { saved.display_name = (body as typeof saved).display_name; saved.version += 1; return contact(); },
    'GET /contacts/contact-1/notes': pageOf([]), 'GET /follow-ups': pageOf([]), 'GET /duplicates': pageOf([]),
    'GET /journey/board': () => [{ ...card(), conversation: conversationId }], 'GET /conversations/unread': { conversations: 1 },
    'GET /conversations': () => pageOf([conversation()]), [`GET /conversations/${conversationId}/messages`]: pageOf([]),
    'GET /appointments': () => [appointment()], 'GET /calendar-events': [],
    'GET /agenda/options': { calendars: [calendar], personal_calendars: [], services: [], contacts: [], integrations: 'fake', connection_state: 'DEMO' },
    'GET /appointments/reconciliation': () => ({ items: [{
      appointment_id: appointmentId, appointment_state: 'CONFIRMED', sync_state: 'SYNCED', contact_name: saved.display_name, calendar: calendar.id, calendar_name: 'Clínica',
      calendar_active: true, google_event_id: 'event-1', title: 'Consulta de avaliação', starts_at: '2026-09-24T14:00:00Z', ends_at: '2026-09-24T14:45:00Z', status: 'MATCHED',
    }], unavailable_calendars: [] }),
  });
}
