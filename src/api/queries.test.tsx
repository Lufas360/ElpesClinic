import { act, cleanup, renderHook, waitFor } from '@testing-library/react';
import { notifyManager } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from './provider';
import {
  queryKeys,
  useContactSearch,
  useConversationMessages,
  useConversations,
  useUnreadConversations,
} from './queries';

function wrapper({ children }: { children: ReactNode }) {
  return <ApiProvider>{children}</ApiProvider>;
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

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('messaging queries', () => {
  it('searches contacts through the existing paginated API without losing a literal phone plus sign', async () => {
    respondWith({ count: 21, results: [{ id: 'contact-21', display_name: 'Contacto fictício' }], next: null, previous: 'unused' });
    const query = '+1 (202) 555-0199';
    const { result } = renderHook(() => useContactSearch(query, 2), { wrapper });
    await waitFor(() => expect(result.current.data?.results[0]?.id).toBe('contact-21'));
    expect(requestUrl().pathname).toBe('/api/v1/contacts');
    expect(Object.fromEntries(requestUrl().searchParams)).toEqual({ q: query, page: '2', page_size: '20' });
  });

  it('supports an empty contact search and an honest empty result', async () => {
    respondWith({ count: 0, results: [], next: null, previous: null });
    const { result } = renderHook(() => useContactSearch(''), { wrapper });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.results).toEqual([]);
    expect(requestUrl().searchParams.get('q')).toBe('');
    expect(requestUrl().searchParams.get('page')).toBe('1');
  });

  it.each([401, 503])('surfaces contact lookup HTTP %s without automatic retries', async (status) => {
    const fetch = vi.fn(async () => new Response(JSON.stringify({ error: { code: 'lookup_unavailable', message: 'Indisponível.' } }), { status, headers: { 'Content-Type': 'application/json' } }));
    vi.stubGlobal('fetch', fetch);
    const { result } = renderHook(() => useContactSearch('Contacto'), { wrapper });
    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.data).toBeUndefined();
    expect(fetch).toHaveBeenCalledOnce();
  });

  it.each([{ query: 'Novo', page: 1 }, { query: 'Anterior', page: 2 }])('does not present an old page after changing search to $query/$page', async (target) => {
    let release: (() => void) | undefined;
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (url.searchParams.get('q') === 'Novo' || url.searchParams.get('page') === '2') await new Promise<void>((resolve) => { release = resolve; });
      return new Response(JSON.stringify({ count: 1, results: [{ id: `${url.searchParams.get('q')}-${url.searchParams.get('page')}` }], next: null, previous: null }), { status: 200, headers: { 'Content-Type': 'application/json' } });
    });
    vi.stubGlobal('fetch', fetch);
    const { result, rerender } = renderHook(({ query, page }) => useContactSearch(query, page), { initialProps: { query: 'Anterior', page: 1 }, wrapper });
    await waitFor(() => expect(result.current.data?.results[0]?.id).toBe('Anterior-1'));
    rerender(target);
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    expect(result.current.data).toBeUndefined();
    await act(async () => { release?.(); });
    await waitFor(() => expect(result.current.data?.results[0]?.id).toBe(`${target.query}-${target.page}`));
    expect(new URL((fetch.mock.calls[1][0] as Request).url).searchParams.get('page')).toBe(String(target.page));
  });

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

  it('refreshes the unread badge when a persisted inbound message changes the count', async () => {
    vi.useFakeTimers();
    notifyManager.setNotifyFunction((callback) => act(callback));
    const fetch = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ conversations: 1 }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ conversations: 2 }), { status: 200, headers: { 'Content-Type': 'application/json' } }));
    vi.stubGlobal('fetch', fetch);

    try {
      const { result } = renderHook(() => useUnreadConversations(), { wrapper });

      await vi.waitFor(() => expect(result.current.data?.conversations).toBe(1));
      await act(async () => {
        vi.advanceTimersByTime(10_000);
        await Promise.resolve();
      });
      await vi.waitFor(() => expect(result.current.data?.conversations).toBe(2));
    } finally {
      notifyManager.setNotifyFunction((callback) => callback());
    }
  });
});
