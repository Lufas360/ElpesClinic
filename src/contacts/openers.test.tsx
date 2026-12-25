import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import App from '../App';
import { ApiProvider } from '../api/provider';
import { appointmentId, clinic, conversationId } from '../test/clinic';
import { fakeDialogs } from '../test/fakeApi';

function open(page: string) {
  window.history.replaceState(null, '', `/#${page}`);
  render(<ApiProvider><App /></ApiProvider>);
}

const appointmentPanel = () => screen.getByRole('complementary', { name: 'Detalhes da consulta' });
const openers = {
  contactos: () => screen.findByRole('button', { name: 'Ana Fictícia' }),
  mensagens: () => screen.findByRole('button', { name: 'Ver contacto' }),
  agenda: async () => {
    fireEvent.click(await screen.findByRole('button', { name: /Ana Fictícia/ }));
    return within(appointmentPanel()).getByRole('button', { name: 'Abrir contacto' });
  },
};

beforeEach(() => {
  fakeDialogs();
  vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true });
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); window.history.replaceState(null, '', '/'); });

it.each(['contactos', 'mensagens', 'agenda'] as const)('opens the same record from #%s, which then shows what was changed in it', async (page) => {
  clinic();
  open(page);
  const opener = await openers[page]();
  opener.focus();
  fireEvent.click(opener);

  const dialog = await screen.findByRole('dialog', { name: 'Ana Fictícia' });
  expect(await within(dialog).findByText('Sem interesse indicado · Landing page')).toBeInTheDocument();
  expect(within(dialog).getByText('24/09/2026, 15:00')).toBeInTheDocument();
  expect(within(dialog).getByText('Ana WA · Aguarda clínica')).toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Editar dados' }));
  fireEvent.change(within(dialog).getByLabelText('Nome'), { target: { value: 'Ana Nova' } });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar dados' }));
  await within(dialog).findByText('Dados guardados.');
  fireEvent.click(within(dialog).getByRole('button', { name: 'Fechar janela' }));

  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  await waitFor(() => expect(screen.queryByText('Ana Fictícia')).not.toBeInTheDocument());
  expect(screen.getAllByText('Ana Nova').length).toBeGreaterThan(0);
  expect(opener.isConnected).toBe(true);
  await waitFor(() => expect(opener).toHaveFocus());
});

it('leads from the record to the appointment and to the conversation, and Back to what was there before', async () => {
  const api = clinic({ unread_count: 1 });
  open('contactos');
  fireEvent.click(await openers.contactos());
  fireEvent.click(await screen.findByRole('link', { name: 'Ver na agenda: 24/09/2026, 15:00' }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  expect(window.location.hash).toBe(`#agenda/2026-09/${appointmentId}`);
  await waitFor(() => expect(appointmentPanel()).toHaveTextContent('Consulta de avaliação'));

  fireEvent.click(within(appointmentPanel()).getByRole('button', { name: 'Abrir contacto' }));
  fireEvent.click(await screen.findByRole('link', { name: 'Abrir conversa: WhatsApp, Ana WA' }));
  expect(await screen.findByRole('heading', { level: 2, name: 'Ana Fictícia' })).toBeInTheDocument();
  expect(window.location.hash).toBe(`#mensagens/${conversationId}`);
  await waitFor(() => expect(api.to(`POST /conversations/${conversationId}/read`)).toHaveLength(1)); // as when staff choose it

  await act(async () => {
    const moved = new Promise((resolve) => { window.addEventListener('hashchange', resolve, { once: true }); });
    window.history.back();
    await moved;
  });
  await waitFor(() => expect(appointmentPanel()).toHaveTextContent('Ana Fictícia'));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});

it('goes to the page that staff choose after a link, and not back to it', async () => {
  clinic();
  open('contactos');
  fireEvent.click(await openers.contactos());
  fireEvent.click(await screen.findByRole('link', { name: 'Ver na agenda: 24/09/2026, 15:00' }));
  await act(async () => {
    fireEvent.click(within(screen.getByRole('navigation', { name: 'Navegação principal' })).getByRole('link', { name: 'Contactos' }));
    await new Promise((resolve) => { setTimeout(resolve, 40); }); // it would go back from there
  });

  expect(window.location.hash).toBe('#contactos');
  expect(screen.getByRole('heading', { level: 1, name: 'Contactos' })).toBeInTheDocument();
});

it('offers no contact for a conversation without one', async () => {
  clinic({ contact: null, contact_name: null, display_name: 'Ana WA', link_state: 'UNLINKED' });
  open('mensagens');

  expect(await screen.findByRole('button', { name: 'Associar contacto' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Ver contacto' })).not.toBeInTheDocument();
});

it('names where a contact came from the same way in the agenda', async () => {
  clinic();
  open('agenda');
  await openers.agenda();

  expect(appointmentPanel()).toHaveTextContent('Landing page');
});
