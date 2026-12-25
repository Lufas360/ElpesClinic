import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { failure, fakeApi, fakeDialogs, pageOf } from '../test/fakeApi';
import Dashboard from './Dashboard';

const appointment = (changes: object = {}) => ({
  id: 'a-1', contact: 'ana', contact_name: 'Ana Teste', contact_source: 'WHATSAPP', contact_stage: 'PRIMEIRA_CONSULTA_MARCADA', service: 's-1', service_name: 'Consulta de avaliação',
  calendar: 'c-1', calendar_name: 'Clínica', owner_name: 'Equipa Receção', state: 'CONFIRMED', sync_state: 'SYNCED', starts_at: '2026-09-24T14:00:00Z', ends_at: '2026-09-24T14:45:00Z',
  time_zone: 'Europe/Lisbon', version: 1, has_pending_change: false, is_first_consultation: true, client_request_key: 'k', ...changes,
});
const card = (changes: object = {}) => ({
  id: 'card-ana', contact: 'ana', contact_name: 'Ana Teste', contact_source: 'WHATSAPP', last_activity_at: '2026-09-24T08:55:00Z', stage: 'NOVO_CONTACTO', stage_entered_at: '2026-09-22T09:00:00Z',
  service_of_interest: { id: 's-1', code: 'avaliacao', label: 'Consulta de avaliação' }, owner: null, owner_name: null, withdrawal_reason: '', version: 1, ...changes,
});
const task = (changes: object = {}) => ({ id: 't-1', contact: 'ana', contact_name: 'Ana Teste', title: 'Ligar à Ana', due_at: '2026-09-23T09:00:00Z', owner: 'staff-1', owner_name: 'Equipa Receção', waiting_on: 'CLINIC', state: 'OPEN', completed_at: null, version: 1, ...changes });
const record = {
  contact: { id: 'ana', display_name: 'Ana Teste', phone: null, email: null, address: null, has_citizen_card: false, source: 'WHATSAPP', campaign: null, entered_at: '2026-09-22T09:00:00Z', last_activity_at: '2026-09-24T08:55:00Z', archived_at: null, version: 1 },
  card: card(), conversations: [], appointments: [],
};
const DAY = 'GET /appointments', BOARD = 'GET /journey/board', TASKS = 'GET /follow-ups', UNREAD = 'GET /conversations/unread';

function open(answers: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({
    [DAY]: [appointment()], [BOARD]: [card()], [TASKS]: pageOf([]), [UNREAD]: { conversations: 7 }, 'GET /contacts/ana/record': record, 'GET /contacts/ana/notes': pageOf([]),
    'GET /staff': [], 'GET /services': [], 'GET /me': { id: 'staff-1', username: 'rececao', display_name: 'Equipa Receção', role: 'STAFF' }, ...answers,
  });
  const client = createQueryClient();
  render(<ApiProvider client={client}><main id="main" tabIndex={-1}><Dashboard /></main></ApiProvider>);
  return { api, client };
}
const stat = (label: string) => screen.getByRole('link', { name: new RegExp(`^${label}`) });
const next = () => screen.getByRole('region', { name: 'Próxima consulta' });
const toDo = () => screen.getByRole('region', { name: 'A acompanhar' });

