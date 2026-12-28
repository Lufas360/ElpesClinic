import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { useEffect, type ReactNode } from 'react';
import { useQueryClient, type QueryClient } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { useUnreadConversations } from '../api/queries';
import { ConversationList } from './ConversationList';

const me = { id: 'staff-1', username: 'staff', display_name: 'Equipa fictícia', role: 'STAFF' };

function wrapper({ children }: { children: ReactNode }) {
  const client = createQueryClient();
  client.setDefaultOptions({ queries: { refetchOnWindowFocus: false, retry: false } });
  return <ApiProvider client={client}>{children}</ApiProvider>;
}

function ConversationListWithUnreadQuery() {
  const unread = useUnreadConversations();
  return <>
    <span>{unread.data ? 'Unread ready' : 'Unread loading'}</span>
    <ConversationList />
  </>;
}

function ConversationListWithQueryClient({ onReady }: { onReady: (queryClient: QueryClient) => void }) {
  const queryClient = useQueryClient();
  useEffect(() => onReady(queryClient), [onReady, queryClient]);
  return <ConversationList />;
}

function conversation(assignedTo: string | null, assignmentVersion = 1) {
  return {
    id: 'conversation-1', provider: 'WHATSAPP', handle: 'hidden', display_name: 'Contacto fictício',
    contact: null, link_state: 'UNLINKED', state: 'OPEN', waiting_on: 'CLINIC', unread_count: 0,
    unread_revision: 0, assignment_version: assignmentVersion, last_message_at: '2026-09-24T09:10:00Z',
    last_inbound_at: '2026-09-24T09:10:00Z', assigned_to: assignedTo, last_message: null,
  };
}

