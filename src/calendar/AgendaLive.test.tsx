import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { failure, fakeApi, fakeDialogs } from '../test/fakeApi';
import ConnectedAgenda from './ConnectedAgenda';

const appointment = (id: string, name: string, changes: object = {}) => ({
  id, contact: `contact-${id}`, contact_name: name, contact_source: 'MANUAL', contact_stage: 'NOVO_CONTACTO', service: null, service_name: 'Consulta de avaliação', calendar: 'c-1', calendar_name: 'Clínica',
  owner_name: 'Equipa Receção', state: 'CONFIRMED', sync_state: 'SYNCED', starts_at: '2026-09-25T09:00:00Z', ends_at: '2026-09-25T09:30:00Z', time_zone: 'Europe/Lisbon', version: 1, has_pending_change: false,
  is_first_consultation: true, client_request_key: id, ...changes,
});
type Row = ReturnType<typeof appointment>;
const inventory = (rows: Row[]) => ({ unavailable_calendars: [], items: rows.map((row) => ({
  appointment_id: row.id, appointment_version: row.version, calendar: 'c-1', calendar_name: 'Clínica', calendar_active: true, google_event_id: `g-${row.id}`, appointment_state: row.state, sync_state: row.sync_state,
  contact_name: row.contact_name, title: row.service_name, starts_at: row.starts_at, ends_at: row.ends_at, status: 'MATCHED', pending_export_target: null,
})) });
const ROWS = 'GET /appointments', INVENTORY = 'GET /appointments/reconciliation', EVENTS = 'GET /calendar-events';

async function open() {
  let rows = [appointment('1', 'Ana Teste')];
  const api = fakeApi({
    [ROWS]: () => rows, [INVENTORY]: () => inventory(rows), [EVENTS]: [], 'POST /calendars/sync': { synced: 1 }, 'GET /google-calendar/connection': { state: 'DEMO' },
    'GET /me': { id: 'staff-1', username: 'rececao', display_name: 'Equipa Receção', role: 'STAFF' },
    'GET /agenda/options': { calendars: [{ id: 'c-1', label: 'Clínica' }], personal_calendars: [], services: [], contacts: [], integrations: 'fake', connection_state: 'DEMO' },
  });
  render(<ApiProvider client={createQueryClient()}><ConnectedAgenda query="" /></ApiProvider>);
  await screen.findByRole('button', { name: /Ana Teste/ });
  await waitFor(() => expect(api.to('POST /calendars/sync')).toHaveLength(1));
  await act(async () => { await vi.advanceTimersByTimeAsync(1_000); });
  return { api, saved: (next: Row[]) => { rows = next; } };
}

beforeEach(() => { fakeDialogs(); vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true }); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

it('shows what a colleague books or cancels while it is open', async () => {
  const { saved } = await open();
  saved([appointment('1', 'Ana Teste', { state: 'CANCELLED', version: 2 }), appointment('2', 'Rui Teste')]);
  await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });

  expect(await screen.findByRole('button', { name: /Rui Teste/ })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: /Ana Teste/ })).toHaveTextContent('Cancelado');
});

it('shows nobody any more once the session ended', async () => {
  const { api } = await open();
  api.answers[ROWS] = failure(401, 'not_authenticated', 'Inicie sessão para continuar.');
  await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });

  expect(await screen.findByRole('alert')).toHaveTextContent('Inicie sessão para continuar.');
  expect(screen.queryByText(/Ana Teste/)).not.toBeInTheDocument();
});

it('asks Google again only when something changed', async () => {
  const { api, saved } = await open();
  const before = [api.to(INVENTORY).length, api.to(EVENTS).length];
  const polls = api.to(ROWS).length;
  for (const more of [1, 2]) {
    await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });
    await waitFor(() => expect(api.to(ROWS).length).toBeGreaterThanOrEqual(polls + more));
  }

  expect([api.to(INVENTORY).length, api.to(EVENTS).length]).toEqual(before);
  saved([appointment('1', 'Ana Teste', { version: 2 })]);
  await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });
  await waitFor(() => expect(api.to(INVENTORY).length).toBe(before[0] + 1));
});

it('shows the name that a colleague gave somebody meanwhile, without asking Google', async () => {
  const { api, saved } = await open();
  const before = api.to(INVENTORY).length;
  saved([appointment('1', 'Ana Silva Teste')]);
  await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });

  expect(await screen.findByRole('button', { name: /Ana Silva Teste/ })).toBeInTheDocument();
  expect(api.to(INVENTORY)).toHaveLength(before);
});

it('keeps what is being typed while it reads again', async () => {
  const { saved } = await open();
  fireEvent.click(screen.getByRole('button', { name: /Nova consulta/ }));
  fireEvent.change(await screen.findByLabelText('Nome'), { target: { value: 'Eva a meio' } });
  saved([appointment('1', 'Ana Teste'), appointment('2', 'Rui Teste')]);
  await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });

  expect(screen.getByLabelText('Nome')).toHaveValue('Eva a meio');
});