beforeEach(() => { fakeDialogs(); vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true }); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('numbers of the day', () => {
  it('counts what the pages they lead to show', async () => {
    const { api } = open({
      [DAY]: [
        appointment({ id: 'over', starts_at: '2026-09-24T08:00:00Z', ends_at: '2026-09-24T08:45:00Z' }), appointment({ id: 'expired', state: 'EXPIRED', starts_at: '2026-09-24T07:00:00Z', ends_at: '2026-09-24T07:45:00Z' }),
        appointment({ id: 'came', state: 'ATTENDED', starts_at: '2026-09-24T07:00:00Z', ends_at: '2026-09-24T07:45:00Z' }), appointment({ id: 'off', state: 'CANCELLED' }), appointment(),
        appointment({ id: 'tomorrow', starts_at: '2026-09-24T23:30:00Z', ends_at: '2026-09-25T00:15:00Z' }), // 00:30 in Lisbon
      ],
      [BOARD]: [card(), card({ id: 'old', contact: 'old', stage_entered_at: '2026-09-10T09:00:00Z' }), card({ id: 'eva', contact: 'eva', stage: 'ACOMPANHAMENTO' }), card({ id: 'rui', contact: 'rui', stage: 'DESISTIU' })],
      [TASKS]: pageOf([task(), task({ id: 't-2', due_at: '2026-09-24T22:30:00Z' }), task({ id: 't-3', due_at: '2026-09-24T23:30:00Z' })]),
    });

    await waitFor(() => expect(stat('Consultas hoje')).toHaveTextContent('Consultas hoje↗041 por realizar · 2 por registar'));
    expect(stat('Consultas hoje')).toHaveAttribute('href', '#agenda');
    expect(stat('Conversas pendentes')).toHaveTextContent('Conversas pendentes↗07por ler, em todos os canais');
    expect(stat('Conversas pendentes')).toHaveAttribute('href', '#mensagens');
    expect(stat('Novos contactos')).toHaveTextContent('Novos contactos↗021 nos últimos 7 dias');
    expect(stat('Novos contactos')).toHaveAttribute('href', '#jornada');
    expect(stat('Em acompanhamento')).toHaveTextContent('Em acompanhamento↗012 tarefas para hoje ou em atraso');
    expect(api.to(DAY)[0].query.start).toBe('2026-09-23T23:00:00.000Z'); // midnight in Lisbon
  });

  it('promises nothing before it knows, and says what could not be read', async () => {
    const { api } = open({ [BOARD]: failure(500, 'server_error', 'Erro.') });
    expect(stat('Consultas hoje')).toHaveTextContent('…');

    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível carregar todo o resumo.');
    expect(stat('Novos contactos')).toHaveTextContent('—');
    expect(stat('Conversas pendentes')).toHaveTextContent('07');
    api.answers[BOARD] = [card()];
    fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
    await waitFor(() => expect(stat('Novos contactos')).toHaveTextContent('1'));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(api.to(UNREAD)).toHaveLength(1);
  });

  it('keeps the numbers when a refresh fails, and says that they may be old', async () => {
    const { api, client } = open();
    await waitFor(() => expect(stat('Novos contactos')).toHaveTextContent('1'));
    api.answers[BOARD] = failure(503, 'unavailable', 'Indisponível.');
    await act(async () => { await client.refetchQueries({ type: 'active' }); });

    expect(await screen.findByRole('alert')).toHaveTextContent('O que vê pode estar desatualizado.');
    expect(stat('Novos contactos')).toHaveTextContent('1');

    api.answers[BOARD] = () => new Promise<Response>(() => {});
    fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
    expect(await screen.findByRole('button', { name: 'A atualizar…' })).toHaveAttribute('aria-disabled', 'true');
  });

  it('asks to sign in', async () => {
    const out = failure(401, 'not_authenticated', 'Inicie sessão para continuar.');
    open({ [DAY]: out, [BOARD]: out, [TASKS]: out, [UNREAD]: out });

    expect(await screen.findByRole('alert')).toHaveTextContent('Inicie sessão para continuar.');
  });

  it('shows nobody any more once the session ended, also when only one read says so', async () => {
    const { api, client } = open();
    await waitFor(() => expect(next()).toHaveTextContent('Ana Teste'));
    api.answers[BOARD] = failure(401, 'not_authenticated', 'Inicie sessão para continuar.');
    await act(async () => { await client.refetchQueries({ type: 'active' }); });

    expect(await screen.findByRole('alert')).toHaveTextContent('Inicie sessão para continuar.');
    expect(screen.queryByText('Ana Teste')).not.toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Resumo do dia' })).not.toBeInTheDocument();
    api.answers[BOARD] = [card()];
    fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
    await waitFor(() => expect(next()).toHaveTextContent('Ana Teste'));
  });

  it('hides an open contact too, and shows it again afterwards', async () => {
    const { api, client } = open();
    fireEvent.click(await screen.findByRole('button', { name: 'Ana Teste' }));
    const contact = await screen.findByRole('dialog', { name: 'Ana Teste' });
    api.answers[BOARD] = failure(401, 'not_authenticated', 'Inicie sessão para continuar.');
    await act(async () => { await client.refetchQueries({ type: 'active' }); });
    expect(await screen.findByRole('dialog', { name: 'Sem acesso' })).toBe(contact);
    expect(within(contact).queryByRole('heading', { name: 'Ana Teste', hidden: true })).not.toBeInTheDocument();

    api.answers[BOARD] = [card()];
    fireEvent.click(within(contact).getByRole('button', { name: 'Tentar novamente' }));
    expect(await screen.findByRole('dialog', { name: 'Ana Teste' })).toBe(contact);
  });
});

