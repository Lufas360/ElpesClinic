import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { failure, fakeApi, pageOf } from '../test/fakeApi';
import { api, unwrap } from './client';
import { ApiProvider } from './provider';
import { queryKeys, useContacts, useMe } from './queries';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

function Pages() {
  const contacts = useContacts({});
  const me = useMe();
  const agenda = useQuery({ queryKey: queryKeys.agenda, queryFn: () => unwrap(api.GET('/api/v1/services')) });
  return <p>{contacts.isSuccess && agenda.isSuccess && me.isSuccess ? 'pronto' : 'a carregar'}</p>;
}

const move = () => api.POST('/api/v1/journey/cards/{card_id}/move', {
  params: { path: { card_id: 'card-1' } }, body: { version: 1, to_stage: 'PENDENCIA', reason: '' },
});

it.each([
  ['succeeds', () => ({ id: 'card-1' })],
  ['is refused', () => failure(409, 'conflict', 'O registo foi alterado entretanto.')],
  ['gets no answer', () => { throw new TypeError('Resposta perdida'); }],
])('reads everything on screen again when a write %s', async (_outcome, answer) => {
  const { to } = fakeApi({
    'GET /contacts': pageOf([]), 'GET /services': [], 'GET /me': { id: 'staff-1', role: 'STAFF' },
    'POST /journey/cards/card-1/move': answer,
  });
  render(<ApiProvider><Pages /></ApiProvider>);
  await screen.findByText('pronto');

  await move().catch(() => undefined);

  await waitFor(() => {
    expect(to('GET /contacts')).toHaveLength(2);
    expect(to('GET /services')).toHaveLength(2);
  });
  expect(to('GET /me')).toHaveLength(1);
});

it('reads nothing again after a read', async () => {
  const { to } = fakeApi({ 'GET /contacts': pageOf([]), 'GET /services': [], 'GET /me': { id: 'staff-1', role: 'STAFF' } });
  render(<ApiProvider><Pages /></ApiProvider>);
  await screen.findByText('pronto');

  await api.GET('/api/v1/staff');

  expect(to('GET /contacts')).toHaveLength(1);
});

it('checks the messaging session again, and leaves what is keyed by it to that check', async () => {
  const { to } = fakeApi({
    'GET /contacts': pageOf([]), 'GET /services': [], 'GET /me': { id: 'staff-1', role: 'STAFF' },
    'GET /staff': [], 'GET /journey/board': [], 'POST /journey/cards/card-1/move': { id: 'card-1' },
  });
  function Session() {
    useQuery({ queryKey: queryKeys.messagingSession, queryFn: () => unwrap(api.GET('/api/v1/staff')) });
    useQuery({ queryKey: queryKeys.notificationAttention('staff-1'), queryFn: () => unwrap(api.GET('/api/v1/journey/board')) });
    return <Pages />;
  }
  render(<ApiProvider><Session /></ApiProvider>);
  await screen.findByText('pronto');

  await move();

  await waitFor(() => expect(to('GET /contacts')).toHaveLength(2));
  expect(to('GET /staff')).toHaveLength(2);
  expect(to('GET /journey/board')).toHaveLength(1);
});

it('does not read twice what the write itself refreshes', async () => {
  const { to } = fakeApi({
    'GET /contacts': pageOf([]), 'GET /services': [], 'GET /me': { id: 'staff-1', role: 'STAFF' },
    'POST /journey/cards/card-1/move': { id: 'card-1' },
  });
  function Mover() {
    const client = useQueryClient();
    return <button onClick={async () => { await move(); await client.invalidateQueries({ queryKey: ['contacts'] }); }}>Mover</button>;
  }
  render(<ApiProvider><Pages /><Mover /></ApiProvider>);
  await screen.findByText('pronto');

  act(() => screen.getByText('Mover').click());

  await waitFor(() => expect(to('GET /services')).toHaveLength(2));
  expect(to('GET /contacts')).toHaveLength(2);
});

it('does not show a first read that began before the write and is still under way', async () => {
  let answerOldRead!: (page: object) => void;
  const { answers, to } = fakeApi({
    'GET /contacts': () => new Promise<object>((resolve) => { answerOldRead = resolve; }),
    'GET /services': [], 'GET /me': { id: 'staff-1', role: 'STAFF' }, 'POST /journey/cards/card-1/move': { id: 'card-1' },
  });
  function Count() { return <output>{useContacts({}).data?.count ?? 'a ler'}</output>; }
  render(<ApiProvider><Count /></ApiProvider>);
  await waitFor(() => expect(to('GET /contacts')).toHaveLength(1));

  await move();
  answers['GET /contacts'] = pageOf([], { count: 3 });
  await waitFor(() => expect(to('GET /contacts')).toHaveLength(2));
  await act(async () => answerOldRead(pageOf([], { count: 2 })));

  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('3'));
});

it('does not trust a read that was under way when the write finished', async () => {
  const { answers, to } = fakeApi({
    'GET /contacts': pageOf([], { count: 1 }), 'GET /services': [], 'GET /me': { id: 'staff-1', role: 'STAFF' },
    'POST /journey/cards/card-1/move': { id: 'card-1' },
  });
  function Count() {
    const contacts = useContacts({});
    return <><button onClick={() => { void contacts.refetch(); }}>Reler</button><output>{contacts.data?.count}</output></>;
  }
  render(<ApiProvider><Pages /><Count /></ApiProvider>);
  await screen.findByText('pronto');
  let answerOldRead!: (page: object) => void;
  answers['GET /contacts'] = () => new Promise<object>((resolve) => { answerOldRead = resolve; });
  act(() => screen.getByText('Reler').click());
  await waitFor(() => expect(to('GET /contacts')).toHaveLength(2));

  await move();
  answers['GET /contacts'] = pageOf([], { count: 3 });
  await act(async () => answerOldRead(pageOf([], { count: 2 })));

  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('3'));
});
