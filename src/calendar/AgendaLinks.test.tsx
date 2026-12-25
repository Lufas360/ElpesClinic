import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { failure, fakeApi, fakeDialogs, later } from '../test/fakeApi';
import ConnectedAgenda from './ConnectedAgenda';

const appointment = (id: string, name: string, changes: object = {}) => ({
  id, contact: `contact-${id}`, contact_name: name, contact_source: 'MANUAL', contact_stage: 'NOVO_CONTACTO', service: null, service_name: 'Consulta de avaliação', calendar: 'c-1', calendar_name: 'Clínica',
  owner_name: 'Equipa Receção', state: 'CONFIRMED', sync_state: 'SYNCED', starts_at: '2026-11-12T10:00:00Z', ends_at: '2026-11-12T10:30:00Z', time_zone: 'Europe/Lisbon', version: 1, has_pending_change: false,
  is_first_consultation: true, client_request_key: id, ...changes,
});
type Row = ReturnType<typeof appointment>;
const inventory = (rows: Row[]) => ({ unavailable_calendars: [], items: rows.map((row) => ({
  appointment_id: row.id, appointment_version: row.version, calendar: 'c-1', calendar_name: 'Clínica', calendar_active: true, google_event_id: `g-${row.id}`, appointment_state: row.state, sync_state: row.sync_state,
  contact_name: row.contact_name, title: row.service_name, starts_at: row.starts_at, ends_at: row.ends_at, status: 'MATCHED', pending_export_target: null,
})) });
const ROWS = 'GET /appointments', INVENTORY = 'GET /appointments/reconciliation';
const ofMonth = (rows: Row[]) => ({ query }: { query: Record<string, string> }) => rows.filter(({ starts_at }) => Date.parse(starts_at) >= Date.parse(query.start) && Date.parse(starts_at) < Date.parse(query.end));

function open(rows: Row[], answers: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({
    [ROWS]: ofMonth(rows), [INVENTORY]: (call) => inventory(ofMonth(rows)(call)), 'GET /calendar-events': [], 'POST /calendars/sync': { synced: 1 }, 'GET /google-calendar/connection': { state: 'DEMO' },
    'GET /me': { id: 'staff-1', username: 'rececao', display_name: 'Equipa Receção', role: 'STAFF' },
    'GET /agenda/options': { calendars: [{ id: 'c-1', label: 'Clínica' }], personal_calendars: [], services: [{ id: 's-1', label: 'Consulta de avaliação' }], contacts: [], integrations: 'fake', connection_state: 'DEMO' }, ...answers,
  });
  const client = createQueryClient();
  const page = (id: string, month: string) => <ApiProvider client={client}><ConnectedAgenda opens={{ page: 'agenda', id, month }} /></ApiProvider>;
  const view = render(page('ana', '2026-11'));
  return { api, client, follow: (id: string, month: string) => view.rerender(page(id, month)) };
}
const details = () => screen.queryByRole('complementary', { name: 'Detalhes da consulta' });
const missing = () => screen.queryByText(/^A consulta pedida não está na agenda deste mês/);

beforeEach(() => { fakeDialogs(); vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true }); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

it('opens the appointment that a link asked for, in its month, once', async () => {
  const { api, client } = open([appointment('ana', 'Ana Teste'), appointment('rui', 'Rui Teste')]);

  await waitFor(() => expect(details()).toHaveTextContent('Ana Teste'));
  expect(screen.getByRole('heading', { name: 'Novembro de 2026' })).toBeInTheDocument();
  expect(within(details()!).getByRole('button', { name: 'Fechar detalhes' })).toHaveFocus();
  expect(new Set(api.to(ROWS).map(({ query }) => query.start))).toEqual(new Set(['2026-11-01T00:00:00.000Z']));

  fireEvent.click(screen.getByRole('button', { name: 'Fechar detalhes' }));
  await act(async () => { await client.refetchQueries({ type: 'active' }); });
  expect(details()).not.toBeInTheDocument();
  expect(missing()).not.toBeInTheDocument();
});

