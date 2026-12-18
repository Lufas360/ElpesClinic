import { act, cleanup, renderHook, waitFor } from '@testing-library/react';
import { notifyManager } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from './provider';
import { createQueryClient } from './queryClient';
import { queryKeys, useNotificationAttention, useRecheckNotificationFollowUp } from './queries';

const staffId = '00000000-0000-4000-8000-000000000101';
const otherId = '00000000-0000-4000-8000-000000000102';
const jobId = '00000000-0000-4000-8000-000000000103';
const page = { count: 0, team_count: 2, mine_count: 0, results: [], next: null, previous: null };
const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); notifyManager.setNotifyFunction((callback) => callback()); });

describe('notification attention client', () => {
  it('refreshes persisted attention counts after ten seconds', async () => {
    vi.useFakeTimers(); notifyManager.setNotifyFunction((callback) => act(callback));
    let count = 0;
    vi.stubGlobal('fetch', vi.fn(async () => response({ ...page, team_count: ++count })));
    const wrapper = ({ children }: { children: ReactNode }) => <ApiProvider>{children}</ApiProvider>;
    const { result } = renderHook(() => useNotificationAttention(staffId), { wrapper });
    await vi.waitFor(() => expect(result.current.data?.team_count).toBe(1));
    await act(async () => { vi.advanceTimersByTime(10_000); await Promise.resolve(); });
    await vi.waitFor(() => expect(result.current.data?.team_count).toBe(2));
  });
  it('does not fetch before the session identity is known', () => {
    const fetch = vi.fn<typeof globalThis.fetch>(); vi.stubGlobal('fetch', fetch);
    const wrapper = ({ children }: { children: ReactNode }) => <ApiProvider>{children}</ApiProvider>;
    const { result } = renderHook(() => useNotificationAttention(undefined), { wrapper });
    expect(result.current.fetchStatus).toBe('idle');
    expect(fetch).not.toHaveBeenCalled();
  });

  it('requests a typed page/scope without trusting a client owner parameter', async () => {
    const fetch = vi.fn<typeof globalThis.fetch>(async () => response(page)); vi.stubGlobal('fetch', fetch);
    const wrapper = ({ children }: { children: ReactNode }) => <ApiProvider>{children}</ApiProvider>;
    const { result } = renderHook(() => useNotificationAttention(staffId, 'MINE', 2), { wrapper });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    const request = fetch.mock.calls[0][0] as Request;
    const url = new URL(request.url);
    expect(url.pathname).toBe('/api/v1/messaging/attention');
    expect(Object.fromEntries(url.searchParams)).toEqual({ scope: 'MINE', page: '2', page_size: '10' });
    expect(request.credentials).toBe('same-origin');
    expect(result.current.data?.team_count).toBe(2);
  });

  it.each([401, 503])('surfaces HTTP %s without automatic retries', async (status) => {
    const fetch = vi.fn<typeof globalThis.fetch>(async () => response({ error: { code: 'unavailable', message: 'Indisponível.' } }, status)); vi.stubGlobal('fetch', fetch);
    const client = createQueryClient(); client.setDefaultOptions({ queries: { retry: 3, retryDelay: 0 } });
    const wrapper = ({ children }: { children: ReactNode }) => <ApiProvider client={client}>{children}</ApiProvider>;
    const { result } = renderHook(() => useNotificationAttention(staffId), { wrapper });
    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(fetch).toHaveBeenCalledOnce(); expect(result.current.data).toBeUndefined(); client.clear();
  });

  it('isolates cached personal data when staff, scope or page changes', async () => {
    let release: (() => void) | undefined;
    const fetch = vi.fn<typeof globalThis.fetch>(async () => {
      if (fetch.mock.calls.length > 1) await new Promise<void>((resolve) => { release = resolve; });
      return response(page);
    }); vi.stubGlobal('fetch', fetch);
    const client = createQueryClient();
    const wrapper = ({ children }: { children: ReactNode }) => <ApiProvider client={client}>{children}</ApiProvider>;
    const { result, rerender } = renderHook(({ user, scope, index }: { user: string; scope: 'TEAM' | 'MINE'; index: number }) => useNotificationAttention(user, scope, index), { initialProps: { user: staffId, scope: 'TEAM', index: 1 }, wrapper });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    rerender({ user: otherId, scope: 'MINE', index: 2 });
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    expect(result.current.data).toBeUndefined();
    await act(async () => release?.());
    await waitFor(() => expect(result.current.isSuccess).toBe(true)); client.clear();
  });

  it.each([200, 503])('rechecks once, refreshes every attention page and preserves cached rows for HTTP %s', async (status) => {
    const client = createQueryClient(); client.setDefaultOptions({ mutations: { retry: 3, retryDelay: 0 } });
    const keys = [queryKeys.notificationAttention(staffId, 'TEAM', 1), queryKeys.notificationAttention(staffId, 'MINE', 2), queryKeys.notificationAttention(otherId, 'TEAM', 1), queryKeys.followUps];
    for (const key of [...keys, queryKeys.me]) client.setQueryData(key, page);
    const fetch = vi.fn<typeof globalThis.fetch>(async () => response(status === 200 ? { id: jobId, task: 'fictional-task' } : { error: { code: 'unavailable', message: 'Indisponível.' } }, status)); vi.stubGlobal('fetch', fetch);
    const wrapper = ({ children }: { children: ReactNode }) => <ApiProvider client={client}>{children}</ApiProvider>;
    const { result } = renderHook(() => useRecheckNotificationFollowUp(), { wrapper });
    await act(async () => {
      const promise = result.current.mutateAsync(jobId);
      if (status === 200) await promise; else await expect(promise).rejects.toMatchObject({ status: 503 });
    });
    expect(fetch).toHaveBeenCalledOnce();
    const request = fetch.mock.calls[0][0] as Request;
    expect(new URL(request.url).pathname).toBe(`/api/v1/notification-jobs/${jobId}/follow-up`);
    expect(request.method).toBe('POST'); expect(await request.json()).toEqual({});
    for (const key of keys) { expect(client.getQueryState(key)?.isInvalidated).toBe(true); expect(client.getQueryData(key)).toEqual(page); }
    expect(client.getQueryState(queryKeys.me)?.isInvalidated).toBe(false); client.clear();
  });
});
