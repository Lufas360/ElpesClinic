import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { fakeApi, pageOf } from '../test/fakeApi';
import { ConversationList } from './ConversationList';

const conversation = (id: string, name: string, changes: object = {}) => ({
  id, channel_identity: `identity-${id}`, identity_version: 1, provider: 'WHATSAPP', handle: name, display_name: name, contact: null, contact_name: null, link_state: 'UNLINKED', state: 'OPEN',
  waiting_on: 'CLINIC', unread_count: 2, unread_revision: 5, assignment_version: 1, last_message_at: '2026-09-24T08:55:00Z', last_inbound_at: '2026-09-24T08:55:00Z', assigned_to: null,
  last_message: { preview: 'Bom dia.', direction: 'INBOUND', state: 'RECEIVED' }, ...changes,
});
const message = { id: 'm-1', body: 'Bom dia, têm vagas?', direction: 'INBOUND', state: 'RECEIVED', kind: 'TEXT', media_type: null, sent_at: '2026-09-24T08:55:00Z', appointment_reply: null, follow_up: null, error_code: null };
const LIST = 'GET /conversations', ANA = 'POST /conversations/ana/read', RUI = 'POST /conversations/rui/read';

function open() {
  const api = fakeApi({
    'GET /me': { id: 'staff-1', username: 'rececao', display_name: 'Equipa Receção', role: 'STAFF' }, [LIST]: pageOf([conversation('ana', 'Ana WA'), conversation('rui', 'Rui WA')]),
    'GET /conversations/ana/messages': pageOf([message]), 'GET /conversations/rui/messages': pageOf([{ ...message, body: 'Olá.' }]),
    [ANA]: conversation('ana', 'Ana WA', { unread_count: 0 }), [RUI]: conversation('rui', 'Rui WA', { unread_count: 0 }),
  });
  const client = createQueryClient();
  render(<ApiProvider client={client}><ConversationList /></ApiProvider>);
  return { api, client };
}
const row = (name: string) => screen.getByRole('button', { name: new RegExp(`^${name}`) });

beforeEach(() => { vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true }); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

it('shows the first conversation without telling the team that it was read', async () => {
  const { api } = open();

  expect(await screen.findByText('Bom dia, têm vagas?')).toBeInTheDocument();
  await act(async () => { await vi.advanceTimersByTimeAsync(11_000); });
  expect(api.to(ANA)).toHaveLength(0);
});

it('marks a conversation read when someone chooses it, also the one already shown', async () => {
  const { api } = open();
  await screen.findByText('Bom dia, têm vagas?');
  fireEvent.click(row('Ana WA'));
  await waitFor(() => expect(api.to(ANA).map((call) => call.body)).toEqual([{ unread_revision: 5 }]));

  fireEvent.click(row('Rui WA'));
  await screen.findByText('Olá.');
  await waitFor(() => expect(api.to(RUI)).toHaveLength(1));
  expect(api.to(ANA)).toHaveLength(1);
});

it('marks what arrives while it is the chosen one', async () => {
  const { api, client } = open();
  await screen.findByText('Bom dia, têm vagas?');
  fireEvent.click(row('Ana WA'));
  await waitFor(() => expect(api.to(ANA)).toHaveLength(1));
  api.answers[LIST] = pageOf([conversation('ana', 'Ana WA', { unread_count: 1, unread_revision: 6 })]);
  await act(async () => { await client.refetchQueries({ queryKey: ['conversations'] }); });

  await waitFor(() => expect(api.to(ANA).at(-1)?.body).toEqual({ unread_revision: 6 }));
});

it('does not take the chosen one as read when it left the list and comes back by itself', async () => {
  const { api, client } = open();
  const list = async (...rows: object[]) => {
    api.answers[LIST] = pageOf(rows);
    await act(async () => { await client.refetchQueries({ queryKey: ['conversations'] }); });
  };
  await screen.findByText('Bom dia, têm vagas?');
  fireEvent.click(row('Ana WA'));
  await waitFor(() => expect(api.to(ANA)).toHaveLength(1));
  await list();
  expect(await screen.findByText('Sem conversa selecionada')).toBeInTheDocument();
  await list(conversation('ana', 'Ana WA', { unread_count: 1, unread_revision: 6 }));

  expect(await screen.findByText('Bom dia, têm vagas?')).toBeInTheDocument();
  await act(async () => { await vi.advanceTimersByTimeAsync(1_000); });
  expect(api.to(ANA)).toHaveLength(1);
});

it('stays on the chosen one among the unread, where it no longer belongs', async () => {
  const { api } = open();
  let ana = conversation('ana', 'Ana WA', { assigned_to: 'staff-1' });
  const all = () => [conversation('rui', 'Rui WA'), ana];
  Object.assign(api.answers, {
    [LIST]: ({ query }: { query: Record<string, string> }) => pageOf([...all().filter(({ id }) => id === query.first), ...all().filter(({ id, unread_count }) => id !== query.first && unread_count)]),
    [ANA]: () => (ana = { ...ana, unread_count: 0 }),
  });
  fireEvent.click(await screen.findByLabelText('Apenas não lidas'));
  await screen.findByText('Olá.');
  fireEvent.click(await screen.findByRole('button', { name: /^Ana WA/ }));
  expect(screen.queryByText('A carregar conversas…')).not.toBeInTheDocument();
  fireEvent.change(await screen.findByLabelText('Resposta'), { target: { value: 'A meio' } });
  await waitFor(() => expect(api.to(ANA)).toHaveLength(1));
  await act(async () => { await vi.advanceTimersByTimeAsync(11_000); });

  expect(row('Ana WA')).toHaveAttribute('aria-current', 'true');
  expect(screen.getByLabelText('Resposta')).toHaveValue('A meio');
  expect(api.to(RUI)).toHaveLength(0);
});

it('leaves the list in its order when all are shown', async () => {
  const { api } = open();
  fireEvent.click(await screen.findByRole('button', { name: /^Rui WA/ }));
  await waitFor(() => expect(api.to(RUI)).toHaveLength(1));
  await act(async () => { await vi.advanceTimersByTimeAsync(11_000); });

  expect(api.to(LIST).every(({ query }) => query.first === undefined)).toBe(true);
});

it('does not take the next one as read when the chosen one leaves the list', async () => {
  const { api, client } = open();
  await screen.findByText('Bom dia, têm vagas?');
  fireEvent.click(row('Ana WA'));
  await waitFor(() => expect(api.to(ANA)).toHaveLength(1));
  api.answers[LIST] = pageOf([conversation('rui', 'Rui WA')]);
  await act(async () => { await client.refetchQueries({ queryKey: ['conversations'] }); });

  expect(await screen.findByText('Olá.')).toBeInTheDocument();
  expect(api.to(RUI)).toHaveLength(0);
});
