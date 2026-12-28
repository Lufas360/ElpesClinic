import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import ContactUnlinkDialog from './ContactUnlinkDialog';

const showModal = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'showModal');
const close = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'close');
let writes: { path: string; body: unknown }[], status: number, lost: boolean, pending: boolean;
let release: (() => void) | undefined;
function setup() {
  const dismiss = vi.fn();
  const result = render(<ApiProvider><ContactUnlinkDialog identityId="identity-1" version={3} displayName="Contacto fictício" onDismiss={dismiss} /></ApiProvider>);
  return { ...result, dismiss };
}
beforeEach(() => {
  writes = []; status = 200; lost = false; pending = false; release = undefined;
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
  vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
    writes.push({ path: new URL(request.url).pathname, body: await request.json() });
    if (pending) await new Promise<void>((resolve) => { release = resolve; });
    if (lost) throw new TypeError('Resposta perdida');
    return new Response(JSON.stringify(status === 200
      ? { id: 'identity-1', version: 4, contact: null, link_state: 'UNLINKED' }
      : { error: { code: 'rejected', message: 'Pedido recusado.' } }), { status, headers: { 'Content-Type': 'application/json' } });
  }));
});
afterEach(() => {
  release?.(); cleanup(); vi.unstubAllGlobals();
  for (const [name, descriptor] of [['showModal', showModal], ['close', close]] as const) {
    if (descriptor) Object.defineProperty(HTMLDialogElement.prototype, name, descriptor);
    else delete (HTMLDialogElement.prototype as Partial<HTMLDialogElement>)[name];
  }
});

it('explains preservation and does not unlink until staff explicitly confirm', async () => {
  const { dismiss } = setup();
  expect(screen.getByRole('dialog', { name: 'Remover associação' })).toBeInTheDocument();
  expect(screen.getByText(/O contacto e o histórico são mantidos/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Fechar janela' })).toHaveFocus();
  expect(writes).toHaveLength(0);
  fireEvent.click(screen.getByRole('button', { name: 'Fechar' }));
  expect(dismiss).toHaveBeenCalledOnce(); expect(writes).toHaveLength(0);
});

it('uses only the frozen identity/version and locks repeated confirmation after success', async () => {
  const { rerender, dismiss } = setup();
  rerender(<ApiProvider><ContactUnlinkDialog identityId="identity-9" version={9} displayName="Outro contacto fictício" onDismiss={dismiss} /></ApiProvider>);
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar remoção' }));
  await screen.findByText('Associação removida.');
  expect(writes).toEqual([{ path: '/api/v1/channel-identities/identity-1/unlink', body: { version: 3 } }]);
  expect(screen.queryByRole('button', { name: 'Confirmar remoção' })).not.toBeInTheDocument();
});

it('blocks repeat submission and Escape/dismissal while pending', async () => {
  pending = true; const { dismiss } = setup();
  const confirm = screen.getByRole('button', { name: 'Confirmar remoção' });
  fireEvent.click(confirm); fireEvent.click(confirm);
  await waitFor(() => expect(writes).toHaveLength(1));
  expect(screen.getByRole('button', { name: 'Fechar' })).toBeDisabled();
  fireEvent(screen.getByRole('dialog'), new Event('cancel', { bubbles: true, cancelable: true }));
  expect(dismiss).not.toHaveBeenCalled(); release?.();
  await screen.findByText('Associação removida.');
});

it.each(['lost', '500', '408'])('keeps an ambiguous %s locked until manual same-intent retry', async (outcome) => {
  lost = outcome === 'lost'; status = lost ? 200 : Number(outcome);
  const { dismiss } = setup();
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar remoção' }));
  await screen.findByText(/Não foi possível confirmar a remoção/);
  expect(screen.getByRole('button', { name: 'Fechar' })).toBeDisabled();
  fireEvent(screen.getByRole('dialog'), new Event('cancel', { bubbles: true, cancelable: true })); expect(dismiss).not.toHaveBeenCalled();
  expect(writes).toHaveLength(1);
  lost = false; status = 200;
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar o mesmo pedido' }));
  await screen.findByText('Associação removida.');
  expect(writes).toHaveLength(2); expect(writes[1]).toEqual(writes[0]);
});

it('requires fresh review after a version conflict rather than silently retrying', async () => {
  status = 409; const { dismiss } = setup();
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar remoção' }));
  await screen.findByText(/A associação mudou/);
  expect(screen.getByRole('button', { name: 'Confirmar remoção' })).toBeDisabled();
  expect(writes).toHaveLength(1);
  fireEvent.click(screen.getByRole('button', { name: 'Fechar' })); expect(dismiss).toHaveBeenCalledOnce();
});

it('surfaces a definitive permission failure without success or an automatic retry', async () => {
  status = 403; const { dismiss } = setup();
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar remoção' }));
  await screen.findByText('Pedido recusado.');
  expect(screen.queryByText('Associação removida.')).not.toBeInTheDocument();
  expect(writes).toHaveLength(1);
  fireEvent.click(screen.getByRole('button', { name: 'Fechar' })); expect(dismiss).toHaveBeenCalledOnce();
});
