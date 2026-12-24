import { useState } from 'react';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import {
  classifyMessageReply,
  getUnreadCount,
  linkChannelIdentity,
  listConversationMessages,
  listConversations,
  markConversationRead,
  sendConversationMessage,
  unlinkChannelIdentity,
  UNREAD_POLL_MS,
  useClassifyReply,
  useConversationMessages,
  useConversations,
  useIdentitiesToReview,
  useLinkIdentity,
  useMarkConversationRead,
  useSendMessage,
  useUnlinkIdentity,
  useUnreadCount,
} from './messaging';
import { ApiProvider } from './provider';
import { createQueryClient } from './queryClient';

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

async function captureRequest(input: RequestInfo | URL) {
  const req = input as Request;
  const text = req.method !== 'GET' ? await req.clone().text() : '';
  return {
    method: req.method,
    url: req.url,
    body: text ? (JSON.parse(text) as Record<string, unknown>) : null,
  };
}

describe('messaging API client', () => {
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it('lists conversations with provider and unread filters', async () => {
    const requestedUrls: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        requestedUrls.push((input as Request).url);
        return jsonResponse({
          results: [
            {
              id: '00000000-0000-4000-8000-000000000010',
              provider: 'WHATSAPP',
              handle: '+351910000001',
              display_name: 'Mariana Costa',
              contact: null,
              contact_name: null,
              link_state: 'UNLINKED',
              state: 'OPEN',
              waiting_on: 'CLINIC',
              unread_count: 2,
              last_message_at: '2026-09-24T10:00:00Z',
              last_inbound_at: '2026-09-24T10:00:00Z',
              assigned_to: null,
              last_message: { preview: 'Bom dia', direction: 'INBOUND', state: 'RECEIVED' },
            },
          ],
          next: null,
          previous: null,
        });
      }),
    );

    const page = await listConversations({ provider: 'WHATSAPP', unread_only: true });
    expect(page.results).toHaveLength(1);
    expect(requestedUrls[0]).toContain('/api/v1/conversations?');
    expect(requestedUrls[0]).toContain('provider=WHATSAPP');
    expect(requestedUrls[0]).toContain('unread_only=true');
  });

  it('fetches unread count and conversation messages', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ conversations: 4 }))
      .mockResolvedValueOnce(
        jsonResponse({
          results: [
            {
              id: '00000000-0000-4000-8000-000000000020',
              direction: 'INBOUND',
              kind: 'TEXT',
              body: 'Olá',
              media_type: null,
              template_name: null,
              state: 'RECEIVED',
              sent_at: '2026-09-24T10:00:00Z',
              sent_by: null,
              appointment: null,
              appointment_reply: null,
              error_code: null,
            },
          ],
          next: null,
          previous: null,
        }),
      );
    vi.stubGlobal('fetch', fetchMock);

    expect(await getUnreadCount()).toEqual({ conversations: 4 });
    const msgs = await listConversationMessages('00000000-0000-4000-8000-000000000010');
    expect(msgs.results[0].body).toBe('Olá');
  });

  it('sends exact POST payloads with client_request_key and surfaces domain errors', async () => {
    const convId = '00000000-0000-4000-8000-000000000010';
    const key = '00000000-0000-4000-8000-000000000099';
    const captured: Array<{ method: string; url: string; body: Record<string, unknown> | null }> =
      [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        captured.push(await captureRequest(input));
        if (captured.length === 1) {
          return jsonResponse(
            {
              id: '00000000-0000-4000-8000-000000000021',
              direction: 'OUTBOUND',
              kind: 'TEXT',
              body: 'Confirmado!',
              media_type: null,
              template_name: null,
              state: 'SENT',
              sent_at: '2026-09-24T10:05:00Z',
              sent_by: '00000000-0000-4000-8000-000000000001',
              appointment: null,
              appointment_reply: null,
              error_code: null,
            },
            201,
          );
        }
        return jsonResponse(
          {
            error: {
              code: 'template_required',
              message: 'Passaram 24 horas.',
              details: {},
            },
          },
          400,
        );
      }),
    );

    const sent = await sendConversationMessage(convId, {
      body: 'Confirmado!',
      client_request_key: key,
    });
    expect(sent.state).toBe('SENT');
    expect(captured[0]).toEqual({
      method: 'POST',
      url: expect.stringContaining(`/api/v1/conversations/${convId}/messages`),
      body: { body: 'Confirmado!', client_request_key: key },
    });

    await expect(
      sendConversationMessage(convId, { body: 'Tarde', client_request_key: key }),
    ).rejects.toMatchObject({
      status: 400,
      code: 'template_required',
    });
  });

  it('verifies POST paths and bodies for mark-read, link, unlink, and classify', async () => {
    const captured: Array<{ method: string; url: string; body: Record<string, unknown> | null }> =
      [];
    const responses = [
      jsonResponse({ id: 'conv-1', unread_count: 0 }),
      jsonResponse({ id: 'id-1', link_state: 'LINKED', version: 2 }),
      jsonResponse({ id: 'id-1', link_state: 'UNLINKED', version: 3 }),
      jsonResponse({ id: 'msg-1', appointment: 'appt-1', appointment_reply: 'CONFIRMED' }),
    ];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        captured.push(await captureRequest(input));
        return responses.shift()!;
      }),
    );

    expect((await markConversationRead('conv-1', { unread_revision: 7 })).unread_count).toBe(0);
    expect((await linkChannelIdentity('id-1', { contact: 'c-1', version: 1 })).link_state).toBe(
      'LINKED',
    );
    expect((await unlinkChannelIdentity('id-1', { version: 2 })).link_state).toBe('UNLINKED');
    expect(
      (await classifyMessageReply('msg-1', { appointment: 'appt-1', reply: 'CONFIRMED' }))
        .appointment_reply,
    ).toBe('CONFIRMED');

    expect(captured).toEqual([
      { method: 'POST', url: expect.stringContaining('/api/v1/conversations/conv-1/read'), body: { unread_revision: 7 } },
      {
        method: 'POST',
        url: expect.stringContaining('/api/v1/channel-identities/id-1/link'),
        body: { contact: 'c-1', version: 1 },
      },
      {
        method: 'POST',
        url: expect.stringContaining('/api/v1/channel-identities/id-1/unlink'),
        body: { version: 2 },
      },
      {
        method: 'POST',
        url: expect.stringContaining('/api/v1/messages/msg-1/classify'),
        body: { appointment: 'appt-1', reply: 'CONFIRMED' },
      },
    ]);
  });

  it('hides the unread badge on error or zero, refreshes on poll, and invalidates on mark-read hook', async () => {
    let unreadStatus = 503;
    let unreadTotal = 0;
    const seenUrls: string[] = [];

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const req = input as Request;
        seenUrls.push(`${req.method} ${req.url}`);
        if (req.url.includes('/api/v1/conversations/unread')) {
          if (unreadStatus !== 200) {
            return jsonResponse(
              { error: { code: 'unavailable', message: 'Indisponível', details: {} } },
              unreadStatus,
            );
          }
          return jsonResponse({ conversations: unreadTotal });
        }
        if (req.url.includes('/api/v1/conversations/conv-1/read')) {
          unreadTotal = 0;
          return jsonResponse({ id: 'conv-1', unread_count: 0 });
        }
        if (req.url.includes('/api/v1/channel-identities/review')) {
          return jsonResponse({ results: [{ id: 'id-1', link_state: 'NEEDS_REVIEW', version: 1 }], next: null, previous: null });
        }
        if (req.url.includes('/api/v1/me')) {
          return jsonResponse({
            id: '00000000-0000-4000-8000-000000000001',
            username: 'rececao',
            display_name: 'Equipa Receção',
            role: 'STAFF',
          });
        }
        return jsonResponse({ error: { code: 'not_found', message: 'Não encontrado.', details: {} } }, 404);
      }),
    );

    // 1. Error state (503): wait for error to settle and verify no fabricated '07' badge is shown.
    const errorClient = createQueryClient();
    render(
      <ApiProvider client={errorClient}>
        <App />
      </ApiProvider>,
    );
    await waitFor(() => {
      expect(errorClient.getQueryState(['conversations', 'unread'])?.status).toBe('error');
      const links = screen.getAllByRole('link', { name: /Mensagens/ });
      expect(links[0].querySelector('.nav-count')).toBeNull();
    });
    cleanup();

    // 2. Live polling updates mounted badge without remounting, and mark-read hook clears it.
    vi.useFakeTimers({ shouldAdvanceTime: true });
    unreadStatus = 200;
    unreadTotal = 0;

    function HookHarness() {
      const markRead = useMarkConversationRead();
      const review = useIdentitiesToReview({ page: 2 });
      const send = useSendMessage('conv-1');
      const link = useLinkIdentity();
      const unlink = useUnlinkIdentity();
      const classify = useClassifyReply();
      return (
        <div>
          <span data-testid="review-count">{review.data?.results.length ?? 0}</span>
          <button type="button" onClick={() => markRead.mutate({ conversationId: 'conv-1', unreadRevision: 7 })}>
            Marcar lida
          </button>
          <span data-testid="hooks-ready">
            {Number(Boolean(send && link && unlink && classify))}
          </span>
        </div>
      );
    }

    render(
      <ApiProvider client={createQueryClient()}>
        <App />
        <HookHarness />
      </ApiProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId('review-count')).toHaveTextContent('1');
      expect(seenUrls.some((u) => u.includes('/api/v1/channel-identities/review?page=2'))).toBe(
        true,
      );
      expect(screen.getAllByRole('link', { name: /Mensagens/ })[0].querySelector('.nav-count')).toBeNull();
    });

    // Server receives an inbound message; next poll updates badge to 03 without remounting.
    unreadTotal = 3;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(UNREAD_POLL_MS + 50);
    });
    await waitFor(() => {
      expect(screen.getAllByRole('link', { name: /Mensagens/ })[0]).toHaveTextContent('03');
    });

    // Clicking mark-read invokes the hook mutation and invalidates the unread badge back to hidden.
    fireEvent.click(screen.getByRole('button', { name: 'Marcar lida' }));
    await waitFor(() => {
      expect(screen.getAllByRole('link', { name: /Mensagens/ })[0].querySelector('.nav-count')).toBeNull();
    });

    // If a subsequent poll fails after showing a positive count, the stale badge disappears.
    unreadTotal = 2;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(UNREAD_POLL_MS + 50);
    });
    await waitFor(() => {
      expect(screen.getAllByRole('link', { name: /Mensagens/ })[0]).toHaveTextContent('02');
    });
    unreadStatus = 401;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(UNREAD_POLL_MS + 50);
    });
    await waitFor(() => {
      expect(screen.getAllByRole('link', { name: /Mensagens/ })[0].querySelector('.nav-count')).toBeNull();
    });
  });

  it('exercises query and mutation hooks without blocking mutation completion on stalled refresh', async () => {
    const calls: string[] = [];
    const releaseRef: { current: (() => void) | null } = { current: null };
    let failNextLink = false;

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const req = input as Request;
        calls.push(`${req.method} ${req.url}`);
        if (req.url.includes('/api/v1/conversations/unread')) {
          if (calls.filter((c) => c.includes('/conversations/unread')).length > 1) {
            await new Promise<void>((resolve) => {
              releaseRef.current = resolve;
            });
          }
          return jsonResponse({ conversations: 1 });
        }
        if (req.url.includes('/api/v1/conversations/conv-1/messages') && req.method === 'POST') {
          return jsonResponse({ id: 'msg-sent-1', state: 'SENT', body: 'Olá' }, 201);
        }
        if (req.url.includes('/api/v1/conversations/conv-1/messages') && req.method === 'GET') {
          return jsonResponse({ results: [{ id: 'msg-1', body: 'Bom dia' }], next: null, previous: null });
        }
        if (req.url.includes('/api/v1/conversations?') || req.url.endsWith('/api/v1/conversations')) {
          return jsonResponse({ results: [{ id: 'conv-1', unread_count: 1 }], next: null, previous: null });
        }
        if (req.url.includes('/api/v1/channel-identities/id-1/link')) {
          if (failNextLink) {
            failNextLink = false;
            return jsonResponse({ error: { code: 'conflict', message: 'Conflito', details: {} } }, 409);
          }
          return jsonResponse({ id: 'id-1', link_state: 'LINKED', version: 2 });
        }
        if (req.url.includes('/api/v1/channel-identities/id-1/unlink')) {
          return jsonResponse({ id: 'id-1', link_state: 'UNLINKED', version: 3 });
        }
        if (req.url.includes('/api/v1/messages/msg-1/classify')) {
          return jsonResponse({ id: 'msg-1', appointment_reply: 'CONFIRMED' });
        }
        return jsonResponse({ ok: true });
      }),
    );

    function FullHooksHarness() {
      const [selectedId, setSelectedId] = useState<string | null>(null);
      const unread = useUnreadCount(false);
      const conversations = useConversations({ provider: 'WHATSAPP' });
      const thread = useConversationMessages(selectedId);
      const send = useSendMessage('conv-1');
      const link = useLinkIdentity();
      const unlink = useUnlinkIdentity();
      const classify = useClassifyReply();

      return (
        <div>
          <span data-testid="unread">{unread.data?.conversations ?? -1}</span>
          <span data-testid="conv-count">{conversations.data?.results.length ?? 0}</span>
          <span data-testid="thread-count">{thread.data?.results.length ?? 0}</span>
          <span data-testid="send-status">{send.isSuccess ? send.data.state : send.status}</span>
          <span data-testid="link-status">{link.status}</span>
          <span data-testid="unlink-status">{unlink.status}</span>
          <span data-testid="classify-status">{classify.status}</span>
          <button type="button" onClick={() => setSelectedId('conv-1')}>
            Select conv
          </button>
          <button
            type="button"
            onClick={() => send.mutate({ body: 'Olá', client_request_key: '11111111-1111-4111-8111-111111111111' })}
          >
            Send
          </button>
          <button
            type="button"
            onClick={() => link.mutate({ identityId: 'id-1', payload: { contact: 'c-1', version: 1 } })}
          >
            Link
          </button>
          <button
            type="button"
            onClick={() => unlink.mutate({ identityId: 'id-1', payload: { version: 2 } })}
          >
            Unlink
          </button>
          <button
            type="button"
            onClick={() =>
              classify.mutate({
                messageId: 'msg-1',
                payload: { appointment: 'a-1', reply: 'CONFIRMED' },
              })
            }
          >
            Classify
          </button>
        </div>
      );
    }

    render(
      <ApiProvider client={createQueryClient()}>
        <FullHooksHarness />
      </ApiProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId('conv-count')).toHaveTextContent('1');
      expect(screen.getByTestId('unread')).toHaveTextContent('1');
    });
    // Null conversationId keeps useConversationMessages disabled (no thread request for any ID).
    expect(calls.some((c) => /\/api\/v1\/conversations\/[^?]*\/messages/.test(c))).toBe(false);

    fireEvent.click(screen.getByRole('button', { name: 'Select conv' }));
    await waitFor(() => {
      expect(screen.getByTestId('thread-count')).toHaveTextContent('1');
    });

    // Send resolves immediately even while background unread refresh is held open.
    fireEvent.click(screen.getByRole('button', { name: 'Send' }));
    await waitFor(() => {
      expect(screen.getByTestId('send-status')).toHaveTextContent('SENT');
    });
    expect(releaseRef.current).not.toBeNull();
    releaseRef.current?.();

    // Error rejection path on link, then success on link, unlink, classify.
    failNextLink = true;
    fireEvent.click(screen.getByRole('button', { name: 'Link' }));
    await waitFor(() => {
      expect(screen.getByTestId('link-status')).toHaveTextContent('error');
    });

    fireEvent.click(screen.getByRole('button', { name: 'Link' }));
    await waitFor(() => {
      expect(screen.getByTestId('link-status')).toHaveTextContent('success');
    });

    fireEvent.click(screen.getByRole('button', { name: 'Unlink' }));
    await waitFor(() => {
      expect(screen.getByTestId('unlink-status')).toHaveTextContent('success');
    });

    fireEvent.click(screen.getByRole('button', { name: 'Classify' }));
    await waitFor(() => {
      expect(screen.getByTestId('classify-status')).toHaveTextContent('success');
    });

    expect(calls.some((c) => c.startsWith('POST ') && c.includes('/channel-identities/id-1/unlink'))).toBe(true);
    expect(calls.some((c) => c.startsWith('POST ') && c.includes('/messages/msg-1/classify'))).toBe(true);
  });
});
