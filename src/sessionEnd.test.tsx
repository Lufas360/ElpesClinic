import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import App from './App';
import { ApiProvider } from './api/provider';
import { appointmentId, clinic, conversationId } from './test/clinic';
import { failure, fakeDialogs, pageOf } from './test/fakeApi';

const someone = /Ana|91000|Bom dia|Verão|Rui/;
const event = {
  appointment_id: null, appointment_version: null, appointment_state: null, sync_state: null, contact_name: null, calendar: 'calendar-1', calendar_name: 'Clínica', calendar_active: true, pending_export_target: null,
  google_event_id: 'event-2', google_etag: 'etag-1', title: 'Consulta de Rui', starts_at: '2026-09-25T14:00:00Z', ends_at: '2026-09-25T14:45:00Z', status: 'GOOGLE_ONLY',
};
const message = { id: 'message-1', direction: 'INBOUND', body: 'Bom dia, sou a Ana.', state: 'RECEIVED', sent_at: '2026-09-24T08:55:00Z', media_type: '', error_code: '', appointment_reply: null, follow_up: null };
const campaign = {
  external_campaign_id: '2385', name: 'Verão', objective: 'OUTCOME_LEADS', status: 'ACTIVE', delivery: 'ACTIVE', daily_budget_cents: 1000, lifetime_budget_cents: null, created_at: '2026-09-01T09:00:00Z', version: 'v1',
};

/** The clinic with everything that a page can name somebody in. */
function open(page: string, changes?: object) {
  const api = clinic(changes);
  const matched = api.answers['GET /appointments/reconciliation'] as () => { items: object[] };
  Object.assign(api.answers, {
    'GET /google-calendar/connection': { state: 'CONNECTED' }, 'POST /calendars/sync': { synced: 1 }, 'POST /calendars/personal/sync': { synced: 1 },
    'GET /google-calendar/calendars': { calendars: [{ id: 'own-1', label: 'Agenda da Ana', time_zone: 'Europe/Lisbon', selected: true, accessible: true }] },
    'GET /appointments/reconciliation': () => ({ items: [...matched().items, event], unavailable_calendars: [] }),
    'GET /appointments/reconciliation/personal': { items: [], unavailable_calendars: [], reconnect_required: false },
    'GET /agenda/options': { calendars: [{ id: 'calendar-1', label: 'Clínica' }], personal_calendars: [], services: [], contacts: [{ id: 'contact-1', display_name: 'Ana Fictícia' }], integrations: 'live', connection_state: 'CONFIGURED' },
    [`GET /conversations/${conversationId}/messages`]: pageOf([message]),
    'GET /campaigns/summary': [{ campaign: null, label: 'Verão', source_system: null, external_campaign_id: null, source: 'WHATSAPP', leads: 1, booked: 0, attended: 0 }],
    'GET /campaigns/ads': { account: { account_id: '9001', name: 'Clínica fictícia', currency: 'EUR', active: true, min_daily_budget_cents: 100 }, campaigns: [campaign] },
    'GET /campaigns/ads/metrics': { currency: 'EUR', campaigns: [] },
  });
  window.history.replaceState(null, '', `/#${page}`);
  render(<ApiProvider><App /></ApiProvider>);
  return api;
}

/** What staff can see: words, what is typed and the names of controls. */
const seen = () => [...document.querySelectorAll<HTMLInputElement>('body *')].filter((element) => !element.closest('[hidden]'))
  .flatMap((element) => [element.getAttribute('aria-label'), element.value, ...[...element.childNodes].filter((node) => node.nodeType === Node.TEXT_NODE).map((node) => node.textContent)])
  .filter(Boolean).join('\n');
const wait = (time: number) => act(async () => { await vi.advanceTimersByTimeAsync(time); });

/** The session ends in another tab, as every answer says from then on. Returns how to sign in again. */
async function signOut({ answers }: ReturnType<typeof open>) {
  const before = { ...answers };
  for (const key of Object.keys(answers)) answers[key] = failure(401, 'not_authenticated', 'Inicie sessão para continuar.');
  await wait(31_000);
  await waitFor(() => expect(seen()).toContain('Inicie sessão para continuar.'));
  return () => { Object.assign(answers, before); };
}

const focus = HTMLElement.prototype.focus;
beforeEach(() => {
  fakeDialogs();
  // As in browsers, nothing behind an open dialog can take the focus.
  vi.spyOn(HTMLElement.prototype, 'focus').mockImplementation(function (this: HTMLElement) {
    const open = document.querySelector('dialog[open]');
    if (!open || open.contains(this)) focus.call(this);
  });
  vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true });
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals(); window.history.replaceState(null, '', '/'); });

const pages = ['dashboard', 'agenda', 'mensagens', 'jornada', 'contactos', 'campanhas'];
it.each(pages)('says why there is nothing on #%s when nobody is signed in', async (page) => {
  vi.stubGlobal('fetch', async () => failure(401, 'not_authenticated', 'Inicie sessão para continuar.'));
  window.history.replaceState(null, '', `/#${page}`);
  render(<ApiProvider><App /></ApiProvider>);

  expect((await screen.findAllByText('Inicie sessão para continuar.')).length).toBeGreaterThan(0);
});

