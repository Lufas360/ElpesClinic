import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { ConversationList } from './ConversationList';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it.each(['pending', 'lost-before', 'lost-after', 'unknown-result'].flatMap((outcome) => [{ outcome, empty: false }, { outcome, empty: true }]))(
  'retains an outbound $outcome attempt through sidebar replacement (empty=$empty)', async ({ outcome, empty }) => {
    const row = (id: string) => ({ id, channel_identity: `identity-${id}`, identity_version: 1, provider: 'WHATSAPP', display_name: `Conversa fictícia ${id}`, contact: null, link_state: 'UNLINKED', state: 'OPEN', waiting_on: 'NONE', unread_count: 0, unread_revision: 0, assignment_version: 1, assigned_to: 'staff-1', last_message: null, last_message_at: null });
    let rows = [row('a')], release: (() => void) | undefined, firstReturned = false;
    const writes: { path: string; body: unknown }[] = [];
    const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });
    vi.stubGlobal('crypto', { randomUUID: () => 'immutable-request-key' });
    vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname;
      if (request.method === 'POST' && path.endsWith('/messages')) {
        writes.push({ path, body: await request.json() });
        if (writes.length === 1) {
          if (outcome === 'pending' || outcome === 'lost-after') await new Promise<void>((resolve) => { release = resolve; });
          firstReturned = true;
          if (outcome.startsWith('lost')) throw new TypeError('Resposta perdida');
        }
        return json({ id: 'outbound-a', state: outcome === 'unknown-result' && writes.length === 1 ? 'UNKNOWN' : 'SENT' });
      }
      return json(path.endsWith('/me') ? { id: 'staff-1', role: 'STAFF' }
        : path.endsWith('/messages') ? { count: 0, previous: null, next: null, results: [] }
        : { count: rows.length, previous: null, next: null, results: rows });
    }));
    const client = createQueryClient();
    render(<ApiProvider client={client}><ConversationList /></ApiProvider>);
    const text = 'Resposta fictícia original.';
    fireEvent.change(await screen.findByRole('textbox', { name: 'Resposta' }), { target: { value: text } });
    await waitFor(() => expect(screen.getByRole('button', { name: 'Enviar resposta' })).toBeEnabled());
    fireEvent.click(screen.getByRole('button', { name: 'Enviar resposta' }));
    await waitFor(() => expect(writes).toHaveLength(1));
    if (outcome === 'lost-before') await screen.findByText(/Não foi possível confirmar o envio/);
    if (outcome === 'unknown-result') await screen.findByText('Resultado desconhecido');
    rows = empty ? [] : [row('b')];
    await act(async () => { client.setQueriesData({ queryKey: ['conversations'] }, { count: rows.length, previous: null, next: null, results: rows }); });
    await screen.findByRole('heading', { name: empty ? 'Sem conversa selecionada' : 'Conversa fictícia b' });
    if (outcome === 'lost-after') {
      release?.(); await waitFor(() => expect(firstReturned).toBe(true));
    }
    rows = [row('a')];
    await act(async () => { client.setQueriesData({ queryKey: ['conversations'] }, { count: 1, previous: null, next: null, results: rows }); });
    await screen.findByRole('heading', { name: 'Conversa fictícia a' });
    const field = await screen.findByRole('textbox', { name: 'Resposta' });
    expect(field).toBeDisabled(); expect(field).toHaveValue(text);
    expect(writes).toHaveLength(1);
    if (outcome === 'pending') {
      expect(screen.getByRole('button', { name: 'A confirmar…' })).toBeDisabled(); release?.();
    } else {
      const retry = await screen.findByRole('button', { name: 'Tentar confirmar envio' });
      await waitFor(() => expect(retry).toBeEnabled()); fireEvent.click(retry);
    }
    await screen.findByText('Enviada');
    await waitFor(() => expect(field).toHaveValue(''));
    expect(writes[0]).toEqual({ path: '/api/v1/conversations/a/messages', body: { body: text, client_request_key: 'immutable-request-key' } });
    if (outcome !== 'pending') { expect(writes).toHaveLength(2); expect(writes[1]).toEqual(writes[0]); }
  },
);
