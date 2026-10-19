import { renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from './provider';
import { createQueryClient } from './queryClient';
import {
  queryKeys,
  useConversationMessages,
  useConversations,
  useUnreadConversations,
} from './queries';

function wrapper({ children }: { children: ReactNode }) {
  return <ApiProvider client={createQueryClient()}>{children}</ApiProvider>;
}

function respondWith(body: unknown) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })),
  );
}

function requestUrl() {
  return new URL((vi.mocked(globalThis.fetch).mock.calls[0][0] as Request).url);
}

afterEach(() => vi.unstubAllGlobals());

describe('messaging queries', () => {
  it('loads one provider-neutral inbox page with only the chosen filters', async () => {
    respondWith({ count: 1, next: null, previous: null, results: [] });

    const { result } = renderHook(
      () => useConversations({ provider: 'WHATSAPP', unreadOnly: true, page: 2, pageSize: 25 }),
      { wrapper },
    );

    await waitFor(() => expect(result.current.data?.count).toBe(1));

    expect(requestUrl().pathname).toBe('/api/v1/conversations');
    expect(Object.fromEntries(requestUrl().searchParams)).toEqual({
      provider: 'WHATSAPP', unread_only: 'true', page: '2', page_size: '25',
    });
    expect(queryKeys.conversations({ provider: 'WHATSAPP', unreadOnly: true, page: 2, pageSize: 25 }))
      .not.toEqual(queryKeys.conversations({ provider: 'INSTAGRAM', unreadOnly: true, page: 2, pageSize: 25 }));
  });

  it('loads paginated history for the selected conversation only', async () => {
    respondWith({ count: 3, next: 'http://test.local/api/v1/conversations/conversation-1/messages?page=3', previous: null, results: [] });

    const { result } = renderHook(
      () => useConversationMessages('conversation-1', { page: 2, pageSize: 2 }),
      { wrapper },
    );

    await waitFor(() => expect(result.current.data?.count).toBe(3));

    expect(requestUrl().pathname).toBe('/api/v1/conversations/conversation-1/messages');
    expect(Object.fromEntries(requestUrl().searchParams)).toEqual({ page: '2', page_size: '2' });
  });

  it('does not request history until a conversation is selected', async () => {
    const fetch = vi.fn();
    vi.stubGlobal('fetch', fetch);

    const { result } = renderHook(() => useConversationMessages(undefined), { wrapper });

    await waitFor(() => expect(result.current.fetchStatus).toBe('idle'));
    expect(fetch).not.toHaveBeenCalled();
  });

  it('loads the shared unread badge separately from the conversation page', async () => {
    respondWith({ conversations: 4 });

    const { result } = renderHook(() => useUnreadConversations(), { wrapper });

    await waitFor(() => expect(result.current.data?.conversations).toBe(4));
    expect(requestUrl().pathname).toBe('/api/v1/conversations/unread');
  });
});