it('says that it is not there once everything was read, and opens it where staff find it', async () => {
  const [waiting, answer] = later();
  const rows = [appointment('rui', 'Rui Teste'), appointment('ana', 'Ana Teste', { starts_at: '2026-12-03T10:00:00Z', ends_at: '2026-12-03T10:30:00Z' })];
  const { api } = open(rows, { [INVENTORY]: waiting });
  await screen.findByText('Demonstração · dados guardados no backend.');
  expect(missing()).not.toBeInTheDocument();
  expect(screen.queryByText('Nenhuma consulta neste mês.')).not.toBeInTheDocument();

  api.answers[INVENTORY] = (call) => inventory(ofMonth(rows)(call));
  await answer(inventory([rows[0]]));
  await waitFor(() => expect(missing()).toHaveAttribute('role', 'status'));
  fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
  await waitFor(() => expect(details()).toHaveTextContent('Ana Teste'));
  expect(missing()).not.toBeInTheDocument();
});

it('opens the next one that a link asks for, and the same one again', async () => {
  const { follow } = open([appointment('ana', 'Ana Teste'), appointment('eva', 'Eva Teste', { starts_at: '2026-12-03T10:00:00Z', ends_at: '2026-12-03T10:30:00Z' })]);
  await waitFor(() => expect(details()).toHaveTextContent('Ana Teste'));

  follow('eva', '2026-12');
  await waitFor(() => expect(details()).toHaveTextContent('Eva Teste'));
  fireEvent.click(screen.getByRole('button', { name: 'Mês anterior' }));
  await waitFor(() => expect(details()).not.toBeInTheDocument());
  follow('eva', '2026-12');
  await waitFor(() => expect(details()).toHaveTextContent('Eva Teste'));
});

it('shows the month of what was booked', async () => {
  const rows = [appointment('ana', 'Ana Teste')], booked = appointment('eva', 'Eva Teste', { starts_at: '2026-12-31T23:30:00Z', ends_at: '2027-01-01T00:00:00Z' });
  open(rows, { 'POST /appointments': () => { rows.push(booked); return booked; } });
  await waitFor(() => expect(screen.getByRole('button', { name: 'Nova consulta' })).toBeEnabled());
  fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
  const dialog = await screen.findByRole('dialog', { name: 'Nova consulta' });
  await waitFor(() => expect(within(dialog).getByRole('button', { name: 'Guardar consulta' })).toBeEnabled());
  for (const [field, value] of [['Nome', 'Eva Teste'], ['Data', '2026-12-31'], ['Hora', '23:30']]) fireEvent.change(within(dialog).getByLabelText(field), { target: { value } });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));

  expect(await screen.findByRole('heading', { name: 'Dezembro de 2026' })).toBeInTheDocument();
  expect(await screen.findByRole('button', { name: /Eva Teste/ })).toBeInTheDocument();
});

it('leaves it at what staff choose instead', async () => {
  const rows = [appointment('rui', 'Rui Teste')];
  const { client } = open(rows);
  await waitFor(() => expect(missing()).toBeInTheDocument());
  fireEvent.click(screen.getByRole('button', { name: /Rui Teste/ }));
  expect(missing()).not.toBeInTheDocument();

  rows.push(appointment('ana', 'Ana Teste'));
  await act(async () => { await client.refetchQueries({ type: 'active' }); });
  await screen.findByRole('button', { name: /Ana Teste/ });
  expect(details()).toHaveTextContent('Rui Teste');
});

it('says nothing about it while staff may not see the agenda', async () => {
  open([], { [ROWS]: failure(401, 'not_authenticated', 'Inicie sessão para continuar.') });

  expect(await screen.findByRole('alert')).toHaveTextContent('Inicie sessão para continuar.');
  expect(missing()).not.toBeInTheDocument();
});