it.each([...pages, `agenda/2026-09/${appointmentId}`])('names nobody on #%s once the session ended, until somebody signs in again', async (page) => {
  const api = open(page);
  await waitFor(() => expect(seen()).toMatch(someone));
  await wait(1_000);
  const before = seen();
  const signIn = await signOut(api);

  expect(seen()).not.toMatch(someone);
  expect(new Set(screen.getAllByRole('alert').map((alert) => alert.textContent))).toEqual(new Set(['Inicie sessão para continuar.']));
  signIn();
  fireEvent.click(screen.getAllByRole('button', { name: 'Tentar novamente' }).at(-1)!);
  await waitFor(() => expect(seen()).toBe(before), { timeout: 5_000 });
});

it.each(['Vista de calendário', 'Lista de compromissos'])('says why where the appointments were, instead of an empty agenda (%s)', async (view) => {
  const api = open('agenda');
  fireEvent.click(await button(view)());
  await button(/Ana Fictícia/)();
  await signOut(api);

  const agenda = screen.getByRole('region', { name: 'Calendários' });
  expect(within(agenda).getByRole('alert')).toHaveTextContent('Inicie sessão para continuar.');
  expect(within(agenda).queryByRole('table')).not.toBeInTheDocument();
  expect(within(agenda).queryByRole('list')).not.toBeInTheDocument();
  expect(within(agenda).getByRole('button', { name: 'Tentar novamente' })).toBeVisible();
});

it('names nobody as signed in either', async () => {
  const api = open('contactos');
  expect(await screen.findByRole('img', { name: 'Equipa Receção' })).toBeVisible();
  const signIn = await signOut(api);
  expect(screen.getByRole('img', { name: 'Sem sessão' })).toBeVisible();
  expect(seen()).not.toContain('Equipa Receção');

  signIn();
  fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
  expect(await screen.findByRole('img', { name: 'Equipa Receção' })).toBeVisible();
});

it('forgets the citizen card number that was on screen, because somebody else may sign in', async () => {
  const RECORD = 'GET /contacts/contact-1/record', CARD = 'POST /contacts/contact-1/citizen-card';
  const api = open('contactos');
  const known = api.answers[RECORD] as () => { contact: object };
  Object.assign(api.answers, {
    'GET /me': { id: 'staff-2', username: 'direcao', display_name: 'Direção', role: 'ADMIN' }, [CARD]: { citizen_card: '0000' },
    [RECORD]: () => { const record = known(); return { ...record, contact: { ...record.contact, has_citizen_card: true } }; },
  });
  fireEvent.click(await button('Ana Fictícia')());
  const dialog = await screen.findByRole('dialog', { name: 'Ana Fictícia' });
  fireEvent.click(await within(dialog).findByRole('button', { name: 'Mostrar número' }));
  expect(await within(dialog).findByText('0000')).toBeVisible();
  const signIn = await signOut(api);

  signIn();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Tentar novamente' }));
  expect(await screen.findByRole('dialog', { name: 'Ana Fictícia' })).toBe(dialog);
  expect(await within(dialog).findByRole('button', { name: 'Mostrar número' })).toBeVisible();
  expect(within(dialog).queryByText('0000')).not.toBeInTheDocument();
  expect(api.to(CARD)).toHaveLength(1);
});

it('keeps the reply being written, the filters and the chosen conversation', async () => {
  const api = open('mensagens', { assigned_to: 'staff-1' });
  fireEvent.change(await screen.findByLabelText('Canal'), { target: { value: 'WHATSAPP' } });
  fireEvent.change(await screen.findByLabelText('Resposta'), { target: { value: 'A meio' } });
  const signIn = await signOut(api);
  expect(seen()).not.toContain('A meio');

  signIn();
  await wait(31_000);
  expect(screen.getByLabelText('Resposta')).toBeVisible();
  expect(screen.getByLabelText('Resposta')).toHaveValue('A meio');
  expect(screen.getByLabelText('Canal')).toHaveValue('WHATSAPP');
});

it('hides the messages of a conversation that staff may not read any more, and only those', async () => {
  const api = open('mensagens');
  await screen.findByText(message.body);
  api.answers[`GET /conversations/${conversationId}/messages`] = failure(403, 'permission_denied', 'Não tem acesso a esta conversa.');
  await waitFor(async () => {
    await wait(5_000); // it is asked again a few times first
    expect(screen.getByText('Não tem acesso a esta conversa.')).toBeVisible();
  }, { timeout: 60_000 });
  expect(screen.queryByText(message.body)).not.toBeInTheDocument();
  expect(screen.getByRole('heading', { level: 2, name: 'Ana Fictícia' })).toBeVisible();
});

