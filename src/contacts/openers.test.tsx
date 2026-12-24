import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import App from '../App';
import { ApiProvider } from '../api/provider';
import { fakeApi, fakeDialogs, pageOf } from '../test/fakeApi';

const calendar = { id: 'calendar-1', label: 'Clínica', time_zone: 'Europe/Lisbon' };

/** A clinic that remembers: one contact, with an appointment and a conversation, as each page reads them. */
function clinic(changes: object = {}) {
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
    id: 'appointment-1', contact: 'contact-1', contact_name: saved.display_name, contact_source: 'LANDING_PAGE', contact_stage: 'PRIMEIRA_CONSULTA_MARCADA',
    service: null, service_name: 'Consulta de avaliação', calendar: calendar.id, calendar_name: 'Clínica', owner_name: 'Equipa Receção', state: 'CONFIRMED', sync_state: 'SYNCED',
    starts_at: '2026-09-24T14:00:00Z', ends_at: '2026-09-24T14:45:00Z', time_zone: 'Europe/Lisbon', version: 1, has_pending_change: false, is_first_consultation: true, client_request_key: 'key-1',
  });
  const conversation = () => ({
    id: 'conversation-1', channel_identity: 'identity-1', identity_version: 1, provider: 'WHATSAPP', handle: 'Ana WA', display_name: saved.display_name,
    contact: 'contact-1', contact_name: saved.display_name, link_state: 'LINKED', state: 'OPEN', waiting_on: 'CLINIC', unread_count: 0, unread_revision: 0, assignment_version: 1,
    last_message_at: '2026-09-24T08:55:00Z', last_inbound_at: '2026-09-24T08:55:00Z', assigned_to: null, last_message: { preview: 'Bom dia.', direction: 'INBOUND', state: 'RECEIVED' }, ...changes,
  });
  return fakeApi({
    'GET /me': { id: 'staff-1', username: 'rececao', display_name: 'Equipa Receção', role: 'STAFF' }, 'GET /staff': [], 'GET /services': [],
    'GET /contacts': () => pageOf([{ ...contact(), stage: 'PRIMEIRA_CONSULTA_MARCADA', service_of_interest: null }]),
    'GET /contacts/contact-1/record': () => ({ contact: contact(), card: card(), conversations: [conversation()], appointments: [appointment()] }),
    'PATCH /contacts/contact-1': ({ body }) => { saved.display_name = (body as typeof saved).display_name; saved.version += 1; return contact(); },
    'GET /conversations': () => pageOf([conversation()]), 'GET /conversations/conversation-1/messages': pageOf([]),
    'GET /appointments': () => [appointment()], 'GET /calendar-events': [],
    'GET /agenda/options': { calendars: [calendar], personal_calendars: [], services: [], contacts: [], integrations: 'fake', connection_state: 'DEMO' },
    'GET /appointments/reconciliation': () => ({ items: [{
      appointment_id: 'appointment-1', appointment_state: 'CONFIRMED', sync_state: 'SYNCED', contact_name: saved.display_name, calendar: calendar.id, calendar_name: 'Clínica',
      calendar_active: true, google_event_id: 'event-1', title: 'Consulta de avaliação', starts_at: '2026-09-24T14:00:00Z', ends_at: '2026-09-24T14:45:00Z', status: 'MATCHED',
    }], unavailable_calendars: [] }),
  });
}

function open(page: string) {
  window.history.replaceState(null, '', `/#${page}`);
  render(<ApiProvider><App /></ApiProvider>);
}

const appointmentPanel = () => screen.getByRole('complementary', { name: 'Detalhes da consulta' });
const openers = {
  contactos: () => screen.findByRole('button', { name: 'Ana Fictícia' }),
  mensagens: () => screen.findByRole('button', { name: 'Ver contacto' }),
  agenda: async () => {
    fireEvent.click(await screen.findByRole('button', { name: /Ana Fictícia/ }));
    return within(appointmentPanel()).getByRole('button', { name: 'Abrir contacto' });
  },
};

beforeEach(() => {
  fakeDialogs();
  vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true });
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); window.history.replaceState(null, '', '/'); });

it.each(['contactos', 'mensagens', 'agenda'] as const)('opens the same record from #%s, which then shows what was changed in it', async (page) => {
  clinic();
  open(page);
  const opener = await openers[page]();
  opener.focus();
  fireEvent.click(opener);

  const dialog = await screen.findByRole('dialog', { name: 'Ana Fictícia' });
  expect(await within(dialog).findByText('Sem interesse indicado · Landing page')).toBeInTheDocument();
  expect(within(dialog).getByText('24/09/2026, 15:00')).toBeInTheDocument();
  expect(within(dialog).getByText('Ana WA · Aguarda clínica')).toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Editar dados' }));
  fireEvent.change(within(dialog).getByLabelText('Nome'), { target: { value: 'Ana Nova' } });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar dados' }));
  await within(dialog).findByText('Dados guardados.');
  fireEvent.click(within(dialog).getByRole('button', { name: 'Fechar janela' }));

  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  await waitFor(() => expect(screen.queryByText('Ana Fictícia')).not.toBeInTheDocument());
  expect(screen.getAllByText('Ana Nova').length).toBeGreaterThan(0);
  expect(opener.isConnected).toBe(true);
  await waitFor(() => expect(opener).toHaveFocus());
});

it('offers no contact for a conversation without one', async () => {
  clinic({ contact: null, contact_name: null, display_name: 'Ana WA', link_state: 'UNLINKED' });
  open('mensagens');

  expect(await screen.findByRole('button', { name: 'Associar contacto' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Ver contacto' })).not.toBeInTheDocument();
});

it('names where a contact came from the same way in the agenda', async () => {
  clinic();
  open('agenda');
  await openers.agenda();

  expect(appointmentPanel()).toHaveTextContent('Landing page');
});
