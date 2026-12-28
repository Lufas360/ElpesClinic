import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { ConversationList } from './ConversationList';

function wrapper({ children }: { children: ReactNode }) {
  return <ApiProvider client={createQueryClient()}>{children}</ApiProvider>;
}

function respondWith(body: unknown) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname;
      const payload = path === '/api/v1/me'
        ? { id: 'staff-1', username: 'staff', display_name: 'Equipa fictícia', role: 'STAFF' }
        : path.endsWith('/messages')
          ? { count: 0, next: null, previous: null, results: [] }
          : body;
      return new Response(JSON.stringify(payload), { status: 200, headers: { 'Content-Type': 'application/json' } });
    }),
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('ConversationList', () => {
  it('shows provider-neutral conversations with safe status and unread information', async () => {
    respondWith({
      count: 5,
      next: null,
      previous: null,
      results: [
        {
          id: 'conversation-1', provider: 'WHATSAPP', handle: 'hidden', display_name: 'Contacto de exemplo',
          contact: null, link_state: 'UNLINKED', state: 'OPEN', waiting_on: 'CLINIC', unread_count: 2,
          unread_revision: 3, last_message_at: '2026-09-24T09:10:00Z', last_inbound_at: '2026-09-24T09:10:00Z',
          assigned_to: null, last_message: { preview: 'Preciso de ajuda com uma marcação.', direction: 'INBOUND', state: 'RECEIVED' },
        },
        {
          id: 'conversation-2', provider: 'INSTAGRAM', handle: 'hidden', display_name: 'Outro contacto',
          contact: '00000000-0000-4000-8000-000000000123', contact_name: 'Outro contacto', link_state: 'LINKED',
          state: 'OPEN', waiting_on: 'CONTACT', unread_count: 0, unread_revision: 0,
          last_message_at: '2026-09-24T09:11:00Z', last_inbound_at: null, assigned_to: '00000000-0000-4000-8000-000000000124',
          last_message: { preview: 'Mensagem em confirmação.', direction: 'OUTBOUND', state: 'PENDING' },
        },
        {
          id: 'conversation-3', provider: 'MESSENGER', handle: 'hidden', display_name: 'Estado desconhecido',
          contact: null, link_state: 'UNLINKED', state: 'OPEN', waiting_on: 'NONE', unread_count: 0,
          unread_revision: 0, last_message_at: '2026-09-24T09:12:00Z', last_inbound_at: null, assigned_to: null,
          last_message: { preview: 'O resultado não foi confirmado.', direction: 'OUTBOUND', state: 'UNKNOWN' },
        },
        {
          id: 'conversation-4', provider: 'WHATSAPP', handle: 'hidden', display_name: 'Envio falhado',
          contact: null, link_state: 'UNLINKED', state: 'OPEN', waiting_on: 'CLINIC', unread_count: 0,
          unread_revision: 0, last_message_at: '2026-09-24T09:13:00Z', last_inbound_at: null, assigned_to: null,
          last_message: { preview: 'O envio não foi aceite.', direction: 'OUTBOUND', state: 'FAILED' },
        },
        {
          id: 'conversation-5', provider: 'MESSENGER', handle: 'hidden', display_name: 'Resultado pendente',
          contact: null, link_state: 'UNLINKED', state: 'OPEN', waiting_on: 'NONE', unread_count: 0,
          unread_revision: 0, last_message_at: '2026-09-24T09:14:00Z', last_inbound_at: null, assigned_to: null,
          last_message: { preview: 'A entrega ainda não foi confirmada.', direction: 'OUTBOUND', state: 'QUEUED' },
        },
        {
          id: 'conversation-6', provider: 'WHATSAPP', handle: 'hidden', display_name: 'Sem histórico',
          contact: null, link_state: 'UNLINKED', state: 'OPEN', waiting_on: 'NONE', unread_count: 0,
          unread_revision: 0, last_message_at: null, last_inbound_at: null, assigned_to: null, last_message: null,
        },
      ],
    });

    render(<ConversationList />, { wrapper });

    expect(await screen.findByRole('button', { name: /Contacto de exemplo/i })).toBeInTheDocument();
    expect(screen.getByText('10:10')).toBeInTheDocument();
    expect(screen.getAllByText('WhatsApp').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Sem contacto').length).toBeGreaterThan(0);
    expect(screen.getAllByLabelText('Aguarda clínica').length).toBeGreaterThan(0);
    expect(screen.getByLabelText('Aguarda contacto')).toBeInTheDocument();
    expect(screen.getByLabelText('2 mensagens não lidas')).toBeInTheDocument();
    expect(screen.getAllByText('Instagram').length).toBeGreaterThan(0);
    expect(screen.getByText('Ligado')).toBeInTheDocument();
    expect(screen.getByText('Atribuída a outro membro')).toBeInTheDocument();
    expect(screen.getAllByText('Sem atribuição').length).toBeGreaterThan(0);
    expect(screen.getByText('Preciso de ajuda com uma marcação.')).toBeInTheDocument();
    expect(screen.getByText('Mensagem em confirmação.')).toBeInTheDocument();
    expect(screen.getByText('A enviar')).toBeInTheDocument();
    expect(screen.getAllByText('Resultado desconhecido')).toHaveLength(2);
    expect(screen.getByText('Falhou')).toBeInTheDocument();
    expect(screen.getByText('Sem mensagens')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Outro contacto/i }));
    expect(screen.getByRole('button', { name: /Outro contacto/i })).toHaveAttribute('aria-current', 'true');
  });

  it('shows an honest empty inbox state when the API returns no conversations', async () => {
    const fetch = vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname;
      const body = path === '/api/v1/me'
        ? { id: 'staff-1', username: 'staff', display_name: 'Equipa fictícia', role: 'STAFF' }
        : { count: 0, next: null, previous: null, results: [] };
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });
    });
    vi.stubGlobal('fetch', fetch);

    render(<ConversationList />, { wrapper });

    await waitFor(() => expect(screen.getByText('Não existem conversas abertas.')).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText('Estado'), { target: { value: 'ARCHIVED' } });
    await waitFor(() => expect(fetch.mock.calls
      .map(([request]) => new URL((request as Request).url))
      .some((url) => url.pathname === '/api/v1/conversations' && url.searchParams.get('state') === 'ARCHIVED')).toBe(true));
  });

  it('resets to the first page when staff change filters and sends only their selected values', async () => {
    const row = (id: string, name: string) => ({
      id, provider: 'WHATSAPP', handle: 'hidden', display_name: name, contact: null, link_state: 'UNLINKED',
      state: 'OPEN', waiting_on: 'CLINIC', unread_count: 0, unread_revision: 0, assignment_version: 1,
      last_message_at: '2026-09-24T09:10:00Z', last_inbound_at: null, assigned_to: null, last_message: null,
    });
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (url.pathname === '/api/v1/me') return new Response(JSON.stringify({ id: 'staff-1', username: 'staff', display_name: 'Equipa fictícia', role: 'STAFF' }), { status: 200 });
      if (url.pathname.endsWith('/messages')) return new Response(JSON.stringify({ count: 0, next: null, previous: null, results: [] }), { status: 200 });
      const page = url.searchParams.get('page') ?? '1';
      const isWhatsapp = url.searchParams.get('provider') === 'WHATSAPP';
      const results = isWhatsapp ? [row(`w-${page}`, `WhatsApp ${page}`)] : [row(`all-${page}`, `Todas ${page}`)];
      return new Response(JSON.stringify({ count: 2, next: page === '1' ? 'next' : null, previous: page === '2' ? 'previous' : null, results }), { status: 200 });
    });
    vi.stubGlobal('fetch', fetch);

    render(<ConversationList />, { wrapper });
    await screen.findByRole('button', { name: /Todas 1/i });

    const initialConversationRequest = fetch.mock.calls
      .map(([request]) => new URL((request as Request).url))
      .find((url) => url.pathname === '/api/v1/conversations');
    expect(initialConversationRequest?.searchParams.get('state')).toBe('OPEN');
    expect(initialConversationRequest?.searchParams.has('unread_only')).toBe(false);

    fireEvent.click(screen.getByRole('button', { name: 'Página seguinte' }));
    await screen.findByRole('button', { name: /Todas 2/i });

    fireEvent.change(screen.getByLabelText('Canal'), { target: { value: 'WHATSAPP' } });
    await screen.findByRole('button', { name: /WhatsApp 1/i });
    fireEvent.click(screen.getByRole('button', { name: 'Página seguinte' }));
    await screen.findByRole('button', { name: /WhatsApp 2/i });

    fireEvent.change(screen.getByLabelText('Estado'), { target: { value: 'ARCHIVED' } });
    await screen.findByRole('button', { name: /WhatsApp 1/i });
    fireEvent.click(screen.getByRole('button', { name: 'Página seguinte' }));
    await screen.findByRole('button', { name: /WhatsApp 2/i });

    fireEvent.click(screen.getByLabelText('Apenas não lidas'));
    await screen.findByRole('button', { name: /WhatsApp 1/i });

    const calls = fetch.mock.calls.map(([request]) => new URL((request as Request).url));
    expect(calls.some((url) => url.pathname === '/api/v1/conversations' && url.searchParams.get('provider') === 'WHATSAPP' && url.searchParams.get('page') === '2')).toBe(true);
    expect(calls.some((url) => url.pathname === '/api/v1/conversations'
      && url.searchParams.get('provider') === 'WHATSAPP'
      && url.searchParams.get('state') === 'ARCHIVED'
      && url.searchParams.get('unread_only') === 'true'
      && url.searchParams.get('page') === '1')).toBe(true);
  });

  it('keeps filter controls available when a selected filter returns no conversations', async () => {
    const row = {
      id: 'conversation-1', provider: 'WHATSAPP', handle: 'hidden', display_name: 'Conversa inicial', contact: null,
      link_state: 'UNLINKED', state: 'OPEN', waiting_on: 'NONE', unread_count: 0, unread_revision: 0,
      last_message_at: null, last_inbound_at: null, assigned_to: null, last_message: null,
    };
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (url.pathname === '/api/v1/me') return new Response(JSON.stringify({ id: 'staff-1', username: 'staff', display_name: 'Equipa fictícia', role: 'STAFF' }), { status: 200 });
      if (url.pathname.endsWith('/messages')) return new Response(JSON.stringify({ count: 0, next: null, previous: null, results: [] }), { status: 200 });
      const hasProviderFilter = Boolean(url.searchParams.get('provider'));
      return new Response(JSON.stringify({ count: hasProviderFilter ? 0 : 1, next: null, previous: null, results: hasProviderFilter ? [] : [row] }), { status: 200 });
    });
    vi.stubGlobal('fetch', fetch);

    render(<ConversationList />, { wrapper });
    await screen.findByRole('button', { name: /Conversa inicial/i });

    fireEvent.change(screen.getByLabelText('Canal'), { target: { value: 'INSTAGRAM' } });
    expect(await screen.findByText('Não existem conversas para estes filtros.')).toBeInTheDocument();
    expect(screen.getByLabelText('Canal')).toHaveValue('INSTAGRAM');

    fireEvent.click(screen.getByRole('button', { name: 'Limpar filtros' }));
    expect(await screen.findByRole('button', { name: /Conversa inicial/i })).toBeInTheDocument();
  });
});
