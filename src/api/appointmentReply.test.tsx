import { act, cleanup, renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from './provider';
import { createQueryClient } from './queryClient';
import { queryKeys, useHandleAppointmentReply } from './queries';

const messageId = '00000000-0000-4000-8000-000000000101';
const appointmentId = '00000000-0000-4000-8000-000000000102';
const owner = '00000000-0000-4000-8000-000000000103';
const deadline = '2026-09-25T10:00:00Z';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

function setup() {
  const client = createQueryClient();
  client.setDefaultOptions({ mutations: { retry: 3, retryDelay: 0 } });
  const affected = [
    queryKeys.conversations(), queryKeys.conversations({ provider: 'INSTAGRAM', page: 2 }),
    queryKeys.conversationMessages('fictional-thread'),
    queryKeys.conversationMessages('fictional-thread', { page: 2 }), ['follow-ups', { owner }],
  ];
  for (const key of [...affected, queryKeys.me, queryKeys.agenda]) {
    client.setQueryData(key, { fictional: 'original' });
  }
  const wrapper = ({ children }: { children: ReactNode }) => <ApiProvider client={client}>{children}</ApiProvider>;
  const hook = renderHook(() => useHandleAppointmentReply(), { wrapper });
  return { client, affected, ...hook };
}

describe('staff appointment reply command', () => {
  it.each(['CONFIRMED', 'CHANGE_REQUEST', 'CANCEL_REQUEST'] as const)('posts explicit %s intent and refreshes affected pages', async (reply) => {
    const updated = { id: messageId, appointment: appointmentId, appointment_reply: reply, follow_up: reply === 'CONFIRMED' ? null : { task: 'fictional-task', state: 'OPEN' } };
    const fetch = vi.fn<typeof globalThis.fetch>(async () => new Response(JSON.stringify(updated), {
      status: 200, headers: { 'Content-Type': 'application/json' },
    }));
    vi.stubGlobal('fetch', fetch);
    const { client, affected, result } = setup();
    await act(async () => {
      const command = reply === 'CONFIRMED'
        ? { messageId, appointmentId, reply }
        : { messageId, appointmentId, reply, followUpOwner: owner, followUpDueAt: deadline };
      expect(await result.current.mutateAsync(command)).toEqual(updated);
    });
    expect(fetch).toHaveBeenCalledTimes(1);
    const request = fetch.mock.calls[0][0] as Request;
    expect(new URL(request.url).pathname).toBe(`/api/v1/messages/${messageId}/classify`);
    expect(request.method).toBe('POST');
    expect(request.credentials).toBe('same-origin');
    expect(await request.json()).toEqual(reply === 'CONFIRMED'
      ? { appointment: appointmentId, reply }
      : { appointment: appointmentId, reply, follow_up_owner: owner, follow_up_due_at: deadline });
    for (const key of affected) expect(client.getQueryState(key)?.isInvalidated).toBe(true);
    expect(client.getQueryState(queryKeys.me)?.isInvalidated).toBe(false);
    expect(client.getQueryState(queryKeys.agenda)?.isInvalidated).toBe(false);
    client.clear();
  });

  it.each([400, 403, 409, 500])('surfaces HTTP %s once without optimistic classification', async (status) => {
    const fetch = vi.fn<typeof globalThis.fetch>(async () => new Response(JSON.stringify({ error: {
      code: 'fictional_error', message: 'Falha fictícia.', details: {},
    } }), { status, headers: { 'Content-Type': 'application/json' } }));
    vi.stubGlobal('fetch', fetch);
    const { client, affected, result } = setup();
    await act(async () => {
      await expect(result.current.mutateAsync({ messageId, appointmentId, reply: 'CONFIRMED' })).rejects.toMatchObject({ status, code: 'fictional_error' });
    });
    expect(fetch).toHaveBeenCalledTimes(1);
    for (const key of affected) {
      expect(client.getQueryData(key)).toEqual({ fictional: 'original' });
      expect(client.getQueryState(key)?.isInvalidated).toBe(true);
    }
    client.clear();
  });

  it('does not retry or report success after losing the HTTP response', async () => {
    const fetch = vi.fn<typeof globalThis.fetch>(async () => { throw new TypeError('fictional network loss'); });
    vi.stubGlobal('fetch', fetch);
    const { client, result } = setup();
    await act(async () => {
      await expect(result.current.mutateAsync({ messageId, appointmentId, reply: 'CHANGE_REQUEST', followUpOwner: owner, followUpDueAt: deadline })).rejects.toThrow();
    });
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(result.current.isSuccess).toBe(false);
    client.clear();
  });

  it('keeps cached history unchanged while the server transaction is pending', async () => {
    let finish!: (response: Response) => void;
    const fetch = vi.fn<typeof globalThis.fetch>(() => new Promise<Response>((resolve) => { finish = resolve; }));
    vi.stubGlobal('fetch', fetch);
    const { client, affected, result } = setup();
    let command: Promise<unknown>;
    await act(async () => {
      command = result.current.mutateAsync({ messageId, appointmentId, reply: 'CONFIRMED' });
    });
    expect(fetch).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(result.current.isPending).toBe(true));
    for (const key of affected) expect(client.getQueryData(key)).toEqual({ fictional: 'original' });
    await act(async () => {
      finish(new Response(JSON.stringify({ id: messageId, appointment_reply: 'CONFIRMED', follow_up: null }), { status: 200, headers: { 'Content-Type': 'application/json' } }));
      await command;
    });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    client.clear();
  });
});