describe('next appointment', () => {
  it('is the first one that is not over, opens its contact and leads to it in the agenda', async () => {
    const { api } = open({ [DAY]: [
      appointment({ id: 'over', contact_name: 'Quem já veio', starts_at: '2026-09-24T07:00:00Z', ends_at: '2026-09-24T07:45:00Z' }), appointment({ id: 'off', contact_name: 'Quem cancelou', state: 'CANCELLED', starts_at: '2026-09-24T10:00:00Z', ends_at: '2026-09-24T10:30:00Z' }),
      appointment({ id: 'now', starts_at: '2026-09-24T08:45:00Z', ends_at: '2026-09-24T09:30:00Z' }), appointment({ contact_name: 'Quem vem a seguir' }),
    ] });

    await waitFor(() => expect(next()).toHaveTextContent('Ana Teste'));
    expect(next()).toHaveTextContent('Confirmada');
    expect(next()).toHaveTextContent('HOJE / 24 SET');
    expect(next()).toHaveTextContent('09:45 45 MIN · CONSULTA');
    expect(next()).toHaveTextContent('Consulta de avaliação');
    expect(next()).toHaveTextContent('Equipa Receção · Clínica');
    expect(within(next()).getByRole('link', { name: 'Ver na agenda ↗' })).toHaveAttribute('href', '#agenda/2026-09/now');
    fireEvent.click(within(next()).getByRole('button', { name: 'Ana Teste' }));
    await waitFor(() => expect(api.to('GET /contacts/ana/record')).toHaveLength(1));
  });

  it.each([['2026-09-25T09:00:00Z', 'AMANHÃ / 25 SET'], ['2026-09-28T09:00:00Z', 'SEGUNDA-FEIRA / 28 SET']])('says which day it is (%s)', async (starts_at, day) => {
    open({ [DAY]: [appointment({ starts_at, ends_at: starts_at.replace(':00:00Z', ':30:00Z') })] });

    await waitFor(() => expect(next()).toHaveTextContent(day));
  });

  it('is honest about one that Google has not confirmed, and about having none', async () => {
    open({ [DAY]: [appointment({ sync_state: 'FAILED' })] });
    await waitFor(() => expect(next()).toHaveTextContent('Por confirmar no Google Calendar'));
    expect(next()).not.toHaveTextContent('Confirmada');
    cleanup();

    open({ [DAY]: [] });
    expect(await within(next()).findByText('Sem consultas marcadas nos próximos 60 dias.')).toBeInTheDocument();
  });
});

describe('what is still to do', () => {
  it('lists tasks by date, says which are late, and opens the contact where they are closed', async () => {
    const { api } = open({
      [TASKS]: () => pageOf([task(), task({ id: 't-2', title: 'Enviar orçamento', due_at: '2026-09-24T15:00:00Z' }), task({ id: 't-3', title: 'Rever plano', due_at: '2026-09-29T15:00:00Z' })]),
      'POST /follow-ups/t-1/complete': task({ state: 'DONE', version: 2 }),
    });
    const rows = (await within(toDo()).findAllByRole('listitem')).map((row) => row.textContent);
    expect(rows).toEqual(['01Ligar à AnaAna Teste · Em atraso · 23/09/2026, 10:00↗', '02Enviar orçamentoAna Teste · Hoje, 16:00↗', '03Rever planoAna Teste · 29/09/2026, 16:00↗']);

    fireEvent.click(within(toDo()).getByRole('button', { name: 'Abrir: Ligar à Ana' }));
    const dialog = await screen.findByRole('dialog', { name: 'Ana Teste' });
    expect(within(dialog).getByRole('button', { name: 'Tarefas e notas' })).toHaveAttribute('aria-pressed', 'true');
    api.answers[TASKS] = pageOf([]);
    fireEvent.click(await within(dialog).findByRole('button', { name: 'Concluir: Ligar à Ana' }));
    await within(dialog).findByText('Tarefa concluída.');
    fireEvent.click(within(dialog).getByRole('button', { name: 'Fechar janela' }));
    expect(await within(toDo()).findByText('Sem tarefas por fazer.')).toBeInTheDocument();
    await waitFor(() => expect(stat('Em acompanhamento')).toHaveTextContent('sem tarefas para hoje'));
  });

  it('shows the first five, and all when asked', async () => {
    open({ [TASKS]: pageOf(Array.from({ length: 7 }, (_, index) => task({ id: `t-${index}`, title: `Tarefa ${index}` }))) });
    expect(await within(toDo()).findAllByRole('listitem')).toHaveLength(5);
    fireEvent.click(within(toDo()).getByRole('button', { name: 'Mostrar as 7' }));

    expect(within(toDo()).getAllByRole('listitem')).toHaveLength(7);
  });
});

describe('contacts in motion', () => {
  it('shows who had something happen last, by channel, and opens them', async () => {
    const people = Array.from({ length: 8 }, (_, index) => card({ id: `c-${index}`, contact: `p-${index}`, contact_name: `Pessoa ${index}`, last_activity_at: `2026-09-2${index % 4}T0${index}:00:00Z`, contact_source: index === 0 ? 'INSTAGRAM' : 'WHATSAPP' }));
    const { api } = open({ [BOARD]: people });
    const shown = () => within(screen.getByRole('region', { name: 'Contactos em movimento' })).queryAllByRole('button', { name: /^P.*Pessoa|^Pessoa/ }).map((item) => item.querySelector('strong')!.textContent);

    await waitFor(() => expect(shown()).toEqual(['Pessoa 7', 'Pessoa 3', 'Pessoa 6', 'Pessoa 2', 'Pessoa 5', 'Pessoa 1']));
    fireEvent.click(screen.getByRole('button', { name: 'Instagram' }));
    expect(shown()).toEqual(['Pessoa 0']);
    fireEvent.click(screen.getByRole('button', { name: /^Pessoa 0/ }));
    await waitFor(() => expect(api.to('GET /contacts/p-0/record')).toHaveLength(1));
  });

  it('says when there is nobody', async () => {
    open({ [BOARD]: [] });

    expect(await screen.findByText('Ainda não há contactos.')).toBeInTheDocument();
  });
});
