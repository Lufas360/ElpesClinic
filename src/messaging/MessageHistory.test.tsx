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
  channel_identity: '00000000-0000-4000-8000-000000000321', identity_version: 1,
  id: 'conversation-1', provider: 'WHATSAPP', handle: 'hidden', display_name: 'Contacto de exemplo',
  contact: null, link_state: 'UNLINKED', state: 'OPEN', waiting_on: 'CLINIC', unread_count: 1,
  unread_revision: 2, assignment_version: 1, last_message_at: '2026-09-24T09:10:00Z', last_inbound_at: '2026-09-24T09:10:00Z',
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
  it.each([
    ['messenger_reply_window_expired', 'Janela de resposta do Messenger encerrada.'],
    ['messenger_message_permission_missing', 'Permissão de mensagens do Messenger indisponível.'],
    ['messenger_message_permission_revoked', 'Permissão de mensagens do Messenger revogada.'],
    ['messenger_page_required', 'É necessária uma Página do Facebook para usar o Messenger.'],
    ['messenger_recipient_initiation_required', 'É necessária uma mensagem inicial do contacto no Messenger.'],
    ['messenger_invalid_inbound_timestamp', 'Não foi possível validar a data da mensagem inicial do Messenger.'],
    ['messenger_unsupported_action', 'Este tipo de resposta não é suportado no Messenger.'],
    ['messenger_access_unavailable', 'Ligação de mensagens do Messenger indisponível.'],
    ['untrusted-provider-detail@example.invalid', 'Não foi possível enviar esta mensagem.'],
    ['__proto__', 'Não foi possível enviar esta mensagem.'],
    ['constructor', 'Não foi possível enviar esta mensagem.'],
    ['toString', 'Não foi possível enviar esta mensagem.'],
  ])('explains persisted Messenger failure %s without exposing raw metadata', async (errorCode, explanation) => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ count: 1, next: null, previous: null, results: [{ id: 'failed-messenger', direction: 'OUTBOUND', kind: 'TEXT', body: 'Resposta fictícia recusada.', state: 'FAILED', error_code: errorCode, sent_at: '2026-09-24T09:10:00Z' }] }), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    render(<MessageHistory conversation={{ ...conversation, provider: 'MESSENGER', unread_count: 0 }} />, { wrapper });
    expect(await screen.findByText(explanation)).toBeInTheDocument();
    expect(screen.getByText('Falhou')).toBeInTheDocument();
    expect(screen.queryByText(errorCode)).not.toBeInTheDocument();
  });

  it('states that Messenger history is local without claiming a complete Page import', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ count: 0, next: null, previous: null, results: [] }), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    render(<MessageHistory conversation={{ ...conversation, provider: 'MESSENGER', unread_count: 0 }} />, { wrapper });
    expect(await screen.findByText('Histórico local do Messenger. Mensagens anteriores à ligação podem não estar disponíveis.')).toBeInTheDocument();
  });

  it.each(['WHATSAPP', 'INSTAGRAM'] as const)('does not apply Messenger failure metadata to %s', async (provider) => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ count: 1, next: null, previous: null, results: [{ id: 'other-channel', direction: 'OUTBOUND', kind: 'TEXT', body: 'Resposta fictícia.', state: 'FAILED', error_code: 'messenger_reply_window_expired', sent_at: '2026-09-24T09:10:00Z' }] }), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    render(<MessageHistory conversation={{ ...conversation, provider, unread_count: 0 }} />, { wrapper });
    expect(await screen.findByText('Não foi possível enviar esta mensagem.')).toBeInTheDocument();
    expect(screen.queryByText('Janela de resposta do Messenger encerrada.')).not.toBeInTheDocument();
  });

  it.each([['INBOUND', 'FAILED'], ['OUTBOUND', 'SENT']])('does not label Messenger %s/%s as a failed send', async (direction, state) => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ count: 1, next: null, previous: null, results: [{ id: 'not-failed-send', direction, kind: 'TEXT', body: 'Texto fictício.', state, error_code: 'messenger_reply_window_expired', sent_at: '2026-09-24T09:10:00Z' }] }), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    render(<MessageHistory conversation={{ ...conversation, provider: 'MESSENGER', unread_count: 0 }} />, { wrapper });
    await screen.findByText('Texto fictício.');
    expect(screen.queryByText('Janela de resposta do Messenger encerrada.')).not.toBeInTheDocument();
    expect(screen.queryByText('Não foi possível enviar esta mensagem.')).not.toBeInTheDocument();
  });

  it.each([
    ['instagram_reply_window_expired', 'Janela de resposta do Instagram encerrada.'],
    ['instagram_message_permission_missing', 'Permissão de mensagens do Instagram indisponível.'],
    ['instagram_message_permission_revoked', 'Permissão de mensagens do Instagram revogada.'],
    ['instagram_professional_account_required', 'É necessária uma conta profissional do Instagram.'],
    ['instagram_recipient_initiation_required', 'É necessária uma mensagem inicial do contacto no Instagram.'],
    ['instagram_invalid_inbound_timestamp', 'Não foi possível validar a data da mensagem inicial do Instagram.'],
    ['instagram_unsupported_action', 'Este tipo de resposta não é suportado no Instagram.'],
    ['instagram_access_unavailable', 'Ligação de mensagens do Instagram indisponível.'],
    ['untrusted-provider-detail@example.invalid', 'Não foi possível enviar esta mensagem.'],
    ['__proto__', 'Não foi possível enviar esta mensagem.'],
    ['constructor', 'Não foi possível enviar esta mensagem.'],
    ['toString', 'Não foi possível enviar esta mensagem.'],
  ])('explains persisted Instagram failure %s without exposing raw provider details', async (errorCode, explanation) => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ count: 1, next: null, previous: null, results: [{ id: 'failed-instagram', direction: 'OUTBOUND', kind: 'TEXT', body: 'Resposta fictícia recusada.', state: 'FAILED', error_code: errorCode, sent_at: '2026-09-24T09:10:00Z' }] }), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    render(<MessageHistory conversation={{ ...conversation, provider: 'INSTAGRAM', unread_count: 0 }} />, { wrapper });
    expect(await screen.findByText(explanation)).toBeInTheDocument();
    expect(screen.getByText('Falhou')).toBeInTheDocument();
    expect(screen.queryByText(errorCode)).not.toBeInTheDocument();
  });

  it('states that Instagram history is local without claiming an older-history import', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ count: 0, next: null, previous: null, results: [] }), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    render(<MessageHistory conversation={{ ...conversation, provider: 'INSTAGRAM', unread_count: 0 }} />, { wrapper });
    expect(await screen.findByText('Histórico local do Instagram. Mensagens anteriores à ligação podem não estar disponíveis.')).toBeInTheDocument();
  });

  it('does not use another channel’s failure explanation from untrusted error metadata', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ count: 1, next: null, previous: null, results: [{ id: 'failed-whatsapp', direction: 'OUTBOUND', kind: 'TEXT', body: 'Resposta fictícia.', state: 'FAILED', error_code: 'instagram_reply_window_expired', sent_at: '2026-09-24T09:10:00Z' }] }), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    render(<MessageHistory conversation={{ ...conversation, unread_count: 0 }} />, { wrapper });
    expect(await screen.findByText('Não foi possível enviar esta mensagem.')).toBeInTheDocument();
    expect(screen.queryByText('Janela de resposta do Instagram encerrada.')).not.toBeInTheDocument();
  });

  it('does not present an inbound record as a failed send from its error metadata', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ count: 1, next: null, previous: null, results: [{ id: 'inbound-instagram', direction: 'INBOUND', kind: 'TEXT', body: 'Mensagem fictícia recebida.', state: 'RECEIVED', error_code: 'instagram_reply_window_expired', sent_at: '2026-09-24T09:10:00Z' }] }), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    render(<MessageHistory conversation={{ ...conversation, provider: 'INSTAGRAM', unread_count: 0 }} />, { wrapper });
    await screen.findByText('Mensagem fictícia recebida.');
    expect(screen.queryByText('Janela de resposta do Instagram encerrada.')).not.toBeInTheDocument();
  });

  it('offers explicit contact association only with a signed-in staff member', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(historyPage(1)), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    const onContactLink = vi.fn();
    const { rerender } = render(<MessageHistory conversation={{ ...conversation, unread_count: 0 }} onContactLink={onContactLink} />, { wrapper });
    await screen.findByText('Multimédia');
    expect(screen.queryByRole('button', { name: 'Associar contacto' })).not.toBeInTheDocument();
    rerender(<MessageHistory conversation={{ ...conversation, unread_count: 0 }} staffId="staff-1" onContactLink={onContactLink} />);
    expect(screen.getByRole('button', { name: 'Associar contacto' })).toBeEnabled();
    rerender(<MessageHistory conversation={{ ...conversation, unread_count: 0, contact: 'contact-1', link_state: 'LINKED' }} staffId="staff-1" onContactLink={onContactLink} />);
    expect(screen.getByRole('button', { name: 'Alterar associação' })).toBeEnabled();
  });

  it('offers unlink only for a signed-in staff member and an associated contact', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(historyPage(1)), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    const onContactUnlink = vi.fn();
    const linked = { ...conversation, unread_count: 0, contact: 'contact-1', link_state: 'LINKED' } as const;
    const { rerender } = render(<MessageHistory conversation={linked} onContactUnlink={onContactUnlink} />, { wrapper });
    await screen.findByText('Multimédia');
    expect(screen.queryByRole('button', { name: 'Remover associação' })).not.toBeInTheDocument();
    rerender(<MessageHistory conversation={linked} staffId="staff-1" onContactUnlink={onContactUnlink} />);
    fireEvent.click(screen.getByRole('button', { name: 'Remover associação' }));
    expect(onContactUnlink).toHaveBeenCalledWith({ identityId: conversation.channel_identity, version: 1, displayName: conversation.display_name }, expect.any(HTMLButtonElement));
    rerender(<MessageHistory conversation={{ ...conversation, unread_count: 0 }} staffId="staff-1" onContactUnlink={onContactUnlink} />);
    expect(screen.queryByRole('button', { name: 'Remover associação' })).not.toBeInTheDocument();
  });

  it('forwards the observed message/contact context to the stable dialog owner', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(historyPage(1)), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    const onHandleReply = vi.fn();
    render(<MessageHistory conversation={{ ...conversation, unread_count: 0, contact: 'contact-1', link_state: 'LINKED' }} staffId="staff-1" onHandleReply={onHandleReply} />, { wrapper });
    const trigger = await screen.findByRole('button', { name: 'Tratar resposta à marcação' });
    fireEvent.click(trigger);
    expect(onHandleReply).toHaveBeenCalledWith({ messageId: 'message-2', contactId: 'contact-1', staffId: 'staff-1', receivedAt: '2026-09-24T09:08:00Z' }, trigger);
  });

  it('only offers appointment handling for received messages with a known contact and staff member', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(historyPage(1)), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    const onHandleReply = vi.fn();
    const { rerender } = render(<MessageHistory conversation={{ ...conversation, unread_count: 0 }} staffId="staff-1" onHandleReply={onHandleReply} />, { wrapper });
    await screen.findByText('Multimédia');
    expect(screen.queryByRole('button', { name: 'Tratar resposta à marcação' })).not.toBeInTheDocument();
    rerender(<MessageHistory conversation={{ ...conversation, unread_count: 0, contact: 'contact-1', link_state: 'LINKED' }} staffId="staff-1" onHandleReply={onHandleReply} />);
    expect(await screen.findAllByRole('button', { name: 'Tratar resposta à marcação' })).toHaveLength(1);
    rerender(<MessageHistory conversation={{ ...conversation, unread_count: 0, contact: 'contact-1', link_state: 'LINKED' }} onHandleReply={onHandleReply} />);
    expect(screen.queryByRole('button', { name: 'Tratar resposta à marcação' })).not.toBeInTheDocument();
  });

  it.each([['OPEN', 'Tarefa aberta'], ['DONE', 'Tarefa concluída'], ['CANCELLED', 'Tarefa cancelada']] as const)('shows persisted task %s without hiding the corrected classification', async (state, label) => {
    const message = { id: 'source', direction: 'INBOUND', kind: 'TEXT', body: 'Pedido fictício.', state: 'RECEIVED', sent_at: '2026-09-24T09:10:00Z', appointment: 'private-id', appointment_reply: 'CONFIRMED', follow_up: { task: 'hidden-task-id', owner: 'staff-1', state, due_at: '2026-09-25T10:00:00Z', appointment: 'private-id', reason: 'CHANGE_REQUEST' } };
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ count: 1, results: [message], next: null, previous: null }), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    render(<MessageHistory conversation={{ ...conversation, unread_count: 0 }} staffId="staff-1" />, { wrapper });
    expect(await screen.findByText('Resposta à marcação: Confirmou a marcação')).toBeInTheDocument();
    expect(screen.getByText(label)).toBeInTheDocument();
    expect(screen.getByText('Origem da tarefa: Pediu alteração')).toBeInTheDocument();
    expect(screen.getByText(/25\/09\/2026.*11:00/)).toBeInTheDocument();
    expect(screen.getByText('Responsável: atribuída a si')).toBeInTheDocument();
    expect(screen.queryByText('hidden-task-id')).not.toBeInTheDocument();
    expect(screen.queryByText('private-id')).not.toBeInTheDocument();
  });

  it('shows an honest missing-task state for a legacy request', async () => {
    const message = { id: 'source', direction: 'INBOUND', kind: 'TEXT', body: 'Pedido fictício.', state: 'RECEIVED', sent_at: '2026-09-24T09:10:00Z', appointment_reply: 'CANCEL_REQUEST', follow_up: null };
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ count: 1, results: [message], next: null, previous: null }), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    render(<MessageHistory conversation={{ ...conversation, unread_count: 0 }} />, { wrapper });
    expect(await screen.findByText('Pedido registado sem tarefa. Necessita de seguimento.')).toBeInTheDocument();
    expect(screen.queryByText('Tarefa aberta')).not.toBeInTheDocument();
  });

  it.each([
    [undefined, 'Responsável atribuído'],
    ['staff-2', 'Responsável: outro membro da equipa'],
  ])('does not present a different task owner as the signed-in member (%s)', async (staffId, label) => {
    const message = { id: 'source', direction: 'OUTBOUND', kind: 'TEXT', body: 'Envio fictício.', state: 'FAILED', sent_at: '2026-09-24T09:10:00Z', appointment_reply: null, follow_up: { task: 'hidden-task-id', owner: 'staff-1', state: 'OPEN', due_at: '2026-09-25T10:00:00Z', appointment: 'private-id', reason: 'DELIVERY_FAILURE' } };
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ count: 1, results: [message], next: null, previous: null }), { status: 200, headers: { 'Content-Type': 'application/json' } })));
    render(<MessageHistory conversation={{ ...conversation, unread_count: 0 }} staffId={staffId} />, { wrapper });
    expect(await screen.findByText('Origem da tarefa: Falha de entrega')).toBeInTheDocument();
    expect(screen.getByText(label)).toBeInTheDocument();
    expect(screen.queryByText('Responsável: atribuída a si')).not.toBeInTheDocument();
    expect(screen.queryByText(/Resposta à marcação:/)).not.toBeInTheDocument();
  });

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
    expect(screen.queryByRole('group', { name: 'Seguimento da mensagem' })).not.toBeInTheDocument();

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
