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
  contact: null, link_state: 'UNLINKED', state: 'OPEN', waiting_on: 'CLINIC', unread_count: 2,
  unread_revision: 7, assignment_version: 1, last_message_at: '2026-09-24T09:10:00Z', last_inbound_at: '2026-09-24T09:10:00Z',
  assigned_to: null, last_message: null,
} as const;

function page() {
  return {
    count: 1, next: null, previous: null,
    results: [{ id: 'message-1', direction: 'INBOUND', kind: 'TEXT', body: 'Mensagem fictícia.', media_type: null, template_name: null, state: 'RECEIVED', sent_at: '2026-09-24T09:10:00Z', sent_by: null, appointment: null, appointment_reply: null, error_code: null }],
  };
}

function response(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('safe reply and read interactions', () => {
  it('marks the observed unread revision after loading the selected history', async () => {
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (request.method === 'POST' && url.pathname.endsWith('/read')) return response({ ...conversation, unread_count: 0, unread_revision: 7 });
      return response(page());
    });
    vi.stubGlobal('fetch', fetch);

    render(<MessageHistory conversation={conversation} />, { wrapper });

    await screen.findByText('Mensagem fictícia.');
    await waitFor(() => expect(fetch.mock.calls.some(([request]) => request instanceof Request && request.method === 'POST' && new URL(request.url).pathname.endsWith('/read'))).toBe(true));
    const readRequest = fetch.mock.calls.find(([request]) => request instanceof Request && request.method === 'POST' && new URL(request.url).pathname.endsWith('/read'))?.[0] as Request;
    expect(await readRequest.json()).toEqual({ unread_revision: 7 });
  });

  it('sends one idempotent reply and keeps text when the provider result is unknown', async () => {
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (request.method === 'POST' && url.pathname.endsWith('/messages')) {
        return response({ id: 'message-2', direction: 'OUTBOUND', kind: 'TEXT', body: 'Resposta fictícia.', media_type: null, template_name: null, state: 'UNKNOWN', sent_at: '2026-09-24T09:12:00Z', sent_by: 'staff-1', appointment: null, appointment_reply: null, error_code: 'provider_unavailable' }, 201);
      }
      return response({ count: 0, next: null, previous: null, results: [] });
    });
    vi.stubGlobal('fetch', fetch);
    vi.stubGlobal('crypto', { randomUUID: vi.fn(() => 'request-key-1') });

    render(<MessageHistory conversation={{ ...conversation, unread_count: 0, assigned_to: 'staff-1' }} staffId="staff-1" />, { wrapper });
    const text = 'Resposta segura de demonstração.';
    fireEvent.change(await screen.findByRole('textbox', { name: 'Resposta' }), { target: { value: text } });
    expect(screen.queryByText(/nenhuma mensagem real será enviada/i)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Enviar resposta' }));

    await screen.findByText('Resultado desconhecido');
    const sendRequest = fetch.mock.calls.find(([request]) => request instanceof Request && request.method === 'POST' && new URL(request.url).pathname.endsWith('/messages'))?.[0] as Request;
    expect(await sendRequest.json()).toEqual({ body: text, client_request_key: 'request-key-1' });
    expect(screen.getByRole('textbox', { name: 'Resposta' })).toHaveValue(text);
  });

  it('suppresses a second submit while the first reply is pending', async () => {
    let release!: (value: Response) => void;
    const pendingResponse = new Promise<Response>((resolve) => { release = resolve; });
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (request.method === 'POST' && url.pathname.endsWith('/messages')) return pendingResponse;
      return response({ count: 0, next: null, previous: null, results: [] });
    });
    vi.stubGlobal('fetch', fetch);
    vi.stubGlobal('crypto', { randomUUID: vi.fn(() => 'request-key-2') });

    render(<MessageHistory conversation={{ ...conversation, unread_count: 0, assigned_to: 'staff-1' }} staffId="staff-1" />, { wrapper });
    fireEvent.change(await screen.findByRole('textbox', { name: 'Resposta' }), { target: { value: 'Resposta pendente.' } });
    const send = screen.getByRole('button', { name: 'Enviar resposta' });
    fireEvent.click(send);
    fireEvent.click(send);

    await waitFor(() => expect(fetch.mock.calls.filter(([request]) => request instanceof Request && request.method === 'POST' && new URL(request.url).pathname.endsWith('/messages'))).toHaveLength(1));
    release(response({ id: 'message-3', direction: 'OUTBOUND', kind: 'TEXT', body: 'Resposta pendente.', media_type: null, template_name: null, state: 'SENT', sent_at: '2026-09-24T09:13:00Z', sent_by: 'staff-1', appointment: null, appointment_reply: null, error_code: null }, 201));
  });

  it('reuses one immutable request key after the browser loses a send response', async () => {
    let sendAttempts = 0;
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (request.method === 'POST' && url.pathname.endsWith('/messages')) {
        sendAttempts += 1;
        if (sendAttempts === 1) throw new TypeError('Network disconnected');
        return response({ id: 'message-4', direction: 'OUTBOUND', kind: 'TEXT', body: 'Resposta recuperada.', media_type: null, template_name: null, state: 'SENT', sent_at: '2026-09-24T09:14:00Z', sent_by: 'staff-1', appointment: null, appointment_reply: null, error_code: null }, 201);
      }
      return response({ count: 0, next: null, previous: null, results: [] });
    });
    vi.stubGlobal('fetch', fetch);
    vi.stubGlobal('crypto', { randomUUID: vi.fn(() => 'request-key-lost-response') });

    render(<MessageHistory conversation={{ ...conversation, unread_count: 0, assigned_to: 'staff-1' }} staffId="staff-1" />, { wrapper });
    const input = await screen.findByRole('textbox', { name: 'Resposta' });
    fireEvent.change(input, { target: { value: 'Resposta recuperada.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Enviar resposta' }));

    expect(await screen.findByRole('button', { name: 'Tentar confirmar envio' })).toBeEnabled();
    expect(input).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Tentar confirmar envio' }));

    await screen.findByText('Enviada');
    const sends = fetch.mock.calls
      .map(([request]) => request as Request)
      .filter((request) => request.method === 'POST' && new URL(request.url).pathname.endsWith('/messages'));
    expect(sends).toHaveLength(2);
    await expect(Promise.all(sends.map((request) => request.clone().json()))).resolves.toEqual([
      { body: 'Resposta recuperada.', client_request_key: 'request-key-lost-response' },
      { body: 'Resposta recuperada.', client_request_key: 'request-key-lost-response' },
    ]);
    expect(crypto.randomUUID).toHaveBeenCalledTimes(1);
  });

  it('keeps the composer editable after a confirmed server refusal', async () => {
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (request.method === 'POST' && url.pathname.endsWith('/messages')) {
        return response({ error: { code: 'reply_window_closed', message: 'Janela encerrada.', details: {} } }, 400);
      }
      return response({ count: 0, next: null, previous: null, results: [] });
    });
    vi.stubGlobal('fetch', fetch);
    vi.stubGlobal('crypto', { randomUUID: vi.fn(() => 'request-key-refused') });

    render(<MessageHistory conversation={{ ...conversation, unread_count: 0, assigned_to: 'staff-1' }} staffId="staff-1" />, { wrapper });
    const input = await screen.findByRole('textbox', { name: 'Resposta' });
    fireEvent.change(input, { target: { value: 'Resposta recusada.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Enviar resposta' }));

    expect(await screen.findByText('Janela encerrada.')).toBeInTheDocument();
    expect(input).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Enviar resposta' })).toBeEnabled();
    expect(screen.queryByRole('button', { name: 'Tentar confirmar envio' })).not.toBeInTheDocument();
  });

  it('preserves the request when an HTTP failure cannot prove the send was refused', async () => {
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (request.method === 'POST' && url.pathname.endsWith('/messages')) {
        return response({ error: { code: 'upstream_unavailable', message: 'Indisponível.', details: {} } }, 503);
      }
      return response({ count: 0, next: null, previous: null, results: [] });
    });
    vi.stubGlobal('fetch', fetch);
    vi.stubGlobal('crypto', { randomUUID: vi.fn(() => 'request-key-http-unknown') });

    render(<MessageHistory conversation={{ ...conversation, unread_count: 0, assigned_to: 'staff-1' }} staffId="staff-1" />, { wrapper });
    const input = await screen.findByRole('textbox', { name: 'Resposta' });
    fireEvent.change(input, { target: { value: 'Resposta de estado incerto.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Enviar resposta' }));

    expect(await screen.findByRole('button', { name: 'Tentar confirmar envio' })).toBeEnabled();
    expect(input).toBeDisabled();
  });

  it('keeps an unresolved attempt when staff select another conversation and return', async () => {
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (request.method === 'POST' && url.pathname.endsWith('/messages')) throw new TypeError('Network disconnected');
      return response({ count: 0, next: null, previous: null, results: [] });
    });
    vi.stubGlobal('fetch', fetch);
    vi.stubGlobal('crypto', { randomUUID: vi.fn(() => 'request-key-selection') });
    const first = { ...conversation, unread_count: 0, assigned_to: 'staff-1' };
    const second = { ...first, id: 'conversation-2', display_name: 'Segundo contacto' };

    const view = render(<MessageHistory conversation={first} staffId="staff-1" />, { wrapper });
    fireEvent.change(await screen.findByRole('textbox', { name: 'Resposta' }), { target: { value: 'Resposta pendente.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Enviar resposta' }));
    await screen.findByRole('button', { name: 'Tentar confirmar envio' });

    view.rerender(<MessageHistory conversation={second} staffId="staff-1" />);
    expect(await screen.findByRole('textbox', { name: 'Resposta' })).toBeEnabled();
    view.rerender(<MessageHistory conversation={first} staffId="staff-1" />);
    expect(await screen.findByRole('button', { name: 'Tentar confirmar envio' })).toBeEnabled();
    expect(screen.getByRole('textbox', { name: 'Resposta' })).toBeDisabled();
  });

  it('offers a retry when marking read loses a revision race', async () => {
    let readAttempts = 0;
    const fetch = vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      if (request.method === 'POST' && url.pathname.endsWith('/read')) {
        readAttempts += 1;
        return readAttempts === 1
          ? response({ error: { code: 'stale_revision', message: 'Nova mensagem.', details: {} } }, 409)
          : response({ ...conversation, unread_count: 0, unread_revision: 8 });
      }
      return response(page());
    });
    vi.stubGlobal('fetch', fetch);

    render(<MessageHistory conversation={conversation} />, { wrapper });
    await screen.findByText('Mensagem fictícia.');
    await screen.findByText('Chegou uma mensagem nova. Atualize a conversa e tente marcar como lida novamente.');
    fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));

    await waitFor(() => expect(readAttempts).toBe(2));
  });
});
