import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { queryKeys } from '../api/queries';
import { ConversationList } from './ConversationList';

const showModal = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'showModal');
const close = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'close');
afterEach(() => {
  cleanup(); vi.unstubAllGlobals();
  for (const [name, descriptor] of [['showModal', showModal], ['close', close]] as const) {
    if (descriptor) Object.defineProperty(HTMLDialogElement.prototype, name, descriptor);
    else delete (HTMLDialogElement.prototype as Partial<HTMLDialogElement>)[name];
  }
});

it.each(['link', 'unlink'].flatMap((action) => [
  { action, outcome: 'pending', empty: false }, { action, outcome: 'lost', empty: false },
  { action, outcome: 'pending', empty: true }, { action, outcome: 'lost', empty: true },
]))('retains a $outcome $action when polling changes the sidebar (empty=$empty)', async ({action, outcome, empty}) => {
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
  const row = (id: string) => ({ id, channel_identity: `identity-${id}`, identity_version: 1, provider: 'WHATSAPP', handle: 'fictional', display_name: `Conversa fictícia ${id}`, contact: action === 'unlink' ? 'contact-1' : null, link_state: action === 'unlink' ? 'LINKED' : 'UNLINKED', state: 'OPEN', waiting_on: 'NONE', unread_count: 0, unread_revision: 0, assignment_version: 1, assigned_to: null, last_message: null, last_message_at: null, last_inbound_at: null });
  let page = { count: 21, results: [row('a')], previous: null, next: 'unused' as string | null };
  let mode = outcome;
  let release: (() => void) | undefined;
  const writes: unknown[] = [];
  vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
    const path = new URL(request.url).pathname;
    const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });
    if (path.endsWith(`/${action}`)) {
      expect(path).toContain(`/identity-a/${action}`); writes.push(await request.json());
      if (mode === 'lost') throw new TypeError('Resposta perdida');
      if (mode === 'pending') await new Promise<void>((resolve) => { release = resolve; });
      return json({ id: 'identity-a', version: 2, contact: 'contact-1', link_state: 'LINKED' });
    }
    return json(path.endsWith('/me') ? { id: 'staff-1', role: 'STAFF' }
      : path.endsWith('/contacts') ? { count: 1, previous: null, next: null, results: [{ id: 'contact-1', display_name: 'Contacto fictício', phone: null, email: null }] }
      : path.endsWith('/messages') ? { count: 0, previous: null, next: null, results: [] }
      : page);
  }));
  const client = createQueryClient();
  render(<ApiProvider client={client}><ConversationList /></ApiProvider>);
  const title = action === 'link' ? 'Associar contacto' : 'Remover associação';
  fireEvent.click(await screen.findByRole('button', { name: title }));
  if (action === 'link') fireEvent.click(await screen.findByRole('radio', { name: /Contacto fictício/ }));
  fireEvent.click(screen.getByRole('button', { name: action === 'link' ? 'Confirmar associação' : 'Confirmar remoção' }));
  await waitFor(() => expect(writes).toHaveLength(1));
  if (outcome === 'lost') await screen.findByText(/Não foi possível confirmar/);
  page = { count: empty ? 0 : 21, results: empty ? [] : [row('b')], previous: null, next: null };
  await act(async () => { client.setQueriesData({ queryKey: ['conversations'] }, page); });
  await waitFor(() => expect(screen.getByRole('dialog', { name: title })).toBeInTheDocument());
  expect(screen.getByRole('button', { name: 'Fechar' })).toBeDisabled();
  if (outcome === 'lost') {
    mode = 'ok'; fireEvent.click(screen.getByRole('button', { name: 'Confirmar o mesmo pedido' }));
  } else release?.();
  await screen.findByText(action === 'link' ? 'Contacto associado.' : 'Associação removida.');
  fireEvent.click(screen.getByRole('button', { name: 'Fechar' }));
  expect(writes[0]).toEqual(action === 'link' ? { contact: 'contact-1', version: 1 } : { version: 1 });
  if (outcome === 'lost') expect(writes[1]).toEqual(writes[0]);
  if (empty) await waitFor(() => expect(document.activeElement?.textContent).toContain('Sem conversa selecionada'));
  else await waitFor(() => expect(screen.getByRole('heading', { name: 'Conversa fictícia b' })).toHaveFocus());
});

