import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import type { Schemas } from '../api/client';
import App from '../App';

const initial: Schemas['Appointment'] = {
  id: '00000000-0000-4000-8000-000000000001', contact: '00000000-0000-4000-8000-000000000002',
  contact_name: 'Contacto Ações Teste', service_name: 'Consulta API', contact_source: 'MANUAL', contact_stage: 'PRIMEIRA_CONSULTA_MARCADA',
  calendar_name: 'Clínica', owner_name: 'Equipa Teste', calendar: '00000000-0000-4000-8000-000000000003', service: null,
  starts_at: '2026-09-24T09:00:00Z', ends_at: '2026-09-24T09:30:00Z', state: 'CONFIRMED', sync_state: 'SYNCED',
  version: 7, has_pending_change: false, is_first_consultation: true, time_zone: 'Europe/Lisbon', client_request_key: '00000000-0000-4000-8000-000000000004',
};
let record: Schemas['Appointment'] & { has_pending_change?: boolean };
let pendingIntent: Record<string, unknown> | undefined;
let external = false;
let conflict = false;
let domainRefusal = false;
let networkFailure = false;
let pause = false;
let release: (() => void) | undefined;
let writes: { action: string; body: Record<string, unknown> }[];
let responseStage: string;
const setup = () => render(<ApiProvider><App /></ApiProvider>);
const panel = () => screen.getByRole('complementary', { name: 'Detalhes da consulta' });
async function openDetails() { fireEvent.click(await screen.findByRole('button', { name: /Contacto Ações Teste/ })); return panel(); }
async function reschedule() {
  fireEvent.click(within(panel()).getByRole('button', { name: 'Reagendar consulta' }));
  const dialog = await screen.findByRole('dialog', { name: /Reagendar/ });
  expect(within(dialog).getByLabelText('Data')).toHaveFocus();
  fireEvent.change(within(dialog).getByLabelText('Data'), { target: { value: '2026-09-25' } });
  fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '11:00' } });
  fireEvent.submit(dialog.querySelector('form')!);
  return dialog;
}
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] }); vi.setSystemTime(new Date('2026-09-24T11:00:00Z'));
  localStorage.clear(); record = { ...initial }; external = false; conflict = false; domainRefusal = false; networkFailure = false;
  pause = false; release = undefined; pendingIntent = undefined; writes = []; responseStage = 'REALIZADA';
  window.history.replaceState(null, '', '/#agenda');
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
  vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
    const url = new URL(request.url);
    const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
    if (url.pathname.endsWith('/me')) return json({ id: 'staff-test', username: 'staff', display_name: 'Equipa Teste', role: 'STAFF' });
    if (url.pathname.endsWith('/agenda/options')) return json({ calendars: [{ id: initial.calendar, label: 'Clínica', time_zone: 'Europe/Lisbon' }], services: [], contacts: [], integrations: 'fake', connection_state: 'DEMO' });
    if (url.pathname.endsWith('/calendar-events')) return json(external ? [{ id: 'google-only', calendar: initial.calendar, title: 'Evento externo Teste', starts_at: initial.starts_at, ends_at: initial.ends_at }] : []);
    if (url.pathname.endsWith('/appointments/reconciliation')) return json({ items: external ? [{
      appointment_id: null, calendar: initial.calendar, calendar_name: 'Clínica', calendar_active: true,
      google_event_id: 'google-only', appointment_state: null, sync_state: null, contact_name: null,
      title: 'Evento externo Teste', starts_at: initial.starts_at, ends_at: initial.ends_at, status: 'GOOGLE_ONLY',
    }] : [{
      appointment_id: record.id, calendar: record.calendar, calendar_name: record.calendar_name, calendar_active: true,
      google_event_id: 'linked', appointment_state: record.state, sync_state: record.sync_state,
      contact_name: record.contact_name, title: record.service_name,
      starts_at: record.starts_at, ends_at: record.ends_at, status: 'MATCHED',
    }], unavailable_calendars: [] });
    if (url.pathname.endsWith('/appointments') && request.method === 'GET') return json(external ? [] : [record]);
    if (url.pathname.endsWith('/calendars/sync')) return json({ synced: 1 });
    if (url.pathname.endsWith('/staff') || url.pathname.endsWith('/services')) return json([]);
    if (url.pathname.endsWith(`/contacts/${initial.contact}/record`)) return json({
      contact: { id: initial.contact, display_name: initial.contact_name, phone: null, email: null, address: null, has_citizen_card: false, source: 'MANUAL', campaign: null,
        entered_at: initial.starts_at, last_activity_at: initial.starts_at, archived_at: null, version: 1 },
      card: { id: 'card-test', contact: initial.contact, contact_name: initial.contact_name, contact_source: 'MANUAL', last_activity_at: initial.starts_at, stage: record.contact_stage,
        stage_entered_at: initial.starts_at, service_of_interest: null, owner: null, owner_name: null, withdrawal_reason: '', version: 1 },
      conversations: [], appointments: [record],
    });
    const match = url.pathname.match(/\/appointments\/([^/]+)\/(reschedule|cancel|attendance|retry)$/);
    if (match && request.method === 'POST') {
      expect(match[1]).toBe(initial.id);
      const action = match[2], body = await request.json() as Record<string, unknown>;
      writes.push({ action, body });
      if (networkFailure) { pendingIntent = body; record = { ...record, sync_state: 'FAILED', has_pending_change: true }; throw new TypeError('Falha de rede de teste'); }
      if (domainRefusal) return json({error:{code:'domain_error',message:'Escolha um horário futuro.'}},400);
      if (conflict) return json({ error: { code: 'version_conflict', message: 'A consulta foi alterada. Atualize a agenda.' } }, 409);
      if (pause) await new Promise<void>((resolve) => { release = resolve; });
      record = { ...record, version: (record.version ?? 1) + 1, sync_state: 'SYNCED' };
      if (action === 'reschedule') record = { ...record, starts_at: String(body.starts_at), ends_at: String(body.ends_at) };
      if (action === 'retry') {
        expect(body).toEqual({ version: 7 });
        record = { ...record, ...(pendingIntent ? { starts_at: String(pendingIntent.starts_at), ends_at: String(pendingIntent.ends_at) } : {}), has_pending_change: false };
        pendingIntent = undefined;
      }
      if (action === 'cancel') record = { ...record, state: 'CANCELLED' };
      if (action === 'attendance') record = { ...record, state: body.attended ? 'ATTENDED' : 'NO_SHOW', contact_stage: responseStage };
      return json(record);
    }
    throw new Error(`Unexpected API request: ${request.method} ${url.pathname}`);
  }));
});
afterEach(() => { release?.(); cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

it('reschedules the selected persisted ID with its current version and Lisbon instants, surviving reload', async () => {
  setup(); await openDetails(); await reschedule();
  await waitFor(() => expect(writes).toHaveLength(1));
  expect(writes[0]).toEqual({ action: 'reschedule', body: { version: 7, starts_at: '2026-09-25T10:00:00.000Z', ends_at: '2026-09-25T10:30:00.000Z' } });
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  cleanup(); setup(); await openDetails();
  expect(panel()).toHaveTextContent('25/09/2026'); expect(panel()).toHaveTextContent('11:00');
});

it('requires explicit cancellation and sends the reason and current version, surviving reload', async () => {
  setup(); await openDetails();
  fireEvent.change(within(panel()).getByLabelText('Estado'), { target: { value: 'Cancelado' } });
  const dialog = await screen.findByRole('dialog', { name: /Cancelar consulta/ });
  expect(writes).toHaveLength(0);
  expect(within(dialog).getByLabelText(/Motivo/)).toHaveFocus();
  fireEvent.change(within(dialog).getByLabelText(/Motivo/), { target: { value: 'Indisponibilidade de teste' } });
  fireEvent.submit(dialog.querySelector('form')!);
  await waitFor(() => expect(writes).toHaveLength(1));
  expect(writes[0]).toEqual({ action: 'cancel', body: { version: 7, reason: 'Indisponibilidade de teste' } });
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  await waitFor(() => expect(within(panel()).getByRole('button', {name: 'Fechar detalhes'})).toHaveFocus());
  cleanup(); setup(); await openDetails(); expect(panel()).toHaveTextContent('Cancelado');
});

it.each([{ name: 'Compareceu', attended: true, state: 'CONFIRMED' }, { name: 'Não compareceu', attended: false, state: 'EXPIRED' }] as const)(
  'records $name for an ended $state appointment and displays server stage metadata after reload', async ({ name, attended, state }) => {
    record.state = state; responseStage = 'DESISTIU';
    setup(); await openDetails();
    fireEvent.change(within(panel()).getByLabelText('Estado'), { target: { value: name } });
    await waitFor(() => expect(writes).toHaveLength(1));
    expect(writes[0]).toEqual({ action: 'attendance', body: { version: 7, attended } });
    await waitFor(() => expect(record.state).toBe(attended ? 'ATTENDED' : 'NO_SHOW'));
    cleanup(); setup(); await openDetails(); expect(panel()).toHaveTextContent(name);
    fireEvent.click(within(panel()).getByRole('button', { name: 'Abrir contacto' }));
    const dialog = await screen.findByRole('dialog', { name: initial.contact_name });
    expect(within(dialog).getByLabelText('Etapa da jornada')).toHaveDisplayValue('Desistiu');
    expect(within(dialog).queryByRole('button', { name: /Guardar no exemplo/ })).not.toBeInTheDocument();
  },
);

it('does not enable attendance while the appointment is still in progress', async () => {
  vi.setSystemTime(new Date('2026-09-24T09:15:00Z'));
  setup(); await openDetails();
  expect(panel()).toHaveTextContent('A presença fica disponível depois do fim da consulta');
  for (const name of ['Compareceu', 'Não compareceu']) {
    expect(within(panel()).getByRole('option', { name })).toBeDisabled();
  }
  expect(within(panel()).getByLabelText('Estado')).toBeEnabled();
  expect(within(panel()).getByRole('button', { name: 'Reagendar consulta' })).toBeEnabled();
  expect(writes).toHaveLength(0);
});

it.each([
  ['CANCELLED', 'Esta consulta foi cancelada'],
  ['ATTENDED', 'A presença já foi registada'],
  ['NO_SHOW', 'A presença já foi registada'],
] as const)('explains why actions are unavailable for a %s appointment', async (state, explanation) => {
  record.state = state;
  setup(); await openDetails();
  expect(panel()).toHaveTextContent(explanation);
  expect(within(panel()).getByRole('button', { name: 'Reagendar consulta' })).toBeDisabled();
  expect(within(panel()).getByLabelText('Estado')).toBeDisabled();
  expect(writes).toHaveLength(0);
});

it('keeps external Google-only events read-only without CRM/contact actions', async () => {
  external = true; setup();
  fireEvent.click(await screen.findByRole('button', { name: /Evento externo Teste/ }));
  expect(panel()).toHaveTextContent(/Só leitura|leitura/);
  for (const name of ['Reagendar', 'Abrir contacto']) {
    const control = within(panel()).queryByRole('button', { name });
    if (control) expect(control).toBeDisabled();
  }
  expect(writes).toHaveLength(0);
});

it('announces stale-version conflicts without pretending the appointment changed', async () => {
  conflict = true; setup(); await openDetails(); const dialog = await reschedule();
  expect(await within(dialog).findByRole('alert')).toHaveTextContent(/alterada|atualiz/i);
  expect(record.starts_at).toBe(initial.starts_at);
  expect(panel()).toHaveTextContent('24/09/2026');
  expect(screen.getAllByRole('status').every((status) => !/reagendada|alterações guardadas/i.test(status.textContent ?? ''))).toBe(true);
});

it('directs a provider conflict to agenda refresh without offering an impossible retry', async () => {
  record = { ...record, sync_state: 'CONFLICT', has_pending_change: false };
  setup(); await openDetails();
  expect(panel()).toHaveTextContent(/conflito.*atualize a agenda/i);
  expect(within(panel()).queryByRole('button', { name: 'Retomar sincronização' })).not.toBeInTheDocument();
  expect(within(panel()).getByRole('button', { name: 'Reagendar consulta' })).toBeDisabled();
  expect(within(panel()).getByLabelText('Estado')).toBeDisabled();
  expect(writes).toHaveLength(0);
});

it.each(['FAILED', 'PENDING'] as const)('offers retry for a %s initial booking without a pending change', async (syncState) => {
  record = { ...record, sync_state: syncState, has_pending_change: false };
  setup(); await openDetails();
  expect(panel()).toHaveTextContent(/sincronização por confirmar.*retome a sincronização/i);
  fireEvent.click(within(panel()).getByRole('button', { name: 'Retomar sincronização' }));
  await waitFor(() => expect(writes).toContainEqual({ action: 'retry', body: { version: 7 } }));
  await waitFor(() => expect(record.sync_state).toBe('SYNCED'));
});

it('prevents duplicate changes while provider confirmation is pending', async () => {
  pause = true; setup(); await openDetails(); const dialog = await reschedule();
  fireEvent.submit(dialog.querySelector('form')!);
  await waitFor(() => expect(writes).toHaveLength(1));
  expect(record.starts_at).toBe(initial.starts_at);
  release?.(); await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
});

it('recovers a server-held pending change after reload using only its current version', async () => {
  networkFailure = true; setup(); await openDetails(); const dialog = await reschedule();
  expect(await within(dialog).findByRole('alert')).toHaveTextContent(/rede|confirmar|sincroniz/i);
  const original = writes[0]; expect(original.body.version).toBe(7);
  cleanup(); networkFailure = false; setup(); await openDetails();
  fireEvent.click(within(panel()).getByRole('button', { name: 'Retomar sincronização' }));
  await waitFor(() => expect(writes).toHaveLength(2)); expect(writes[1]).toEqual({ action: 'retry', body: { version: 7 } });
  await waitFor(() => expect(record.sync_state).toBe('SYNCED'));
  cleanup(); setup(); await openDetails(); expect(panel()).toHaveTextContent('25/09/2026');
  expect(within(panel()).queryByRole('button', { name: 'Retomar sincronização' })).not.toBeInTheDocument();
});

it('allows correcting and resubmitting a definite business-rule refusal', async () => {
  domainRefusal = true; setup(); await openDetails(); const dialog = await reschedule();
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('horário futuro');
  expect(within(dialog).getByLabelText('Data')).toBeEnabled();
  fireEvent.change(within(dialog).getByLabelText('Data'), { target: { value: '2026-09-26' } });
  domainRefusal = false; fireEvent.submit(dialog.querySelector('form')!);
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(writes[1].body.starts_at).toBe('2026-09-26T10:00:00.000Z');
});
