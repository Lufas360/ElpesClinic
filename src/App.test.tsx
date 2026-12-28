import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App';
import { ApiProvider } from './api/provider';
import { createQueryClient } from './api/queryClient';
import { queryKeys } from './api/queries';

function renderApp(client = createQueryClient()) {
  render(
    <ApiProvider client={client}>
      <App />
    </ApiProvider>,
  );
  return client;
}

function respondWith(status: number, body: unknown) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })),
  );
}

const signedOut = { error: { code: 'not_authenticated', message: 'Inicie sessão para continuar.', details: {} } };

const destinations = [
  ['dashboard', 'Dashboard', 'Uma visão de cada cuidado.'],
  ['agenda', 'Agenda', 'Calendários'],
  ['mensagens', 'Mensagens', 'Mensagens'],
  ['jornada', 'Jornada', 'Jornada'],
  ['contactos', 'Contactos', 'Contactos'],
  ['campanhas', 'Campanhas', 'Campanhas'],
] as const;

describe('application shell', () => {
  beforeEach(() => {
    window.history.replaceState(null, '', '/');
    respondWith(401, signedOut);
  });
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it('renders the dashboard as the main page', () => {
    renderApp();

    expect(screen.getByRole('main')).toBeInTheDocument();
    expect(
      screen.getByRole('heading', {
        level: 1,
        name: 'Uma visão de cada cuidado.',
      }),
    ).toBeInTheDocument();
  });

  it('uses the server unread count in the messaging navigation badge', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request | string) => {
        const url = typeof request === 'string' ? request : request.url;
        const isUnreadRequest = url.includes('/api/v1/conversations/unread');
        return new Response(JSON.stringify(isUnreadRequest ? { conversations: 4 } : signedOut), {
          status: isUnreadRequest ? 200 : 401,
          headers: { 'Content-Type': 'application/json' },
        });
      }),
    );
    renderApp();

    const navigation = screen.getByRole('navigation', { name: 'Navegação principal' });
    expect(await within(navigation).findByText('04')).toBeInTheDocument();
  });

  describe.each(['Navegação principal', 'Navegação móvel'])('%s', (navigationName) => {
    it.each(destinations)('opens #%s with the correct active link', async (route, label, heading) => {
      window.history.replaceState(null, '', route === 'dashboard' ? '/#agenda' : '/#dashboard');
      renderApp();
      const navigation = screen.getByRole('navigation', { name: navigationName });
      const link = within(navigation).getByRole('link', { name: new RegExp(`^${label}`) });
      fireEvent.click(link);
      await waitFor(() => {
        expect(screen.getByRole('heading', { level: 1, name: heading })).toBeInTheDocument();
        expect(window.location.hash).toBe(`#${route}`);
        expect(link).toHaveAttribute('aria-current', 'page');
      });
      expect(navigation.querySelectorAll('[aria-current="page"]')).toHaveLength(1);
      expect(screen.queryByRole('contentinfo')).not.toBeInTheDocument();
    });
  });

  it('opens a destination from a direct hash', () => {
    window.history.replaceState(null, '', '/#contactos');
    renderApp();
    expect(screen.getByRole('heading', { level: 1, name: 'Contactos' })).toBeInTheDocument();
  });

  it('updates the visible page on hash changes, including browser history navigation', () => {
    renderApp();
    window.history.replaceState(null, '', '/#jornada');
    fireEvent(window, new HashChangeEvent('hashchange'));
    expect(screen.getByRole('heading', { level: 1, name: 'Jornada' })).toBeInTheDocument();
    window.history.replaceState(null, '', '/#dashboard');
    fireEvent(window, new HashChangeEvent('hashchange'));
    expect(screen.getByRole('heading', { level: 1, name: 'Uma visão de cada cuidado.' })).toBeInTheDocument();
  });

  it.each(['#unknown', '#AGENDA', '#agenda/extra'])('falls back to Dashboard for unsupported route %s', (hash) => {
    window.history.replaceState(null, '', `/${hash}`);
    renderApp();
    expect(screen.getByRole('heading', { level: 1, name: 'Uma visão de cada cuidado.' })).toBeInTheDocument();
    for (const nav of screen.getAllByRole('navigation')) {
      expect(within(nav).getByRole('link', { name: /^Dashboard/ })).toHaveAttribute('aria-current', 'page');
    }
  });

  it('offers an honest agenda destination instead of an inert booking action', async () => {
    renderApp();
    const action = within(screen.getByRole('main')).getByRole('link', { name: 'Ver agenda demonstrativa' });
    expect(action).toHaveAttribute('href', '#agenda');
    fireEvent.click(action);
    await waitFor(() => expect(screen.getByRole('heading', { level: 1, name: 'Calendários' })).toBeInTheDocument());
    expect(screen.queryByText('Demonstração: ainda não é possível marcar consultas.')).not.toBeInTheDocument();
  });

  it('keeps the preview identity when the API answers 401', async () => {
    const client = renderApp();

    await waitFor(() => expect(client.getQueryState(queryKeys.me)?.status).toBe('error'));
    expect(screen.getByRole('img', { name: 'Equipa Elpes' })).toHaveTextContent('EC');
  });

  it('shows the signed-in staff member from the API', async () => {
    respondWith(200, { id: '00000000-0000-4000-8000-000000000001', username: 'rececao', display_name: 'Equipa Receção', role: 'STAFF' });
    renderApp();

    expect(await screen.findByText('Equipa Receção')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Equipa Receção' })).toHaveTextContent('ER');
    expect(screen.getByText('Equipa', { selector: 'small' })).toBeInTheDocument();
  });

  it('keeps the preview identity when the API is unavailable', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Promise.reject(new TypeError('Failed to fetch'))));
    const client = renderApp();

    // Assert only once the request has actually failed, not while it is still loading.
    await waitFor(() => expect(client.getQueryState(queryKeys.me)?.status).toBe('error'));
    expect(screen.getByText('Pré-visualização')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Equipa Elpes' })).toHaveTextContent('EC');
  });
});