const button = (name: string | RegExp) => () => screen.findByRole('button', { name });
const inDetails = (name: string) => async () => {
  fireEvent.click(await button(/Ana Fictícia/)());
  return within(screen.getByRole('complementary', { name: 'Detalhes da consulta' })).getByRole('button', { name });
};
const onMeta = (name: string) => async () => { fireEvent.click(await button('Anúncios na Meta')()); return button(name)(); };
type Case = {
  page: string; title: string; opener: () => Promise<HTMLElement>; field?: string | RegExp; typed?: string; changes?: object;
  /** Where the focus goes afterwards, when it isn't back to the opener. */
  next?: string;
};
const dialogs: Case[] = [
  { page: 'agenda', title: 'Reagendar consulta', opener: inDetails('Reagendar consulta'), field: 'Hora', typed: '17:30' },
  { page: 'agenda', title: 'Ana Fictícia', opener: inDetails('Abrir contacto'), field: 'Etapa da jornada', typed: 'PENDENCIA' },
  { page: 'agenda', title: 'Gerir Google Calendar', opener: button('Gerir Google Calendar'), field: 'Agenda da Ana' },
  { page: 'agenda', title: 'Sincronizar consultas', opener: button('Sincronizar consultas'), field: 'Contacto para Consulta de Rui', typed: 'contact-1' },
  { page: 'mensagens', title: 'Ana Fictícia', opener: button('Ver contacto'), field: 'Etapa da jornada', typed: 'PENDENCIA' },
  { page: 'mensagens', title: 'Associar contacto', opener: button('Alterar associação'), field: /^Ana Fictícia/ },
  { page: 'mensagens', title: 'Remover associação', opener: button('Remover associação') },
  { page: 'mensagens', title: 'Tratar resposta à marcação', opener: button('Tratar resposta à marcação'), field: 'Resposta do cliente', typed: 'CHANGE_REQUEST', next: 'Ana Fictícia' },
  { page: 'mensagens', title: 'Criar contacto', opener: button('Criar contacto'), field: 'Nome', typed: 'Ana Nova', changes: { contact: null, contact_name: null, link_state: 'UNLINKED' } },
  { page: 'campanhas', title: 'Editar campanha', opener: onMeta('Editar Verão'), field: 'Nome', typed: 'Verão e outono' },
  { page: 'campanhas', title: 'Pausar campanha', opener: onMeta('Pausar Verão') },
];
const state = (field: HTMLInputElement) => field.type === 'checkbox' || field.type === 'radio' ? field.checked : field.value;

/** Opens a dialog as with the keyboard, and types or chooses something in it. */
async function begin({ opener, title, field, typed }: Case) {
  const trigger = await opener();
  trigger.focus();
  fireEvent.click(trigger);
  const dialog = await screen.findByRole('dialog', { name: title });
  const input = field ? await within(dialog).findByLabelText<HTMLInputElement>(field) : undefined;
  if (input && typed) fireEvent.change(input, { target: { value: typed } });
  else if (input) fireEvent.click(input);
  return { dialog, input, trigger };
}

it.each(dialogs)('hides what is in $title on $page too, and brings it back as it was', async (one) => {
  const api = open(one.page, one.changes);
  const { dialog, input, trigger } = await begin(one);
  const chosen = input && state(input);
  const signIn = await signOut(api);

  expect(screen.getByRole('dialog', { name: 'Sem acesso' })).toBe(dialog);
  expect(within(dialog).getByRole('alert')).toHaveTextContent('Inicie sessão para continuar.');
  expect(within(dialog).getAllByRole('button').map((control) => control.textContent)).toEqual(['×', 'Tentar novamente']);
  expect(seen()).not.toMatch(someone);
  signIn();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Tentar novamente' }));
  await waitFor(() => expect(screen.getByRole('dialog', { name: one.title })).toBe(dialog));
  if (one.field) {
    const again = await within(dialog).findByLabelText<HTMLInputElement>(one.field);
    expect(again).toBeVisible();
    expect(state(again)).toBe(chosen);
  }

  fireEvent.click(within(dialog).getByRole('button', { name: 'Fechar janela' }));
  const discard = within(dialog).queryByRole('button', { name: 'Descartar alterações' });
  if (discard) fireEvent.click(discard);
  expect(dialog).not.toBeInTheDocument();
  await waitFor(() => expect(document.activeElement).toHaveTextContent(new RegExp(`^${one.next ?? trigger.textContent}$`)));
});

it.each(dialogs)('keeps $title on $page open when the browser closes it by itself', async (one) => {
  open(one.page, one.changes);
  const { dialog } = await begin(one);
  act(() => { (dialog as HTMLDialogElement).close(); fireEvent(dialog, new Event('close')); });

  expect(dialog).toHaveAttribute('open');
});

it.each(dialogs.filter(({ title }) => ['Associar contacto', 'Tratar resposta à marcação'].includes(title)))('asks before $title loses what was chosen, also while it is hidden', async (one) => {
  const api = open(one.page);
  const { dialog } = await begin(one);
  await signOut(api);
  fireEvent.click(within(dialog).getByRole('button', { name: 'Fechar janela' }));

  expect(within(dialog).getByText('Existem alterações por guardar.')).toBeVisible();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Continuar a editar' }));
  expect(within(dialog).queryByText('Existem alterações por guardar.')).not.toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Fechar janela' }));
  fireEvent.click(within(dialog).getByRole('button', { name: 'Descartar alterações' }));
  expect(dialog).not.toBeInTheDocument();
});
