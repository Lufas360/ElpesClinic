import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { MessageHistory } from './MessageHistory';

function wrapper({ children }: { children: ReactNode }) {
  return <ApiProvider client={createQueryClient()}>{children}</ApiProvider>;
}

const conversation = {
  id: 'conversation-1', provider: 'WHATSAPP', handle: 'hidden', display_name: 'Contacto de exemplo',
  contact: null, link_state: 'UNLINKED', state: 'OPEN', waiting_on: 'CLINIC', unread_count: 1,
  unread_revision: 2, last_message_at: '2026-09-24T09:10:00Z', last_inbound_at: '2026-09-24T09:10:00Z',
  assigned_to: null, last_message: null,
} as const;

function historyPage(page: number) {
  return {
    count: 3,
    next: page === 1 ? 'http://test.local/api/v1/conversations/conversation-1/messages?page=2' : null,
    previous: page === 2 ? 'http://test.local/api/v1/conversations/conversation-1/messages?page=1' : null,
    results: page === 1
      ? [
        { id: 'message-3', direction: 'OUTBOUND', kind: 'TEXT', body: 'A resposta ainda aguarda confirmação.', media_type: null, template_name: null, state: 'UNKNOWN', sent_at: '2026-09-24T09:10:00Z', sent_by: null, appointment: null, appointment_reply: null, error_code: null },
        { id: 'message-2', direction: 'INBOUND', kind: 'IMAGE', body: 'Multimédia', media_type: 'image', template_name: null, state: 'RECEIVED', sent_at: '2026-09-24T09:08:00Z', sent_by: null, appointment: null, appointment_reply: null, error_code: null },
      ]
      : [{ id: 'message-1', direction: 'INBOUND', kind: 'TEXT', body: '<script>texto inerte</script>', media_type: null, template_name: null, state: 'RECEIVED', sent_at: '2026-09-24T09:06:00Z', sent_by: null, appointment: null, appointment_reply: null, error_code: null }],
  };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('MessageHistory', () => {
  it('renders the selected conversation history with safe provider-neutral message states', async () => {
    vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
      const page = new URL(request.url).searchParams.get('page') ?? '1';
      return new Response(JSON.stringify(historyPage(Number(page))), { status: 200, headers: { 'Content-Type': 'application/json' } });
    }));

    render(<MessageHistory conversation={conversation} />, { wrapper });

    expect(await screen.findByRole('heading', { name: 'Contacto de exemplo' })).toBeInTheDocument();
    expect(await screen.findByText('Resultado desconhecido')).toBeInTheDocument();
    expect(screen.getByText('Multimédia')).toBeInTheDocument();
    expect(screen.getByText('image')).toBeInTheDocument();
    expect(screen.queryByText('hidden')).not.toBeInTheDocument();
    expect(screen.getByText('10:10')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Página seguinte' }));
    expect(await screen.findByText('<script>texto inerte</script>')).toBeInTheDocument();
    expect(screen.queryByRole('script')).not.toBeInTheDocument();
  });

  it('shows an honest empty history state', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ count: 0, next: null, previous: null, results: [] }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })));

    render(<MessageHistory conversation={conversation} />, { wrapper });

    await waitFor(() => expect(screen.getByText('Ainda não existem mensagens nesta conversa.')).toBeInTheDocument());
  });

  it('keeps an unbroken contact display name in the selected-history header', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ count: 0, next: null, previous: null, results: [] }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })));
    const displayName = 'Contacto'.repeat(25);

    render(<MessageHistory conversation={{ ...conversation, display_name: displayName }} />, { wrapper });

    expect(await screen.findByRole('heading', { name: displayName })).toBeInTheDocument();
  });

  it('opens another selected conversation on its newest page after paging the first', async () => {
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      const page = url.searchParams.get('page') ?? '1';
      return new Response(JSON.stringify(historyPage(Number(page))), { status: 200, headers: { 'Content-Type': 'application/json' } });
    });
    vi.stubGlobal('fetch', fetch);
    const { rerender } = render(<MessageHistory conversation={conversation} />, { wrapper });

    await screen.findByText('Resultado desconhecido');
    fireEvent.click(screen.getByRole('button', { name: 'Página seguinte' }));
    await screen.findByText('<script>texto inerte</script>');

    rerender(<MessageHistory conversation={{ ...conversation, id: 'conversation-2', display_name: 'Segundo contacto' }} />);
    await screen.findByRole('heading', { name: 'Segundo contacto' });
    await waitFor(() => expect((fetch.mock.calls.at(-1)?.[0] as Request).url).toContain('/conversation-2/messages?page=1&page_size=20'));
  });
});