it.each(['close', 'discard', 'success'])('restores focus to the connected association trigger after %s', async (outcome) => {
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
  vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
    const path = new URL(request.url).pathname;
    return new Response(JSON.stringify(path.endsWith('/me') ? { id: 'staff-1', role: 'STAFF' }
      : path.endsWith('/link') ? { id: 'identity-a', version: 2, contact: 'contact-1', link_state: 'LINKED' }
      : path.endsWith('/contacts') ? { count: 1, previous: null, next: null, results: [{ id: 'contact-1', display_name: 'Contacto fictício', phone: null, email: null }] }
      : path.endsWith('/messages') ? { count: 0, previous: null, next: null, results: [] }
      : { count: 1, previous: null, next: null, results: [{ id: 'a', channel_identity: 'identity-a', identity_version: 1, provider: 'WHATSAPP', display_name: 'Conversa fictícia', contact: null, link_state: 'UNLINKED', state: 'OPEN', waiting_on: 'NONE', unread_count: 0, unread_revision: 0, assignment_version: 1, assigned_to: null, last_message: null, last_message_at: null }] }), { status: 200, headers: { 'Content-Type': 'application/json' } });
  }));
  render(<ApiProvider><ConversationList /></ApiProvider>);
  const trigger = await screen.findByRole('button', { name: 'Associar contacto' });
  fireEvent.click(trigger);
  if (outcome !== 'close') {
    fireEvent.click(await screen.findByRole('radio', { name: /Contacto fictício/ }));
    if (outcome === 'success') {
      fireEvent.click(screen.getByRole('button', { name: 'Confirmar associação' }));
      await screen.findByText('Contacto associado.');
    }
  }
  fireEvent.click(screen.getByRole('button', { name: /^Fechar$/ }));
  if (outcome === 'discard') fireEvent.click(screen.getByRole('button', { name: 'Descartar alterações' }));
  expect(trigger).toHaveFocus();
});

it('refreshes an unlinked conversation without removing history and restores focus after its trigger disappears', async () => {
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
  let linked = true;
  vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
    const path = new URL(request.url).pathname;
    if (path.endsWith('/unlink')) linked = false;
    return new Response(JSON.stringify(path.endsWith('/me') ? { id: 'staff-1', role: 'STAFF' }
      : path.endsWith('/unlink') ? { id: 'identity-a', version: 2, contact: null, link_state: 'UNLINKED' }
      : path.endsWith('/messages') ? { count: 1, previous: null, next: null, results: [{ id: 'message-a', body: 'Histórico fictício preservado.', direction: 'INBOUND', kind: 'TEXT', state: 'RECEIVED', sent_at: '2026-09-24T09:00:00Z' }] }
      : { count: 1, previous: null, next: null, results: [{ id: 'a', channel_identity: 'identity-a', identity_version: linked ? 1 : 2, provider: 'WHATSAPP', display_name: linked ? 'Contacto fictício' : 'Perfil fictício', contact: linked ? 'contact-1' : null, link_state: linked ? 'LINKED' : 'UNLINKED', state: 'OPEN', waiting_on: 'NONE', unread_count: 0, unread_revision: 0, assignment_version: 1, assigned_to: null, last_message: null, last_message_at: null }] }), { status: 200, headers: { 'Content-Type': 'application/json' } });
  }));
  render(<ApiProvider><ConversationList /></ApiProvider>);
  const trigger = await screen.findByRole('button', { name: 'Remover associação' });
  fireEvent.click(trigger); fireEvent.click(screen.getByRole('button', { name: 'Fechar' }));
  expect(trigger).toHaveFocus();
  fireEvent.click(trigger); fireEvent.click(screen.getByRole('button', { name: 'Confirmar remoção' }));
  await screen.findByText('Associação removida.');
  fireEvent.click(screen.getByRole('button', { name: 'Fechar' }));
  expect(screen.getByRole('heading', { name: 'Perfil fictício' })).toHaveFocus();
  expect(screen.getByRole('button', { name: 'Associar contacto' })).toBeEnabled();
  expect(screen.getByText('Histórico fictício preservado.')).toBeInTheDocument();
});

