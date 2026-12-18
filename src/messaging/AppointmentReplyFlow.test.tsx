import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { queryKeys } from '../api/queries';
import { ConversationList } from './ConversationList';

const showModal = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'showModal');
const close = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'close');
afterEach(() => {
  cleanup(); vi.unstubAllGlobals();
  for (const [name, descriptor] of [['showModal', showModal], ['close', close]] as const) {
    if (descriptor) Object.defineProperty(HTMLDialogElement.prototype, name, descriptor);
    else delete (HTMLDialogElement.prototype as Partial<HTMLDialogElement>)[name];
  }
});

it.each([
  ...['draft', 'pending', 'unknown'].flatMap((phase) => [{ phase, empty: false, historyOnly: false }, { phase, empty: true, historyOnly: false }]),
  { phase: 'draft', empty: false, historyOnly: true },
])(
  'retains a $phase appointment reply through polling (empty=$empty, historyOnly=$historyOnly)', async ({ phase, empty, historyOnly }) => {
    HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
    HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
    const row = (id: string) => ({ id, channel_identity: `identity-${id}`, identity_version: 1, provider: 'WHATSAPP', display_name: `Conversa fictícia ${id}`, contact: `contact-${id}`, link_state: 'LINKED', state: 'OPEN', waiting_on: 'NONE', unread_count: 0, unread_revision: 0, assignment_version: 1, assigned_to: 'staff-1', last_message: null, last_message_at: null });
    let rows = [row('a')], lost = phase === 'unknown';
    let release: (() => void) | undefined;
    const writes: unknown[] = [];
    vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname;
      const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });
      if (path.endsWith('/classify')) {
        expect(path).toContain('/message-a/classify'); writes.push(await request.json());
        if (lost) throw new TypeError('Resposta perdida');
        if (phase === 'pending') await new Promise<void>((resolve) => { release = resolve; });
        return json({ id: 'message-a', appointment: 'appointment-a', appointment_reply: 'CONFIRMED' });
      }
      return json(path.endsWith('/me') ? { id: 'staff-1', role: 'STAFF' }
        : path.endsWith('/appointments') ? [
          { id: 'appointment-a', contact: 'contact-a', service_name: 'Consulta fictícia A', starts_at: '2026-09-26T09:00:00Z' },
          { id: 'appointment-b', contact: 'contact-b', service_name: 'Consulta fictícia B', starts_at: '2026-09-26T10:00:00Z' },
        ]
        : path.endsWith('/messages') ? { count: 1, previous: null, next: null, results: [{ id: 'message-a', body: 'Resposta fictícia.', direction: 'INBOUND', kind: 'TEXT', state: 'RECEIVED', sent_at: '2026-09-24T09:00:00Z' }] }
        : { count: rows.length, previous: null, next: null, results: rows });
    }));
    const client = createQueryClient();
    render(<ApiProvider client={client}><ConversationList /></ApiProvider>);
    const trigger = await screen.findByRole('button', { name: 'Tratar resposta à marcação' });
    fireEvent.click(trigger);
    await screen.findByRole('option', { name: /Consulta fictícia A/ });
    fireEvent.change(screen.getByLabelText('Marcação'), { target: { value: 'appointment-a' } });
    if (phase !== 'draft') {
      fireEvent.click(screen.getByRole('button', { name: 'Registar resposta' }));
      await waitFor(() => expect(writes).toHaveLength(1));
      if (phase === 'unknown') await screen.findByText(/Não foi possível confirmar o resultado/);
    }
    if (historyOnly) {
      await act(async () => { client.setQueryData(queryKeys.conversationMessages('a', { page: 1, pageSize: 20 }), { count: 0, previous: null, next: null, results: [] }); });
      await waitFor(() => expect(trigger.isConnected).toBe(false));
    } else {
      rows = empty ? [] : [row('b')];
      await act(async () => { client.setQueriesData({ queryKey: ['conversations'] }, { count: rows.length, previous: null, next: null, results: rows }); });
    }
    expect(screen.getByRole('dialog', { name: 'Tratar resposta à marcação' })).toBeInTheDocument();
    expect(screen.getByLabelText('Marcação')).toHaveValue('appointment-a');
    expect(screen.queryByRole('option', { name: /Consulta fictícia B/ })).not.toBeInTheDocument();
    if (phase === 'draft') {
      fireEvent.click(screen.getByRole('button', { name: 'Fechar' }));
      expect(screen.getByText('Existem alterações por guardar.')).toBeInTheDocument();
      fireEvent.click(screen.getByRole('button', { name: 'Continuar a editar' }));
      fireEvent.click(screen.getByRole('button', { name: 'Registar resposta' }));
    } else {
      expect(screen.getByRole('button', { name: 'Fechar' })).toBeDisabled();
      fireEvent(screen.getByRole('dialog'), new Event('cancel', { bubbles: true, cancelable: true }));
      if (phase === 'unknown') { lost = false; fireEvent.click(screen.getByRole('button', { name: 'Confirmar o mesmo pedido' })); }
      else release?.();
    }
    await screen.findByText('Resposta registada.');
    expect(writes[0]).toEqual({ appointment: 'appointment-a', reply: 'CONFIRMED' });
    if (phase === 'unknown') expect(writes[1]).toEqual(writes[0]);
    fireEvent.click(screen.getByRole('button', { name: 'Fechar' }));
    if (empty) expect(document.activeElement?.textContent).toContain('Sem conversa selecionada');
    else expect(screen.getByRole('heading', { name: `Conversa fictícia ${historyOnly ? 'a' : 'b'}` })).toHaveFocus();
  },
);
