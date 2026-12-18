import { act, renderHook } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from './provider';
import { createQueryClient } from './queryClient';
import { queryKeys, useLinkIdentity, useUnlinkIdentity } from './queries';

const identityId = '00000000-0000-4000-8000-000000000101';
const contactId = '00000000-0000-4000-8000-000000000102';

afterEach(() => vi.unstubAllGlobals());

describe('identity link commands', () => {
  it.each(['link', 'unlink'] as const)('posts the observed identity version once for %s and refreshes messaging pages', async (action) => {
    const client = createQueryClient();
    const inboxKeys = [queryKeys.conversations(), queryKeys.conversations({ provider: 'INSTAGRAM', page: 2 })];
    const historyKeys = [queryKeys.conversationMessages('thread-1'), queryKeys.conversationMessages('thread-1', { page: 2 })];
    for (const key of [...inboxKeys, ...historyKeys, queryKeys.me]) client.setQueryData(key, { fictional: 'original' });
    const wrapper = ({ children }: { children: ReactNode }) => <ApiProvider client={client}>{children}</ApiProvider>;
    const updated = { id: identityId, version: 8, provider: 'WHATSAPP', display_handle: 'Perfil fictício', link_state: action === 'link' ? 'LINKED' : 'UNLINKED', contact: action === 'link' ? contactId : null, contact_name: action === 'link' ? 'Contacto fictício' : null, linked_at: action === 'link' ? '2026-09-24T09:00:00Z' : null };
    const fetch = vi.fn<typeof globalThis.fetch>(async () => new Response(JSON.stringify(updated), { status: 200, headers: { 'Content-Type': 'application/json' } }));
    vi.stubGlobal('fetch', fetch);
    const { result } = renderHook(() => ({ link: useLinkIdentity(), unlink: useUnlinkIdentity() }), { wrapper });
    let response: unknown;
    await act(async () => {
      response = action === 'link'
        ? await result.current.link.mutateAsync({ identityId, version: 7, contactId })
        : await result.current.unlink.mutateAsync({ identityId, version: 7 });
    });
    expect(response).toEqual(updated);
    expect(fetch).toHaveBeenCalledTimes(1);
    const request = fetch.mock.calls[0][0] as Request;
    expect(new URL(request.url).pathname).toBe(`/api/v1/channel-identities/${identityId}/${action}`);
    expect(request.method).toBe('POST');
    expect(request.credentials).toBe('same-origin');
    expect(await request.json()).toEqual(action === 'link' ? { contact: contactId, version: 7 } : { version: 7 });
    for (const key of [...inboxKeys, ...historyKeys]) {
      expect(client.getQueryState(key)?.isInvalidated).toBe(true);
      expect(client.getQueryData(key)).toEqual({ fictional: 'original' });
    }
    expect(client.getQueryState(queryKeys.me)?.isInvalidated).toBe(false);
    client.clear();
  });

  it.each(['link', 'unlink'] as const)('preserves a stale-version %s error without retrying or applying an optimistic link', async (action) => {
    const client = createQueryClient();
    client.setDefaultOptions({ mutations: { retry: 3, retryDelay: 0 } });
    const key = queryKeys.conversations({ provider: 'WHATSAPP', page: 3 });
    client.setQueryData(key, { fictional: 'unchanged' });
    const wrapper = ({ children }: { children: ReactNode }) => <ApiProvider client={client}>{children}</ApiProvider>;
    const fetch = vi.fn<typeof globalThis.fetch>(async () => new Response(JSON.stringify({ error: { code: 'conflict', message: 'Versão desatualizada.', details: {} } }), { status: 409, headers: { 'Content-Type': 'application/json' } }));
    vi.stubGlobal('fetch', fetch);
    const { result } = renderHook(() => ({ link: useLinkIdentity(), unlink: useUnlinkIdentity() }), { wrapper });
    await act(async () => {
      const command = action === 'link'
        ? result.current.link.mutateAsync({ identityId, version: 7, contactId })
        : result.current.unlink.mutateAsync({ identityId, version: 7 });
      await expect(command).rejects.toMatchObject({ status: 409, code: 'conflict' });
    });
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(client.getQueryData(key)).toEqual({ fictional: 'unchanged' });
    expect(client.getQueryState(key)?.isInvalidated).toBe(true);
    client.clear();
  });
});
