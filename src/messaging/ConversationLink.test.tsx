import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { fakeApi, pageOf } from '../test/fakeApi';
import { ConversationList } from './ConversationList';

const conversation = (id: string, changes: object = {}) => ({
  id, channel_identity: `identity-${id}`, identity_version: 1, provider: 'WHATSAPP', handle: id, display_name: `Conversa ${id}`, contact: null, contact_name: null, link_state: 'UNLINKED', state: 'OPEN',
  waiting_on: 'CLINIC', unread_count: 2, unread_revision: 5, assignment_version: 1, last_message_at: '2026-09-24T08:55:00Z', last_inbound_at: '2026-09-24T08:55:00Z', assigned_to: 'staff-1',
  last_message: { preview: 'Bom dia.', direction: 'INBOUND', state: 'RECEIVED' }, ...changes,
});
const LIST = 'GET /conversations';
const recent = [conversation('ana'), conversation('rui')], old = conversation('eva', { state: 'ARCHIVED' }), earlier = conversation('ivo');

/** As the API does: the one asked for leads those found, on the first page. */
function open(opens?: string) {
  const api = fakeApi({
    'GET /me': { id: 'staff-1', username: 'rececao', display_name: 'Equipa Receção', role: 'STAFF' },
    [LIST]: ({ query }) => {
      if (query.page === '2') return pageOf([earlier], { previous: true });
      const asked = [...recent, old].filter(({ id }) => id === query.first);
      return pageOf([...asked, ...recent.filter((row) => !asked.includes(row))], { more: true });
    },
    ...Object.fromEntries([...recent, old, earlier].flatMap((row) => [[`GET /conversations/${row.id}/messages`, pageOf([])], [`POST /conversations/${row.id}/read`, { ...row, unread_count: 0 }]])),
  });
  const client = createQueryClient();
  const page = (id?: string) => <ApiProvider client={client}><ConversationList opens={id ? { page: 'mensagens', id } : undefined} /></ApiProvider>;
  const view = render(page(opens));
  return { api, client, follow: (id: string) => view.rerender(page(id)) };
}
const shown = () => screen.findByRole('heading', { level: 2 });
const gone = () => screen.queryByText('A conversa pedida já não existe.');
const read = (api: ReturnType<typeof open>['api']) => api.calls.map(({ key }) => /^POST .conversations.(\w+).read$/.exec(key)?.[1]).filter(Boolean);
const asked = (api: ReturnType<typeof open>['api']) => api.to(LIST).at(-1)!.query;

beforeEach(() => { vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true }); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it.each([[900, 1], [100, 0]])('opens the conversation that a link asked for, in view on phones (%s px down)', async (top, scrolls) => {
  const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockReturnValue({ top } as DOMRect);
  const { api, client } = open('eva');

  expect(await shown()).toHaveTextContent('Conversa eva');
  expect(new Set(api.to(LIST).map(({ query }) => query.first))).toEqual(new Set(['eva']));
  await waitFor(() => expect(read(api)).toEqual(['eva']));
  api.answers[LIST] = pageOf([{ ...old, last_message: { preview: 'Obrigada!', direction: 'INBOUND', state: 'RECEIVED' } }]);
  await act(async () => { await client.refetchQueries({ queryKey: ['conversations'] }); });
  expect(await screen.findByText('Obrigada!')).toBeInTheDocument();
  expect(scroll).toHaveBeenCalledTimes(scrolls);
});

it('keeps the other pages as they are, and lets go of it once staff filter', async () => {
  const { api } = open('eva');
  await shown();
  fireEvent.click(await screen.findByRole('button', { name: 'Página seguinte' }));
  await waitFor(() => expect(asked(api)).toMatchObject({ page: '2', first: 'eva' }));
  expect(await shown()).toHaveTextContent('Conversa ivo');
  expect(gone()).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('Canal'), { target: { value: 'WHATSAPP' } });

  await waitFor(() => expect(asked(api)).toMatchObject({ page: '1', provider: 'WHATSAPP' }));
  expect(asked(api)).not.toHaveProperty('first');
  expect(await shown()).toHaveTextContent('Conversa ana');
});

it('says when the conversation no longer exists, in view on phones, and takes no other for read', async () => {
  const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockReturnValue({ top: 900 } as DOMRect);
  const { api } = open('gone');

  await waitFor(() => expect(gone()).toHaveAttribute('role', 'status'));
  expect(await shown()).toHaveTextContent('Conversa ana');
  await waitFor(() => expect(scroll).toHaveBeenCalledOnce());
  expect(scroll.mock.contexts[0]).toContainElement(gone());
  await act(async () => { await vi.advanceTimersByTimeAsync(1_000); });
  expect(read(api)).toEqual([]);
});

it('opens another one while the page is open, and keeps a reply that is being sent', async () => {
  const { api, follow } = open();
  api.answers['POST /conversations/ana/messages'] = () => new Promise<object>(() => {});
  fireEvent.change(await screen.findByLabelText('Resposta'), { target: { value: 'Até já.' } });
  await waitFor(() => expect(screen.getByRole('button', { name: 'Enviar resposta' })).toBeEnabled());
  fireEvent.click(screen.getByRole('button', { name: 'Enviar resposta' }));
  follow('eva');

  await waitFor(() => expect(screen.getByRole('heading', { level: 2 })).toHaveTextContent('Conversa eva'));
  await waitFor(() => expect(read(api)).toEqual(['eva']));
  expect(screen.getByText(/^Envios por confirmar: 1\./)).toBeInTheDocument();
});

it('stays on the one that a link opened among the unread, where it no longer belongs', async () => {
  const { api, follow } = open();
  let rui = conversation('rui');
  Object.assign(api.answers, {
    [LIST]: ({ query }: { query: Record<string, string> }) => pageOf(query.first === 'rui' ? [rui, conversation('ana')] : [conversation('ana'), rui].filter(({ unread_count }) => unread_count)),
    'POST /conversations/rui/read': () => (rui = { ...rui, unread_count: 0 }),
  });
  fireEvent.click(await screen.findByLabelText('Apenas não lidas'));
  expect(await shown()).toHaveTextContent('Conversa ana');
  follow('rui');
  await waitFor(() => expect(read(api)).toEqual(['rui']));
  await act(async () => { await vi.advanceTimersByTimeAsync(11_000); });

  expect(await shown()).toHaveTextContent('Conversa rui');
  expect(read(api)).toEqual(['rui']);
});

it('keeps what is typed when the link leads to the conversation on screen, and asks for none that is in the list', async () => {
  const { api, follow } = open();
  fireEvent.change(await screen.findByLabelText('Resposta'), { target: { value: 'A meio' } });
  const before = api.to(LIST).length;
  follow('ana');

  await waitFor(() => expect(read(api)).toEqual(['ana']));
  expect(screen.getByLabelText('Resposta')).toHaveValue('A meio');
  follow('rui');
  await waitFor(() => expect(read(api)).toEqual(['ana', 'rui']));
  expect(await shown()).toHaveTextContent('Conversa rui');
  expect(api.to(LIST).slice(before).every(({ query }) => query.first === undefined)).toBe(true);
});
