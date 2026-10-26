import { fireEvent, render, screen, waitFor } from '@testing-library/react';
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
    vi.fn(async (request: Request) => new Response(JSON.stringify(
      new URL(request.url).pathname.endsWith('/messages')
        ? { count: 0, next: null, previous: null, results: [] }
        : body,
    ), { status: 200, headers: { 'Content-Type': 'application/json' } })),
  );
}

afterEach(() => vi.unstubAllGlobals());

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
    expect(screen.getByText('Instagram')).toBeInTheDocument();
    expect(screen.getByText('Ligado')).toBeInTheDocument();
    expect(screen.getByText('Atribuída')).toBeInTheDocument();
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
    respondWith({ count: 0, next: null, previous: null, results: [] });

    render(<ConversationList />, { wrapper });

    await waitFor(() => expect(screen.getByText('Não existem conversas abertas.')).toBeInTheDocument());
  });
});