function response(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

function installApi(initial = conversation(null)) {
  let current = initial;
  const fetch = vi.fn(async (request: Request) => {
    const url = new URL(request.url);
    if (url.pathname === '/api/v1/me') return response(me);
    if (url.pathname.endsWith('/unread')) return response({ conversations: 1 });
    if (url.pathname.endsWith('/messages')) return response({ count: 0, next: null, previous: null, results: [] });
    if (url.pathname.endsWith('/claim')) {
      current = conversation(me.id, current.assignment_version + 1);
      return response(current);
    }
    if (url.pathname.endsWith('/release')) {
      current = conversation(null, current.assignment_version + 1);
      return response(current);
    }
    return response({ count: 1, next: null, previous: null, results: [current] });
  });
  vi.stubGlobal('fetch', fetch);
  return fetch;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('assignment controls', () => {
  it('lets the signed-in staff member claim an unassigned conversation with its current version', async () => {
    const fetch = installApi();

    render(<ConversationListWithUnreadQuery />, { wrapper });
    await screen.findByText('Unread ready');
    fireEvent.click(await screen.findByRole('button', { name: 'Assumir conversa' }));

    await waitFor(() => expect(screen.getByText('Atribuída a si')).toBeInTheDocument());
    expect(screen.queryByText(/Cannot read properties/)).not.toBeInTheDocument();
    const claim = fetch.mock.calls.find(([request]) => new URL((request as Request).url).pathname.endsWith('/claim'))?.[0] as Request;
    expect(await claim.json()).toEqual({ assignment_version: 1 });
  });

  it('lets the current owner release the conversation with the native keyboard-accessible control', async () => {
    const fetch = installApi(conversation(me.id, 4));

    render(<ConversationList />, { wrapper });
    const release = await screen.findByRole('button', { name: 'Libertar conversa' });
    release.focus();
    expect(release).toHaveFocus();
    fireEvent.click(release);

    await waitFor(() => expect(screen.getByRole('button', { name: 'Assumir conversa' })).toBeInTheDocument());
    const request = fetch.mock.calls.find(([call]) => new URL((call as Request).url).pathname.endsWith('/release'))?.[0] as Request;
    expect(await request.json()).toEqual({ assignment_version: 4 });
  });

  it('shows another owner honestly and disables sending without relying on the browser for authorization', async () => {
    installApi(conversation('staff-2', 7));

    render(<ConversationList />, { wrapper });

    expect(await screen.findByText('Atribuída a outro membro')).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'Resposta' })).toBeDisabled();
    expect(screen.getAllByText('Esta conversa está atribuída a outro membro da equipa.')).toHaveLength(2);
    expect(screen.getByRole('button', { name: 'Enviar resposta' })).toBeDisabled();
  });

  it('keeps the draft locked after a failed automatic refresh, then unlocks it after an explicit successful retry', async () => {
    let conversationReads = 0;
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (url.pathname === '/api/v1/me') return response(me);
      if (url.pathname.endsWith('/messages')) return response({ count: 0, next: null, previous: null, results: [] });
      if (url.pathname.endsWith('/release')) {
        return response({ error: { code: 'stale_assignment', message: 'A conversa mudou.', details: {} } }, 409);
      }
      conversationReads += 1;
      if (conversationReads === 1) {
        return response({ count: 1, next: null, previous: null, results: [conversation(me.id, 2)] });
      }
      if (conversationReads === 2) {
        return response({ error: { code: 'service_unavailable', message: 'Indisponível.', details: {} } }, 503);
      }
      return response({ count: 1, next: null, previous: null, results: [conversation(me.id, 2)] });
    });
    vi.stubGlobal('fetch', fetch);

    render(<ConversationList />, { wrapper });
    const draft = 'Rascunho fictício que deve permanecer.';
    const input = await screen.findByRole('textbox', { name: 'Resposta' });
    fireEvent.change(input, { target: { value: draft } });
    fireEvent.click(screen.getByRole('button', { name: 'Libertar conversa' }));

    expect(await screen.findByText('A atribuição mudou. Atualize a conversa antes de tentar novamente; o rascunho foi mantido.')).toBeInTheDocument();
    expect(input).toHaveValue(draft);
    expect(input).toBeDisabled();
    expect(screen.getByText('Não foi possível atualizar as conversas. O estado apresentado pode estar desatualizado.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
    await waitFor(() => expect(input).toBeEnabled());
    expect(input).toHaveValue(draft);
  });

  it('does not let a former owner compose while the successful release refresh is still pending', async () => {
    let resolveRefresh!: (value: Response) => void;
    const refresh = new Promise<Response>((resolve) => { resolveRefresh = resolve; });
    let conversationReads = 0;
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (url.pathname === '/api/v1/me') return response(me);
      if (url.pathname.endsWith('/messages')) return response({ count: 0, next: null, previous: null, results: [] });
      if (url.pathname.endsWith('/release')) return response(conversation(null, 5));
      conversationReads += 1;
      return conversationReads === 1
        ? response({ count: 1, next: null, previous: null, results: [conversation(me.id, 4)] })
        : refresh;
    });
    vi.stubGlobal('fetch', fetch);

    render(<ConversationList />, { wrapper });
    const input = await screen.findByRole('textbox', { name: 'Resposta' });
    fireEvent.change(input, { target: { value: 'Resposta fictícia.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Libertar conversa' }));

    await waitFor(() => expect(screen.getByRole('button', { name: 'A atualizar…' })).toBeDisabled());
    expect(input).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Enviar resposta' })).toBeDisabled();
    resolveRefresh(response({ count: 1, next: null, previous: null, results: [conversation(null, 5)] }));
  });

  it('unlocks a confirmed owner after a failed release is revalidated without a version change', async () => {
    let resolveRefresh!: (value: Response) => void;
    const refresh = new Promise<Response>((resolve) => { resolveRefresh = resolve; });
    let conversationReads = 0;
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (url.pathname === '/api/v1/me') return response(me);
      if (url.pathname.endsWith('/messages')) return response({ count: 0, next: null, previous: null, results: [] });
      if (url.pathname.endsWith('/release')) {
        return response({ error: { code: 'provider_unavailable', message: 'Indisponível.', details: {} } }, 503);
      }
      conversationReads += 1;
      return conversationReads === 1
        ? response({ count: 1, next: null, previous: null, results: [conversation(me.id, 6)] })
        : refresh;
    });
    vi.stubGlobal('fetch', fetch);

    render(<ConversationList />, { wrapper });
    const input = await screen.findByRole('textbox', { name: 'Resposta' });
    fireEvent.change(input, { target: { value: 'Rascunho confirmado.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Libertar conversa' }));

    await waitFor(() => expect(input).toBeDisabled());
    resolveRefresh(response({ count: 1, next: null, previous: null, results: [conversation(me.id, 6)] }));
    await waitFor(() => expect(input).toBeEnabled());
    expect(input).toHaveValue('Rascunho confirmado.');
  });

  it('confirms a retained draft after a later successful background list refresh', async () => {
    let queryClient: QueryClient | undefined;
    let conversationReads = 0;
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (url.pathname === '/api/v1/me') return response(me);
      if (url.pathname.endsWith('/messages')) return response({ count: 0, next: null, previous: null, results: [] });
      if (url.pathname.endsWith('/release')) {
        return response({ error: { code: 'provider_unavailable', message: 'Indisponível.', details: {} } }, 503);
      }
      conversationReads += 1;
      if (conversationReads === 1) {
        return response({ count: 1, next: null, previous: null, results: [conversation(me.id, 6)] });
      }
      if (conversationReads === 2) {
        return response({ error: { code: 'service_unavailable', message: 'Indisponível.', details: {} } }, 503);
      }
      return response({ count: 1, next: null, previous: null, results: [conversation(me.id, 6)] });
    });
    vi.stubGlobal('fetch', fetch);

    render(<ConversationListWithQueryClient onReady={(client) => { queryClient = client; }} />, { wrapper });
    const input = await screen.findByRole('textbox', { name: 'Resposta' });
    fireEvent.change(input, { target: { value: 'Rascunho recuperado.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Libertar conversa' }));

    await waitFor(() => expect(input).toBeDisabled());
    await waitFor(() => expect(queryClient).toBeDefined());
    await queryClient!.invalidateQueries({ queryKey: ['conversations'] });
    await waitFor(() => expect(input).toBeEnabled());
    expect(input).toHaveValue('Rascunho recuperado.');
  });

  it('keeps assigned rows neutral until the signed-in identity is confirmed', async () => {
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (url.pathname === '/api/v1/me') {
        return response({ error: { code: 'service_unavailable', message: 'Indisponível.', details: {} } }, 503);
      }
      if (url.pathname.endsWith('/messages')) return response({ count: 0, next: null, previous: null, results: [] });
      return response({ count: 1, next: null, previous: null, results: [conversation(me.id, 3)] });
    });
    vi.stubGlobal('fetch', fetch);

    render(<ConversationList />, { wrapper });

    expect(await screen.findByText('A confirmar responsável')).toBeInTheDocument();
    expect(screen.getByText('Não foi possível confirmar o responsável atual.')).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'Resposta' })).toBeDisabled();
  });
});
