import { act, cleanup, renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { useReplyAttempts } from './useReplyAttempts';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
function wrapper({ children }: { children: ReactNode }) { return <ApiProvider>{children}</ApiProvider>; }

it('keeps parallel conversations independent and never substitutes another intent on retry', async () => {
  const pending = new Map<string, { resolve: (response: Response) => void; reject: (error: Error) => void }>();
  const writes: { path: string; body: unknown }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
    const path = new URL(request.url).pathname;
    writes.push({ path, body: await request.json() });
    if (writes.length <= 2) return new Promise<Response>((resolve, reject) => { pending.set(path, { resolve, reject }); });
    return new Response(JSON.stringify({ id: 'message-a', state: 'SENT' }), { status: 200 });
  }));
  const { result } = renderHook(() => useReplyAttempts(), { wrapper });
  const a = { conversationId: 'a', body: 'Resposta fictícia A', clientRequestKey: 'key-a' };
  const b = { conversationId: 'b', body: 'Resposta fictícia B', clientRequestKey: 'key-b' };
  let first!: Promise<void>, second!: Promise<void>;
  act(() => { first = result.current.send(a); second = result.current.send(b); void result.current.send(a); });
  await waitFor(() => expect(writes).toHaveLength(2));
  expect(result.current.attempts.a.status).toBe('PENDING');
  expect(result.current.attempts.b.status).toBe('PENDING');
  await act(async () => { pending.get('/api/v1/conversations/a/messages')!.reject(new TypeError('Resposta perdida')); await first; });
  expect(result.current.attempts.a.status).toBe('UNKNOWN');
  expect(result.current.attempts.b.status).toBe('PENDING');
  await act(async () => {
    await result.current.send({ ...a, body: 'Texto diferente' });
    await result.current.send({ ...a, clientRequestKey: 'different-key' });
  });
  expect(writes).toHaveLength(2);
  await act(async () => {
    pending.get('/api/v1/conversations/b/messages')!.resolve(new Response(JSON.stringify({ id: 'message-b', state: 'FAILED' }), { status: 200 }));
    await second;
  });
  expect(result.current.attempts.b).toBeUndefined();
  expect(result.current.outcomes.b).toMatchObject({ feedback: 'Falhou', body: b.body });
  expect(result.current.outcomes.b.clearDraftKey).toBeUndefined();
  await act(async () => { await result.current.send(a); });
  expect(writes[2]).toEqual(writes[0]);
  expect(result.current.attempts).toEqual({});
  expect(result.current.outcomes.a).toMatchObject({ feedback: 'Enviada', clearDraftKey: a.clientRequestKey });
});

it.each([400, 401, 403, 404, 409, 429])('keeps an unknown send frozen when confirmation gets HTTP %s', async (status) => {
  const writes: unknown[] = [];
  vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
    writes.push(await request.json());
    if (writes.length === 1) throw new TypeError('Resposta perdida');
    if (writes.length === 2) return new Response(JSON.stringify({ error: { code: 'refused', message: 'Pedido recusado.' } }), { status });
    return new Response(JSON.stringify({ id: 'existing-message', state: 'SENT' }), { status: 200 });
  }));
  const { result } = renderHook(() => useReplyAttempts(), { wrapper });
  const attempt = { conversationId: 'a', body: 'Resposta fictícia', clientRequestKey: 'stable-key' };
  await act(async () => { await result.current.send(attempt); });
  await act(async () => { await result.current.send(attempt); });
  expect(result.current.attempts.a).toMatchObject({ status: 'UNKNOWN', clientRequestKey: 'stable-key' });
  await act(async () => { await result.current.send({ ...attempt, clientRequestKey: 'new-key' }); });
  expect(writes).toHaveLength(2);
  await act(async () => { await result.current.send(attempt); });
  expect(writes[2]).toEqual(writes[0]);
  expect(result.current.attempts.a).toBeUndefined();
});