it.each(['link', 'unlink'].flatMap((action) => [{ action, recovery: 'retry' }, { action, recovery: 'cached-filter' }]))('requires a successful inbox refresh after a $action conflict ($recovery)', async ({ action, recovery }) => {
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
  let failedRefresh = false, writes = 0;
  let holdFiltered = false, releaseFiltered: (() => void) | undefined;
  const versions: number[] = [];
  vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
    const path = new URL(request.url).pathname;
    if (path.endsWith('/conversations') && new URL(request.url).searchParams.has('provider') && holdFiltered) {
      await new Promise<void>((resolve) => { releaseFiltered = resolve; });
    }
    let status = 200, body: unknown;
    if (path.endsWith(`/${action}`)) {
      versions.push((await request.json()).version); writes += 1;
      if (writes === 1) { failedRefresh = true; status = 409; body = { error: { code: 'conflict', message: 'Associação alterada.' } }; }
      else body = { id: 'identity-a', version: 3, contact: null, link_state: 'UNLINKED' };
    } else if (path.endsWith('/me')) body = { id: 'staff-1', role: 'STAFF' };
    else if (path.endsWith('/messages')) body = { count: 0, previous: null, next: null, results: [] };
    else if (path.endsWith('/contacts')) body = { count: 1, previous: null, next: null, results: [{ id: 'contact-1', display_name: 'Contacto fictício', phone: null, email: null }] };
    else if (failedRefresh) { status = 503; body = { error: { code: 'unavailable', message: 'Indisponível.' } }; }
    else body = { count: 1, previous: null, next: null, results: [{ id: 'a', channel_identity: 'identity-a', identity_version: writes ? 2 : 1, provider: 'WHATSAPP', display_name: 'Perfil fictício', contact: action === 'unlink' ? 'contact-1' : null, link_state: action === 'unlink' ? 'LINKED' : 'UNLINKED', state: 'OPEN', waiting_on: 'NONE', unread_count: 0, unread_revision: 0, assignment_version: 1, assigned_to: null, last_message: null, last_message_at: null }] };
    return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
  }));
  const client = createQueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  render(<ApiProvider client={client}><ConversationList /></ApiProvider>);
  const title = action === 'link' ? 'Associar contacto' : 'Remover associação';
  const confirmation = action === 'link' ? 'Confirmar associação' : 'Confirmar remoção';
  const trigger = await screen.findByRole('button', { name: title });
  const oldPage = client.getQueriesData({ queryKey: ['conversations'] })[0][1];
  fireEvent.click(trigger);
  if (action === 'link') fireEvent.click(await screen.findByRole('radio', { name: /Contacto fictício/ }));
  fireEvent.click(screen.getByRole('button', { name: confirmation }));
  await screen.findByText(/A associação mudou/);
  fireEvent.click(screen.getByRole('button', { name: 'Fechar' }));
  expect(screen.getByRole('button', { name: title })).toBeDisabled();
  expect(screen.getByRole('heading', { name: 'Perfil fictício' })).toHaveFocus();
  fireEvent.click(screen.getByRole('button', { name: title }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument(); expect(versions).toEqual([1]);
  if (recovery === 'cached-filter') {
    client.setQueryData(queryKeys.conversations({ provider: 'WHATSAPP', state: 'OPEN', page: 1, pageSize: 20 }), oldPage);
    holdFiltered = true;
    fireEvent.change(screen.getByRole('combobox', { name: 'Canal' }), { target: { value: 'WHATSAPP' } });
    await waitFor(() => expect(releaseFiltered).toBeTypeOf('function'));
    expect(screen.getByRole('button', { name: title })).toBeDisabled();
    failedRefresh = false; holdFiltered = false; releaseFiltered?.();
  } else {
    failedRefresh = false;
    fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
  }
  await waitFor(() => expect(screen.getByRole('button', { name: title })).toBeEnabled());
  fireEvent.click(screen.getByRole('button', { name: title }));
  if (action === 'link') fireEvent.click(await screen.findByRole('radio', { name: /Contacto fictício/ }));
  fireEvent.click(screen.getByRole('button', { name: confirmation }));
  await screen.findByText(action === 'link' ? 'Contacto associado.' : 'Associação removida.');
  expect(versions).toEqual([1, 2]);
});
