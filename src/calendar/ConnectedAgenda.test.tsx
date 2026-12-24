import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import App from '../App';

const row = { id: '00000000-0000-4000-8000-000000000001', contact: '00000000-0000-4000-8000-000000000002',
  contact_name: 'Nome Backend Teste', service_name: 'Consulta API', contact_source: 'MANUAL', contact_stage: 'NOVO_CONTACTO',
  calendar_name: 'Clínica', owner_name: 'Equipa Teste', calendar: '00000000-0000-4000-8000-000000000003', service: null,
  starts_at: '2026-09-24T09:00:00Z', ends_at: '2026-09-24T09:30:00Z', state: 'CONFIRMED', sync_state: 'SYNCED',
  version: 1, is_first_consultation: true, time_zone: 'Europe/Lisbon', client_request_key: '00000000-0000-4000-8000-000000000004' };
let records: Array<Omit<typeof row, 'calendar'> & { calendar: string | null }> = [row];
let fail = false;
let externalFailure = false;
let disconnected = false;
let integrationMode: 'fake' | 'live' = 'fake';
let externalCode = 'server_error';
let externalRecords: { id: string; calendar: string; title: string; starts_at: string; ends_at: string }[] = [];
let inventoryOverride: unknown[] | null = null;
let inventoryUnavailable = false;
let personalInventoryOverride: unknown[] = [];
let personalInventoryUnavailable = false;
let personalInventoryFailure = false;
let clinicSyncFailure = false;
let personalSyncFailure = false;
let personalSyncCalls = 0;
let existingContacts: { id: string; display_name: string }[] = [];
let postFailure = false;
let postDomain = false;
let finishPost: (() => void) | undefined;
let pausePost = false;
let bodies: Record<string, unknown>[] = [];
let reconciliationWrites: { path: string; body: Record<string, unknown> }[] = [];
let pauseReconciliation = false;
let finishReconciliation: (() => void) | undefined;
let ranges: string[] = [];
let oauthStarts = 0;
let personalConnected = false;
let selectionSaves: string[][] = [];
let choiceFailure = false;
let accessLost = false;
let personalRevoked = false;
let revocationViaEvents = false;
let connectionStatusReads = 0;
let clinicUnavailable = false;
let personalUnavailable = false;
let choiceRevoked = false;
function setup() { render(<ApiProvider><App /></ApiProvider>); }
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] }); vi.setSystemTime(new Date('2026-09-24T09:00:00Z'));
  localStorage.clear(); records = [row]; fail = false; externalFailure = false; disconnected = false; integrationMode = 'fake'; externalCode = 'server_error'; externalRecords = []; inventoryOverride = null; inventoryUnavailable = false; personalInventoryOverride = []; personalInventoryUnavailable = false; personalInventoryFailure = false; clinicSyncFailure = false; personalSyncFailure = false; personalSyncCalls = 0; existingContacts = []; postFailure = false; postDomain = false; pausePost = false; finishPost = undefined; bodies = []; reconciliationWrites = []; pauseReconciliation = false; finishReconciliation = undefined; ranges = []; oauthStarts = 0; personalConnected = false; selectionSaves = []; choiceFailure = false; accessLost = false; personalRevoked = false; revocationViaEvents = false; connectionStatusReads = 0; clinicUnavailable = false; personalUnavailable = false; choiceRevoked = false;
  window.history.replaceState(null, '', '/#agenda');
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
  vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
    const url = new URL(request.url); let body: unknown = {};
    if (url.pathname.endsWith('/journey/board')) body = []; // coming back from Google can show the dashboard
    if (url.pathname.endsWith('/follow-ups')) body = { count: 0, next: null, previous: null, results: [] };
    if (url.pathname.endsWith('/me')) body = { id: 'staff-test', username: 'staff', display_name: 'Equipa Teste', role: 'STAFF' };
    if (url.pathname.endsWith('/agenda/options')) body = { calendars: [{ id: row.calendar, label: 'Clínica', time_zone: 'Europe/Lisbon' }], personal_calendars: personalConnected ? [{ id: 'personal-row', label: 'Pessoal' }] : [], services: [{ id: 'service-test', label: 'Consulta API' }], contacts: existingContacts, integrations: integrationMode, connection_state: disconnected ? 'DISCONNECTED' : integrationMode === 'fake' ? 'DEMO' : 'CONFIGURED' };
    if (url.pathname.endsWith('/calendar-events')) { body = externalRecords; if (externalFailure) return new Response(JSON.stringify({ error: { code: externalCode, message: 'Falha externa' } }), { status: 500, headers: { 'Content-Type': 'application/json' } }); if (personalRevoked || clinicUnavailable || personalUnavailable) return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json', ...(personalRevoked ? { 'X-Personal-Calendar-Status': 'reconnect_required' } : {}), ...(personalUnavailable ? { 'X-Personal-Calendar-Status': 'unavailable' } : {}), ...(clinicUnavailable ? { 'X-Clinic-Calendar-Status': 'unavailable' } : {}) } }); }
    if (url.pathname.endsWith('/appointments/reconciliation')) body = { items: inventoryOverride ?? [
      ...records.filter((item) => item.calendar).map((item) => ({ appointment_id: item.id, calendar: item.calendar, calendar_name: item.calendar_name, calendar_active: true, google_event_id: `event-${item.id}`, appointment_state: item.state, sync_state: item.sync_state, contact_name: item.contact_name, title: item.service_name, starts_at: item.starts_at, ends_at: item.ends_at, status: 'MATCHED' })),
      ...externalRecords.filter((item) => item.calendar === row.calendar).map((item) => ({ appointment_id: null, calendar: item.calendar, calendar_name: 'Clínica', calendar_active: true, google_event_id: item.id, appointment_state: null, sync_state: null, contact_name: null, title: item.title, starts_at: item.starts_at, ends_at: item.ends_at, status: 'GOOGLE_ONLY' })),
    ], unavailable_calendars: inventoryUnavailable ? [row.calendar] : [] };
    if (url.pathname.endsWith('/appointments/reconciliation/personal')) { if (personalInventoryFailure) return new Response(JSON.stringify({ error: { code: 'provider_unavailable', message: 'Falha pessoal' } }), { status: 503, headers: { 'Content-Type': 'application/json' } }); body = { items: personalInventoryOverride, unavailable_calendars: personalInventoryUnavailable ? ['personal-row'] : [], reconnect_required: personalRevoked }; }
    if (url.pathname.includes('/reconciliation/') && request.method === 'POST') {
      reconciliationWrites.push({ path: url.pathname, body: await request.json() });
      if (pauseReconciliation) await new Promise<void>((resolve) => { finishReconciliation = resolve; });
      body = row;
    }
    if (url.pathname.endsWith('/appointments') && request.method === 'GET') {
      ranges.push(url.search); body = records;
      if (fail) return new Response(JSON.stringify({ error: { code: 'server_error', message: 'Falha de teste' } }), { status: 500, headers: { 'Content-Type': 'application/json' } });
    }
    if (url.pathname.endsWith('/appointments') && request.method === 'POST') { const sent = await request.json(); bodies.push(sent); if(postDomain) return new Response(JSON.stringify({error:{code:'domain_error',message:'Escolha um horário futuro.'}}),{status:400,headers:{'Content-Type':'application/json'}}); if (postFailure) throw new TypeError('Falha de rede de teste'); if (pausePost) await new Promise<void>((resolve) => { finishPost = resolve; }); records = [{ ...row, contact: sent.contact ?? row.contact, contact_name: sent.contact ? existingContacts.find((item) => item.id === sent.contact)?.display_name : sent.contact_name }]; body = records[0]; }
    if (url.pathname.endsWith('/calendars/sync')) { if (clinicSyncFailure) return new Response(JSON.stringify({ error: { code: 'calendar_authorization_required', message: 'Clínica indisponível' } }), { status: 400, headers: { 'Content-Type': 'application/json' } }); body = { synced: 1 }; }
    if (url.pathname.endsWith('/calendars/personal/sync')) { personalSyncCalls += 1; if (personalSyncFailure) return new Response(JSON.stringify({ error: { code: 'provider_unavailable', message: 'Falha pessoal' } }), { status: 503, headers: { 'Content-Type': 'application/json' } }); body = { synced: 1 }; }
    if (url.pathname.endsWith('/google-calendar/connection')) { connectionStatusReads += 1; body = { state: personalRevoked && (!revocationViaEvents || connectionStatusReads > 1) ? 'RECONNECT_REQUIRED' : personalConnected ? 'CONNECTED' : 'DISCONNECTED', connected_at: personalConnected || personalRevoked ? '2026-09-24T09:00:00Z' : null }; }
    if (url.pathname.endsWith('/google-calendar/calendars')) {
      if (choiceRevoked) { personalRevoked = true; return new Response(JSON.stringify({ error: { code: 'calendar_authorization_required', message: 'Volte a ligar' } }), { status: 400, headers: { 'Content-Type': 'application/json' } }); }
      if (choiceFailure) return new Response(JSON.stringify({ error: { code: 'provider_unavailable', message: 'Falha de teste' } }), { status: 503, headers: { 'Content-Type': 'application/json' } });
      body = { calendars: [{ id: 'personal@example.invalid', label: 'Pessoal', time_zone: 'Europe/Lisbon', selected: false, accessible: true }, ...(accessLost ? [{ id: 'lost@example.invalid', label: 'Perdido', time_zone: 'Europe/Lisbon', selected: true, accessible: false }] : [])] };
    }
    if (url.pathname.endsWith('/google-calendar/calendars/selection')) { selectionSaves.push((await request.json()).calendar_ids); body = { calendars: [{ id: 'personal@example.invalid', label: 'Pessoal', time_zone: 'Europe/Lisbon', selected: true, accessible: true }] }; }
    if (url.pathname.endsWith('/google-calendar/oauth/start')) { oauthStarts += 1; body = { authorization_url: `${window.location.origin}/#oauth-started` }; }
    return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });
  }));
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });
it('reads real API appointments, uses Lisbon month bounds and retains month/list views', async () => {
  setup(); expect(await screen.findByRole('button', { name: /Nome Backend Teste/ })).toBeInTheDocument();
  expect(ranges.some((range) => new URLSearchParams(range).get('start') === '2026-08-31T23:00:00.000Z')).toBe(true);
  expect(screen.queryByText('Mariana Costa')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Lista de compromissos' }));
  expect(screen.getByRole('table', { name: /Lista de compromissos/ })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
  await waitFor(() => expect(ranges.some((range) => new URLSearchParams(range).get('start') === '2026-09-30T23:00:00.000Z')).toBe(true));
});

it('shows the clinic union once and opens a review when a consultation exists on one side', async () => {
  inventoryOverride = [
    { appointment_id: row.id, calendar: row.calendar, calendar_name: 'Clínica', calendar_active: true, google_event_id: 'linked', appointment_state: 'CONFIRMED', sync_state: 'SYNCED', contact_name: row.contact_name, title: row.service_name, starts_at: row.starts_at, ends_at: row.ends_at, status: 'MATCHED' },
    { appointment_id: '00000000-0000-4000-8000-000000000005', calendar: row.calendar, calendar_name: 'Antigo', calendar_active: false, google_event_id: 'dev-fake', appointment_state: 'CONFIRMED', sync_state: 'SYNCED', contact_name: 'Contacto Antigo Teste', title: 'Consulta antiga', starts_at: '2026-09-24T10:00:00Z', ends_at: '2026-09-24T10:30:00Z', status: 'BACKEND_ONLY' },
    { appointment_id: null, calendar: row.calendar, calendar_name: 'Clínica', calendar_active: true, google_event_id: 'google-only', appointment_state: null, sync_state: null, contact_name: null, title: 'Consulta Google Teste', starts_at: '2026-09-24T11:00:00Z', ends_at: '2026-09-24T11:30:00Z', status: 'GOOGLE_ONLY' },
  ];
  externalRecords = [{ id: 'google-only', calendar: row.calendar, title: 'Consulta Google Teste', starts_at: '2026-09-24T11:00:00Z', ends_at: '2026-09-24T11:30:00Z' }];
  setup();
  expect(await screen.findByRole('button', { name: /Contacto Antigo Teste/ })).toBeInTheDocument();
  expect(screen.getAllByRole('button', { name: /Consulta Google Teste/ })).toHaveLength(1);
  const trigger = screen.getByRole('button', { name: 'Sincronizar consultas' });
  fireEvent.click(trigger);
  const dialog = screen.getByRole('dialog', { name: 'Sincronizar consultas' });
  expect(within(dialog).getByText(/Contacto Antigo Teste/)).toBeInTheDocument();
  expect(within(dialog).getAllByText(/Consulta Google Teste/).length).toBeGreaterThan(0);
  fireEvent(dialog, new Event('cancel', { cancelable: true }));
  expect(screen.queryByRole('dialog', { name: 'Sincronizar consultas' })).not.toBeInTheDocument();
  expect(trigger).toHaveFocus();
});

it('imports a selected Google event only after choosing a contact and confirming', async () => {
  existingContacts = [{ id: row.contact, display_name: 'Contacto Teste' }];
  inventoryOverride = [{ appointment_id: null, calendar: row.calendar, calendar_name: 'Clínica', calendar_active: true, google_event_id: 'google-only', google_etag: 'etag-test', appointment_state: null, sync_state: null, contact_name: null, title: 'Evento Teste', starts_at: row.starts_at, ends_at: row.ends_at, status: 'GOOGLE_ONLY' }];
  setup();
  fireEvent.click(await screen.findByRole('button', { name: 'Sincronizar consultas' }));
  const dialog = screen.getByRole('dialog', { name: 'Sincronizar consultas' });
  expect(reconciliationWrites).toHaveLength(0);
  fireEvent.change(within(dialog).getByLabelText('Contacto para Evento Teste'), { target: { value: row.contact } });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Importar Evento Teste' }));
  await waitFor(() => expect(reconciliationWrites).toHaveLength(1));
  expect(reconciliationWrites[0]).toEqual({ path: '/api/v1/appointments/reconciliation/import', body: { calendar: row.calendar, google_event_id: 'google-only', reviewed_etag: 'etag-test', contact: row.contact } });
});

it('imports a personal event while the clinic calendar is unavailable', async () => {
  integrationMode = 'live'; personalConnected = true; disconnected = true;
  inventoryUnavailable = true; clinicSyncFailure = true;
  existingContacts = [{ id: row.contact, display_name: 'Contacto Teste' }];
  personalInventoryOverride = [{ calendar: 'personal-row', calendar_name: 'Pessoal', google_event_id: 'personal-event', google_etag: 'personal-etag', title: 'Evento Pessoal Teste', starts_at: row.starts_at, ends_at: row.ends_at, status: 'GOOGLE_ONLY' }];
  externalRecords = [{ id: 'personal-event', calendar: 'personal-row', title: 'Evento Pessoal Teste', starts_at: row.starts_at, ends_at: row.ends_at }];
  setup();
  const trigger = await screen.findByRole('button', { name: 'Sincronizar consultas' });
  expect(personalSyncCalls).toBeGreaterThan(0);
  await waitFor(() => expect(screen.getAllByRole('alert')).toHaveLength(1));
  expect(screen.getByRole('alert')).toHaveTextContent(/O calendário Google pessoal continua disponível/);
  fireEvent.click(trigger);
  const dialog = screen.getByRole('dialog', { name: 'Sincronizar consultas' });
  expect(within(dialog).getByText(/· Pessoal$/)).toBeInTheDocument();
  fireEvent.change(within(dialog).getByLabelText('Contacto para Evento Pessoal Teste'), { target: { value: row.contact } });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Importar Evento Pessoal Teste' }));
  await waitFor(() => expect(reconciliationWrites).toHaveLength(1));
  expect(reconciliationWrites[0]).toEqual({ path: '/api/v1/appointments/reconciliation/personal/import', body: { calendar: 'personal-row', google_event_id: 'personal-event', reviewed_etag: 'personal-etag', contact: row.contact } });
  await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Sincronizar consultas' })).not.toBeInTheDocument());
  expect(screen.queryByText(/Não foi possível sincronizar o calendário/)).not.toBeInTheDocument();
});

it('keeps personal review available when clinic or another personal calendar cannot be checked', async () => {
  integrationMode = 'live'; personalConnected = true; inventoryUnavailable = true;
  personalInventoryUnavailable = true;
  personalInventoryOverride = [{ calendar: 'personal-row', calendar_name: 'Pessoal', google_event_id: 'personal-event', google_etag: 'personal-etag', title: 'Evento Pessoal Teste', starts_at: row.starts_at, ends_at: row.ends_at, status: 'GOOGLE_ONLY' }];
  setup();
  expect(await screen.findByRole('button', { name: 'Sincronizar consultas' })).toBeInTheDocument();
  expect(screen.getByText(/Não foi possível confirmar todos os calendários pessoais/)).toBeInTheDocument();
});

it('does not offer import when the personal calendar cannot be confirmed', async () => {
  integrationMode = 'live'; personalConnected = true;
  inventoryUnavailable = true; personalInventoryUnavailable = true;
  setup();
  expect(await screen.findByText(/Não foi possível confirmar todos os calendários pessoais/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Sincronizar consultas' })).not.toBeInTheDocument();
});

it('removes cached personal import candidates after a failed inventory refresh', async () => {
  integrationMode = 'live'; personalConnected = true;
  personalInventoryOverride = [{ calendar: 'personal-row', calendar_name: 'Pessoal', google_event_id: 'personal-event', google_etag: 'etag-test', title: 'Evento Pessoal Teste', starts_at: row.starts_at, ends_at: row.ends_at, status: 'GOOGLE_ONLY' }];
  setup();
  await screen.findByRole('button', { name: 'Sincronizar consultas' });
  personalInventoryFailure = true;
  fireEvent.click(screen.getByRole('button', { name: 'Atualizar agenda' }));
  await screen.findByText(/Não foi possível confirmar os eventos do Google Calendar pessoal/);
  expect(screen.queryByRole('button', { name: 'Sincronizar consultas' })).not.toBeInTheDocument();
});

it('does not claim personal success when both sync requests fail', async () => {
  integrationMode = 'live'; personalConnected = true;
  clinicSyncFailure = true; personalSyncFailure = true;
  setup();
  expect(await screen.findByText(/Não foi possível atualizar o calendário Google pessoal/)).toBeInTheDocument();
  expect(screen.queryByText(/O calendário pessoal foi atualizado/)).not.toBeInTheDocument();
});

it('clears a clinic sync warning after personal access is lost and clinic refresh succeeds', async () => {
  integrationMode = 'live'; personalConnected = true; clinicSyncFailure = true;
  setup();
  expect(await screen.findByText(/Calendário da clínica indisponível. O calendário Google pessoal continua disponível/)).toBeInTheDocument();
  personalRevoked = true;
  fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
  await screen.findByText(/Conta Google pessoal por renovar/);
  clinicSyncFailure = false;
  fireEvent.click(screen.getByRole('button', { name: 'Atualizar agenda' }));
  await waitFor(() => expect(screen.queryByText(/Não foi possível atualizar o calendário da clínica/)).not.toBeInTheDocument());
});

it('keeps review open while a reconciliation write is pending', async () => {
  pauseReconciliation = true;
  existingContacts = [{ id: row.contact, display_name: 'Contacto Teste' }];
  inventoryOverride = [{ appointment_id: null, calendar: row.calendar, calendar_name: 'Clínica', calendar_active: true, google_event_id: 'google-only', google_etag: 'etag-test', appointment_state: null, sync_state: null, contact_name: null, title: 'Evento Teste', starts_at: row.starts_at, ends_at: row.ends_at, status: 'GOOGLE_ONLY' }];
  setup(); fireEvent.click(await screen.findByRole('button', { name: 'Sincronizar consultas' }));
  const dialog = screen.getByRole('dialog', { name: 'Sincronizar consultas' });
  fireEvent.change(within(dialog).getByLabelText('Contacto para Evento Teste'), { target: { value: row.contact } });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Importar Evento Teste' }));
  await waitFor(() => expect(reconciliationWrites).toHaveLength(1));
  expect(within(dialog).getByRole('button', { name: 'Fechar janela' })).toBeDisabled();
  fireEvent(dialog, new Event('cancel', { cancelable: true }));
  expect(screen.getByRole('dialog', { name: 'Sincronizar consultas' })).toBeInTheDocument();
  finishReconciliation?.();
});

it('keeps failed backend exports selectable after a definite conflict', async () => {
  inventoryOverride = [{ appointment_id: row.id, appointment_version: 2, calendar: row.calendar, calendar_name: 'Histórico', calendar_active: false, google_event_id: null, sync_state: 'FAILED', pending_export_target: null, appointment_state: 'CONFIRMED', contact_name: row.contact_name, title: row.service_name, starts_at: row.starts_at, ends_at: row.ends_at, status: 'BACKEND_ONLY' }];
  setup(); fireEvent.click(await screen.findByRole('button', { name: 'Sincronizar consultas' }));
  expect(within(screen.getByRole('dialog')).getByLabelText(`Calendário de destino para ${row.contact_name}`)).toBeEnabled();
});

it('exports a selected backend consultation with its current version', async () => {
  inventoryOverride = [{ appointment_id: row.id, appointment_version: 2, calendar: row.calendar, calendar_name: 'Histórico', calendar_active: false, google_event_id: null, appointment_state: 'CONFIRMED', sync_state: 'SYNCED', contact_name: row.contact_name, title: row.service_name, starts_at: row.starts_at, ends_at: row.ends_at, status: 'BACKEND_ONLY' }];
  setup();
  fireEvent.click(await screen.findByRole('button', { name: 'Sincronizar consultas' }));
  const dialog = screen.getByRole('dialog', { name: 'Sincronizar consultas' });
  expect(reconciliationWrites).toHaveLength(0);
  fireEvent.change(within(dialog).getByLabelText(`Calendário de destino para ${row.contact_name}`), { target: { value: row.calendar } });
  fireEvent.click(within(dialog).getByRole('button', { name: `Exportar ${row.contact_name}` }));
  await waitFor(() => expect(reconciliationWrites).toHaveLength(1));
  expect(reconciliationWrites[0]).toEqual({ path: `/api/v1/appointments/${row.id}/reconciliation/export`, body: { version: 2, target_calendar: row.calendar } });
});

it('offers no reconciliation action when all appointments match or Google cannot be checked', async () => {
  setup(); await screen.findByRole('button', { name: /Nome Backend Teste/ });
  expect(screen.queryByRole('button', { name: 'Sincronizar consultas' })).not.toBeInTheDocument();
  cleanup(); inventoryUnavailable = true;
  inventoryOverride = [{ appointment_id: row.id, calendar: row.calendar, calendar_name: 'Clínica', calendar_active: true, google_event_id: 'linked', appointment_state: 'CONFIRMED', sync_state: 'SYNCED', contact_name: row.contact_name, title: row.service_name, starts_at: row.starts_at, ends_at: row.ends_at, status: 'UNVERIFIED' }];
  setup();
  expect(await screen.findByText(/Não foi possível confirmar/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Sincronizar consultas' })).not.toBeInTheDocument();
});
it('keeps the existing retry action for a failed backend-only appointment', async () => {
  records = [{ ...row, sync_state: 'FAILED' }];
  inventoryOverride = [{ appointment_id: row.id, calendar: row.calendar, calendar_name: 'Clínica', calendar_active: true, google_event_id: null, appointment_state: 'CONFIRMED', sync_state: 'FAILED', contact_name: row.contact_name, title: row.service_name, starts_at: row.starts_at, ends_at: row.ends_at, status: 'BACKEND_ONLY' }];
  setup();
  fireEvent.click(await screen.findByRole('button', { name: /Nome Backend Teste/ }));
  expect(screen.getByRole('button', { name: 'Retomar sincronização' })).toBeInTheDocument();
});
it('hides the reconciliation offer when any clinic calendar cannot be verified', async () => {
  inventoryUnavailable = true;
  inventoryOverride = [{ appointment_id: null, calendar: row.calendar, calendar_name: 'Clínica', calendar_active: true, google_event_id: 'google-only', appointment_state: null, sync_state: null, contact_name: null, title: 'Evento Google Teste', starts_at: row.starts_at, ends_at: row.ends_at, status: 'GOOGLE_ONLY' }];
  setup();
  expect(await screen.findByText(/Não foi possível confirmar/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Sincronizar consultas' })).not.toBeInTheDocument();
});
it('shows a failed API read without demo fallback or false empty state', async () => {
  fail = true; setup(); expect(await screen.findByRole('alert')).toHaveTextContent(/carregar|Falha/);
  expect(screen.queryByText('Nenhuma consulta neste mês.')).not.toBeInTheDocument();
  expect(screen.queryByText('Mariana Costa')).not.toBeInTheDocument();
});
it('creates through the API and reloads the persisted result', async () => {
  setup(); await screen.findByRole('button', { name: /Nome Backend Teste/ });
  fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
  const dialog = await screen.findByRole('dialog', { name: 'Nova consulta' });
  await waitFor(() => expect(within(dialog).getByRole('button', { name: 'Guardar consulta' })).toBeEnabled());
  fireEvent.change(within(dialog).getByLabelText('Nome'), { target: { value: 'Novo Backend Teste' } });
  fireEvent.change(within(dialog).getByLabelText('Data'), { target: { value: '2026-09-25' } });
  fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '11:00' } });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  await waitFor(() => expect(bodies).toHaveLength(1));
  expect(bodies[0]).toMatchObject({ contact_name: 'Novo Backend Teste', starts_at: '2026-09-25T10:00:00.000Z' });
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  cleanup(); setup(); expect(await screen.findByRole('button', { name: /Novo Backend Teste/ })).toBeInTheDocument();
});

async function fillBooking() {
  fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
  const dialog = await screen.findByRole('dialog', { name: 'Nova consulta' });
  await waitFor(() => expect(within(dialog).getByRole('button', { name: 'Guardar consulta' })).toBeEnabled());
  fireEvent.change(within(dialog).getByLabelText('Nome'), { target: { value: 'Novo Backend Teste' } });
  fireEvent.change(within(dialog).getByLabelText('Data'), { target: { value: '2026-09-25' } });
  fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '11:00' } });
  return dialog;
}
it('books a connected account in its primary calendar without a calendar choice', async () => {
  integrationMode = 'live'; personalConnected = true; disconnected = true;
  setup();
  await waitFor(() => expect(screen.getByRole('button', { name: 'Nova consulta' })).toBeEnabled());
  const dialog = await fillBooking();
  expect(within(dialog).queryByLabelText('Calendário')).not.toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  await waitFor(() => expect(bodies).toHaveLength(1));
  expect(bodies[0]).not.toHaveProperty('calendar');
  await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Nova consulta' })).not.toBeInTheDocument());
});

it('defaults the booking date to the Agenda clock', async () => {
  integrationMode = 'live'; personalConnected = true; setup();
  await waitFor(() => expect(screen.getByRole('button', { name: 'Nova consulta' })).toBeEnabled());
  fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
  const dialog = await screen.findByRole('dialog', { name: 'Nova consulta' });
  expect(within(dialog).getByLabelText('Data')).toHaveValue('2026-09-24');
});

it('keeps the booking key after the personal connection state changes', async () => {
  integrationMode = 'live'; personalConnected = true; setup();
  await screen.findByRole('button', { name: /Nome Backend Teste/ });
  let dialog = await fillBooking(); postFailure = true;
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('Falha de rede');
  const firstKey = bodies[0].client_request_key;
  cleanup(); personalConnected = false; postFailure = false; setup();
  await screen.findByRole('button', { name: /Nome Backend Teste/ });
  dialog = await fillBooking();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  await waitFor(() => expect(bodies).toHaveLength(2));
  expect(bodies[1].client_request_key).toBe(firstKey);
  expect(bodies[1]).not.toHaveProperty('calendar');
});

it('retries an uncertain clinic booking in its original calendar after Google connects', async () => {
  integrationMode = 'live'; setup();
  await screen.findByRole('button', { name: /Nome Backend Teste/ });
  let dialog = await fillBooking(); postFailure = true;
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('Falha de rede');
  const firstKey = bodies[0].client_request_key;
  cleanup(); personalConnected = true; postFailure = false; setup();
  await screen.findByRole('button', { name: /Nome Backend Teste/ });
  dialog = await fillBooking();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  await waitFor(() => expect(bodies).toHaveLength(2));
  expect(bodies[1]).toMatchObject({ client_request_key: firstKey, calendar: row.calendar });
});

it('does not claim failed personal bookings are already synced', async () => {
  integrationMode = 'live'; personalConnected = true;
  records = [{ ...row, calendar: null, calendar_name: 'Google pessoal', sync_state: 'FAILED' }];
  setup();
  expect((await screen.findAllByText(/Conta Google pessoal ligada/)).length).toBeGreaterThan(0);
  expect(screen.queryByText(/Consultas guardadas no backend e no seu Google Calendar/)).not.toBeInTheDocument();
});

it('keeps clinic booking available when no personal account is connected', async () => {
  integrationMode = 'live'; setup(); await screen.findByRole('button', { name: /Nome Backend Teste/ });
  const dialog = await fillBooking();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  await waitFor(() => expect(bodies).toHaveLength(1));
  expect(bodies[0]).toHaveProperty('calendar', row.calendar);
});
it('retains the same request identity and values after an ambiguous network failure', async () => {
  setup(); await screen.findByRole('button', { name: /Nome Backend Teste/ });
  const dialog = await fillBooking(); postFailure = true;
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('Falha de rede');
  expect(within(dialog).getByLabelText('Nome')).toBeDisabled();
  postFailure = false;
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(bodies).toHaveLength(2);
  expect(bodies[1]).toEqual(bodies[0]);
});
it('prevents duplicate submission while the server is confirming the booking', async () => {
  setup(); await screen.findByRole('button', { name: /Nome Backend Teste/ });
  const dialog = await fillBooking(); pausePost = true;
  fireEvent.submit(dialog.querySelector('form')!); fireEvent.submit(dialog.querySelector('form')!);
  await waitFor(() => expect(bodies).toHaveLength(1));
  expect(within(dialog).getByRole('button', { name: 'A guardar…' })).toBeDisabled();
  finishPost?.();
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
});

it('shows Google-only events in Lisbon time and read-only details', async () => {
  externalRecords = [{ id: 'google-only-test', calendar: row.calendar, title: 'Evento externo Teste', starts_at: '2026-09-24T13:00:00Z', ends_at: '2026-09-24T14:00:00Z' }];
  setup(); const event = await screen.findByRole('button', { name: /Evento externo Teste/ });
  expect(event).toHaveTextContent('14:00'); fireEvent.click(event);
  const details = screen.getByRole('complementary', { name: 'Detalhes da consulta' });
  expect(details).toHaveTextContent('Só no Google');
  expect(within(details).getByLabelText('Estado')).toBeDisabled();
  expect(within(details).queryByRole('button', { name: 'Abrir contacto' })).not.toBeInTheDocument();
  expect(bodies).toHaveLength(0);
});
it('announces an external feed error without claiming the month is empty', async () => {
  records = []; externalFailure = true; setup();
  expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível carregar');
  expect(screen.queryByText('Nenhuma consulta neste mês.')).not.toBeInTheDocument();
});

it.each(['calendar_not_configured', 'calendar_authorization_required'])('shows actionable connection guidance for %s alongside failed external reads', async (code) => {
  disconnected = code === 'calendar_not_configured'; externalFailure = true; externalCode = code; setup();
  expect(await screen.findByText(/Contacte a administração/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Nova consulta' })).toBeDisabled();
});

it('offers personal Google connection without claiming the clinic grant belongs to the staff member', async () => {
  integrationMode = 'live'; setup();
  const connect = await screen.findByRole('button', { name: 'Ligar Google Calendar' });
  expect(screen.getByText(/Conta Google pessoal por ligar/)).toBeInTheDocument();
  fireEvent.click(connect);
  const dialog = screen.getByRole('dialog', { name: 'Ligar Google Calendar' });
  expect(within(dialog).getByText(/acesso aos eventos/)).toBeInTheDocument();
  expect(within(dialog).getByText(/ler e alterar eventos/)).toBeInTheDocument();
  expect(within(dialog).getByText('Estado: conta Google pessoal por ligar')).toBeInTheDocument();
  expect(within(dialog).getByRole('button', { name: 'Continuar com Google' })).toBeEnabled();
  fireEvent(dialog, new Event('cancel', { cancelable: true }));
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(connect).toHaveFocus();
});

it('uses the authorization URL returned by the start endpoint', async () => {
  integrationMode = 'live'; setup();
  // Not Google's address but one in the app, which goes back to its page because a dialog is open.
  const went = vi.fn<(event: HashChangeEvent) => void>();
  window.addEventListener('hashchange', went, { once: true });
  fireEvent.click(await screen.findByRole('button', { name: 'Ligar Google Calendar' }));
  const dialog = screen.getByRole('dialog', { name: 'Ligar Google Calendar' });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Continuar com Google' }));
  await waitFor(() => expect(oauthStarts).toBe(1));
  await waitFor(() => expect(went.mock.lastCall?.[0].newURL).toMatch(/#oauth-started$/));
});

it('lets the connected staff member select an accessible Google calendar', async () => {
  integrationMode = 'live'; personalConnected = true; setup();
  const connect = await screen.findByRole('button', { name: 'Gerir Google Calendar' });
  fireEvent.click(connect);
  const dialog = screen.getByRole('dialog', { name: 'Gerir Google Calendar' });
  const choice = await within(dialog).findByRole('checkbox', { name: 'Pessoal' });
  fireEvent.click(choice);
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar calendários' }));
  await waitFor(() => expect(selectionSaves).toEqual([['personal@example.invalid']]));
  expect(await within(dialog).findByText('Calendários guardados.')).toBeInTheDocument();
  fireEvent.click(choice);
  expect(within(dialog).queryByText('Calendários guardados.')).not.toBeInTheDocument();
});

it('cannot erase choices when the available Google calendars fail to load', async () => {
  integrationMode = 'live'; personalConnected = true; choiceFailure = true; setup();
  fireEvent.click(await screen.findByRole('button', { name: 'Gerir Google Calendar' }));
  const dialog = screen.getByRole('dialog', { name: 'Gerir Google Calendar' });
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('Não foi possível obter');
  expect(within(dialog).getByRole('button', { name: 'Guardar calendários' })).toBeDisabled();
  expect(selectionSaves).toEqual([]);
});

it('shows lost access and lets staff remove the inaccessible calendar', async () => {
  integrationMode = 'live'; personalConnected = true; accessLost = true; setup();
  fireEvent.click(await screen.findByRole('button', { name: 'Gerir Google Calendar' }));
  const dialog = screen.getByRole('dialog', { name: 'Gerir Google Calendar' });
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('Perdeu o acesso');
  expect(within(dialog).getByRole('checkbox', { name: /Perdido/ })).toBeDisabled();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar calendários' }));
  await waitFor(() => expect(selectionSaves).toEqual([[]]));
});

it('retains personal event duration when an event continues into the next month', async () => {
  records = []; personalConnected = true;
  externalRecords = [{ id: 'personal-overnight', calendar: 'personal-row', title: 'Evento noturno Teste', starts_at: '2026-09-30T22:30:00Z', ends_at: '2026-10-01T00:00:00Z' }];
  setup();
  expect(await screen.findByRole('button', { name: /Evento noturno Teste/ })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
  expect(await screen.findByRole('button', { name: /Evento noturno Teste/ })).toBeInTheDocument();
  expect(screen.queryByText('Nenhuma consulta neste mês.')).not.toBeInTheDocument();
});

it('shows selected personal events with their calendar label', async () => {
  integrationMode = 'live'; personalConnected = true;
  externalRecords = [{ id: 'personal-event', calendar: 'personal-row', title: 'Evento pessoal Teste', starts_at: '2026-09-24T13:00:00Z', ends_at: '2026-09-24T14:00:00Z' }];
  setup();
  expect(await screen.findByRole('button', { name: /Evento pessoal Teste/ })).toBeInTheDocument();
  expect(screen.getByText('Conta Google pessoal ligada')).toBeInTheDocument();
});

it.each(['clinic', 'personal'])('keeps available events visible when the %s feed times out', async (failingGrant) => {
  integrationMode = 'live'; personalConnected = true;
  clinicUnavailable = failingGrant === 'clinic'; personalUnavailable = failingGrant === 'personal';
  externalRecords = [{ id: 'available-event', calendar: failingGrant === 'clinic' ? 'personal-row' : row.calendar, title: 'Evento disponível Teste', starts_at: '2026-09-24T13:00:00Z', ends_at: '2026-09-24T14:00:00Z' }];
  setup();
  expect(await screen.findByRole('button', { name: /Evento disponível Teste/ })).toBeInTheDocument();
  expect(screen.getByRole('alert')).toHaveTextContent(failingGrant === 'clinic' ? /Calendário da clínica indisponível/ : /Não foi possível ler todos os eventos dos calendários pessoais/);
});

it('offers reconnection when the personal grant was revoked', async () => {
  integrationMode = 'live'; personalConnected = true; personalRevoked = true; revocationViaEvents = true; setup();
  expect(await screen.findByText(/ligação Google pessoal perdeu a autorização/)).toBeInTheDocument();
  expect(connectionStatusReads).toBeGreaterThan(1);
  expect(screen.getByRole('button', { name: 'Nova consulta' })).toBeEnabled();
  expect(screen.queryByText(/Calendário da clínica por configurar/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Voltar a ligar Google Calendar' }));
  expect(screen.getByRole('dialog', { name: 'Ligar Google Calendar' })).toHaveTextContent('autorização Google expirada');
});

it('updates the connection state when listing calendar choices loses authorization', async () => {
  integrationMode = 'live'; personalConnected = true; choiceRevoked = true; setup();
  fireEvent.click(await screen.findByRole('button', { name: 'Gerir Google Calendar' }));
  const dialog = screen.getByRole('dialog');
  expect(await within(dialog).findByText(/autorização Google expirada/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Voltar a ligar Google Calendar' })).toBeEnabled();
});

it.each([
  ['denied', 'recusada'],
  ['invalid_state', 'expirou'],
  ['authorization_required', 'acesso necessário'],
  ['permissions_missing', 'permissões necessárias'],
  ['offline_access_missing', 'acesso contínuo'],
  ['temporarily_unavailable', 'temporariamente indisponível'],
])('explains OAuth callback %s and keeps retry available', async (result, wording) => {
  integrationMode = 'live';
  window.history.replaceState(null, '', `/?google_calendar=${result}#agenda`);
  setup();
  expect(await screen.findByRole('alert')).toHaveTextContent(wording);
  expect(await screen.findByRole('button', { name: 'Ligar Google Calendar' })).toBeEnabled();
});

it('keeps the connection action available after a revoked or missing clinic grant', async () => {
  integrationMode = 'live'; disconnected = true; setup();
  expect(await screen.findByRole('button', { name: 'Ligar Google Calendar' })).toBeEnabled();
  expect(screen.getByRole('button', { name: 'Nova consulta' })).toBeDisabled();
});

it('labels demonstration mode and offers connection information without a live authorization', async () => {
  setup(); await screen.findByText(/Demonstração · dados guardados/);
  fireEvent.click(screen.getByRole('button', { name: 'Como ligar Google Calendar' }));
  const dialog = screen.getByRole('dialog', { name: 'Como ligar Google Calendar' });
  expect(within(dialog).getByText(/não está disponível na demonstração/)).toBeInTheDocument();
  expect(within(dialog).getByRole('button', { name: 'Continuar com Google' })).toBeDisabled();
});

it('preserves unsubmitted booking fields when closing and reopening the form', async () => {
  setup(); await screen.findByRole('button', { name: /Nome Backend Teste/ });
  const dialog = await fillBooking(); fireEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
  fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
  const reopened = screen.getByRole('dialog', { name: 'Nova consulta' });
  expect(within(reopened).getByLabelText('Nome')).toHaveValue('Novo Backend Teste');
  expect(within(reopened).getByLabelText('Data')).toHaveValue('2026-09-25');
  expect(within(reopened).getByLabelText('Hora')).toHaveValue('11:00');
});

it('keeps booking fields editable after a definite domain refusal', async () => {
  setup(); await screen.findByRole('button', { name: /Nome Backend Teste/ });
  const dialog = await fillBooking(); postDomain = true;
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('horário futuro');
  expect(within(dialog).getByLabelText('Data')).toBeEnabled();
  fireEvent.change(within(dialog).getByLabelText('Data'), { target: { value: '2026-09-26' } });
  postDomain = false; fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(bodies[1].starts_at).toBe('2026-09-26T10:00:00.000Z');
});

it('books a selected existing contact without creating one from its name', async () => {
  existingContacts = [{ id: row.contact, display_name: 'Contacto Existente Teste' }];
  setup(); await screen.findByRole('button', { name: /Nome Backend Teste/ });
  fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
  const dialog = await screen.findByRole('dialog', { name: 'Nova consulta' });
  fireEvent.change(within(dialog).getByLabelText('Contacto existente'), { target: { value: row.contact } });
  expect(within(dialog).queryByLabelText('Nome')).not.toBeInTheDocument();
  fireEvent.change(within(dialog).getByLabelText('Data'), { target: { value: '2026-09-25' } });
  fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '11:00' } });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  await waitFor(() => expect(bodies).toHaveLength(1));
  expect(bodies[0]).toMatchObject({ contact: row.contact, starts_at: '2026-09-25T10:00:00.000Z' });
  expect(bodies[0]).not.toHaveProperty('contact_name');
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  cleanup(); setup(); expect(await screen.findByRole('button', { name: /Contacto Existente Teste/ })).toBeInTheDocument();
});
it('lets staff leave a chosen contact that is no longer offered', async () => {
  existingContacts = [{ id: row.contact, display_name: 'Contacto Existente Teste' }];
  setup(); await screen.findByRole('button', { name: /Nome Backend Teste/ });
  fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
  const dialog = await screen.findByRole('dialog', { name: 'Nova consulta' });
  fireEvent.change(within(dialog).getByLabelText('Contacto existente'), { target: { value: row.contact } });
  fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '11:00' } });
  postDomain = true; existingContacts = [];
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  expect(await within(dialog).findByRole('option', { name: 'Contacto Existente Teste (já não disponível)' })).toBeInTheDocument();
  expect(within(dialog).getByLabelText('Contacto existente')).toHaveValue(row.contact);
  fireEvent.change(within(dialog).getByLabelText('Contacto existente'), { target: { value: '' } });
  expect(within(dialog).getByLabelText('Nome')).toBeInTheDocument();
});
it('hides the booking form when the session ended, and brings it back as it was', async () => {
  existingContacts = [{ id: row.contact, display_name: 'Contacto Existente Teste' }];
  setup(); await screen.findByRole('button', { name: /Nome Backend Teste/ });
  const dialog = await fillBooking();
  const signedIn = fetch;
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ error: { code: 'not_authenticated', message: 'Inicie sessão para continuar.' } }), { status: 401, headers: { 'Content-Type': 'application/json' } })));
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));

  expect(await screen.findByRole('dialog', { name: 'Sem acesso' })).toBe(dialog);
  expect(within(dialog).getByText('Contacto Existente Teste')).not.toBeVisible();
  const retry = within(dialog).getByRole('button', { name: 'Tentar novamente' });
  expect(retry).toHaveFocus();
  vi.stubGlobal('fetch', signedIn);
  fireEvent.click(retry);
  expect(await screen.findByRole('dialog', { name: 'Nova consulta' })).toBe(dialog);
  expect(within(dialog).getByLabelText('Nome')).toHaveValue('Novo Backend Teste');
});
it('switches back to explicit new-contact mode without sending a stale contact ID', async () => {
  existingContacts = [{ id: row.contact, display_name: 'Contacto Existente Teste' }];
  setup(); await screen.findByRole('button', { name: /Nome Backend Teste/ });
  fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
  const dialog = await screen.findByRole('dialog', { name: 'Nova consulta' });
  fireEvent.change(within(dialog).getByLabelText('Contacto existente'), { target: { value: row.contact } });
  fireEvent.change(within(dialog).getByLabelText('Contacto existente'), { target: { value: '' } });
  fireEvent.change(within(dialog).getByLabelText('Nome'), { target: { value: 'Contacto Novo Teste' } });
  fireEvent.change(within(dialog).getByLabelText('Data'), { target: { value: '2026-09-25' } });
  fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '11:00' } });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  await waitFor(() => expect(bodies).toHaveLength(1));
  expect(bodies[0]).toMatchObject({ contact_name: 'Contacto Novo Teste' });
  expect(bodies[0]).not.toHaveProperty('contact');
});
it('retains the existing-contact ID and request key across an ambiguous retry', async () => {
  existingContacts = [{ id: row.contact, display_name: 'Contacto Existente Teste' }];
  setup(); await screen.findByRole('button', { name: /Nome Backend Teste/ });
  fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
  let dialog = await screen.findByRole('dialog', { name: 'Nova consulta' });
  fireEvent.change(within(dialog).getByLabelText('Contacto existente'), { target: { value: row.contact } });
  fireEvent.change(within(dialog).getByLabelText('Data'), { target: { value: '2026-09-25' } });
  fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '11:00' } });
  postFailure = true; fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('Falha de rede');
  fireEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
  fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
  dialog = screen.getByRole('dialog', { name: 'Nova consulta' });
  expect(within(dialog).getByLabelText('Contacto existente')).toHaveValue(row.contact);
  expect(within(dialog).getByLabelText('Contacto existente')).toBeDisabled();
  postFailure = false; fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(bodies).toHaveLength(2); expect(bodies[1]).toEqual(bodies[0]);
  expect(bodies[1].contact).toBe(row.contact);
});
