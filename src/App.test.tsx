import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App';
import { ApiProvider } from './api/provider';
import { createQueryClient } from './api/queryClient';
import { queryKeys } from './api/queries';
import { failure, fakeApi, fakeDialogs, later, pageOf } from './test/fakeApi';
import { follow, wentBack } from './ui/back';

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

const signedIn = { id: '00000000-0000-4000-8000-000000000001', username: 'rececao', display_name: 'Equipa Receção', role: 'STAFF' };
const signedOut = { error: { code: 'not_authenticated', message: 'Inicie sessão para continuar.', details: {} } };

const destinations = [
  ['dashboard', 'Dashboard', 'Uma visão de cada cuidado.'],
  ['agenda', 'Agenda', 'Calendários'],
  ['mensagens', 'Mensagens', 'Mensagens'],
  ['jornada', 'Jornada', 'Oportunidades'],
  ['contactos', 'Contactos', 'Contactos'],
  ['campanhas', 'Campanhas', 'Campanhas'],
] as const;

/** Goes to an address as a plain link does. */
const visit = (address: string) => act(async () => {
  const arrived = new Promise((resolve) => { window.addEventListener('hashchange', resolve, { once: true }); });
  window.location.hash = address;
  await arrived;
});

describe('application shell', () => {
  beforeEach(() => {
    window.history.replaceState(null, '', '/');
    respondWith(401, signedOut);
  });
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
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
    fakeApi({ 'GET /me': signedIn, 'GET /conversations/unread': { conversations: 4 } });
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

  it('searches people on Contactos, and shows that page as real data', async () => {
    const { to } = fakeApi({ 'GET /contacts': pageOf([]), 'GET /me': signedIn, 'GET /conversations/unread': { conversations: 0 } });
    window.history.replaceState(null, '', '/#contactos');
    renderApp();
    await screen.findByText('Ainda não há contactos.');
    const search = screen.getByRole('searchbox', { name: 'Pesquisar contactos e consultas' });
    fireEvent.change(search, { target: { value: 'ana' } });
    fireEvent.submit(screen.getByRole('search', { name: 'Pesquisa de contactos' }));

    expect(window.location.hash).toBe('#contactos');
    await waitFor(() => expect(to('GET /contacts').at(-1)?.query.q).toBe('ana'));
    const banner = within(screen.getByRole('banner'));
    expect(banner.getByText('ESPAÇO DA EQUIPA')).toBeInTheDocument();
    expect(screen.queryByText(/24 SET 2026/)).not.toBeInTheDocument();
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
    expect(screen.getByRole('heading', { level: 1, name: 'Oportunidades' })).toBeInTheDocument();
    window.history.replaceState(null, '', '/#dashboard');
    fireEvent(window, new HashChangeEvent('hashchange'));
    expect(screen.getByRole('heading', { level: 1, name: 'Uma visão de cada cuidado.' })).toBeInTheDocument();
  });

  it.each(['#unknown', '#AGENDA', '#agenda/extra', '#agenda/2026-13/00000000-0000-4000-8000-000000000001', '#mensagens/ana'])('falls back to Dashboard for unsupported route %s', (hash) => {
    window.history.replaceState(null, '', `/${hash}`);
    renderApp();
    expect(screen.getByRole('heading', { level: 1, name: 'Uma visão de cada cuidado.' })).toBeInTheDocument();
    for (const nav of screen.getAllByRole('navigation')) {
      expect(within(nav).getByRole('link', { name: /^Dashboard/ })).toHaveAttribute('aria-current', 'page');
    }
  });

  it('keeps a search for the page it goes to, except the agenda of an appointment, which it could hide', async () => {
    renderApp();
    const search = screen.getByRole('searchbox', { name: 'Pesquisar contactos e consultas' });
    const go = async (address: string) => {
      await visit(address);
      expect(screen.getAllByRole('link', { current: 'page' }).map((link) => link.getAttribute('href'))).toEqual(Array(2).fill(address.split('/')[0]));
      return (search as HTMLInputElement).value;
    };
    fireEvent.change(search, { target: { value: '912 345 678' } });

    expect(await go('#mensagens/00000000-0000-4000-8000-000000000001')).toBe('912 345 678');
    expect(await go('#agenda/2026-09/00000000-0000-4000-8000-000000000001')).toBe('');
  });

  it('goes to what a link opens, from the top, also a second time without another entry', async () => {
    const address = '#agenda/2026-09/00000000-0000-4000-8000-000000000001';
    const scroll = vi.spyOn(window, 'scrollTo');
    renderApp();
    act(() => follow(address));
    expect(screen.getByRole('heading', { level: 2, name: 'Setembro de 2026' })).toBeInTheDocument();
    const entries = window.history.length;
    fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
    act(() => follow(address));

    expect(screen.getByRole('heading', { level: 2, name: 'Setembro de 2026' })).toBeInTheDocument();
    expect(window.location.hash).toBe(address);
    expect(window.history.length).toBe(entries);
    await visit('#jornada'); // the browser scrolls pages itself, also on the way back
    expect(scroll.mock.calls).toEqual([[0, 0], [0, 0]]);
  });

  it('offers an honest agenda destination instead of an inert booking action', async () => {
    renderApp();
    const action = within(screen.getByRole('main')).getByRole('link', { name: 'Ver agenda' });
    expect(action).toHaveAttribute('href', '#agenda');
    fireEvent.click(action);
    await waitFor(() => expect(screen.getByRole('heading', { level: 1, name: 'Calendários' })).toBeInTheDocument());
    expect(screen.queryByText('Demonstração: ainda não é possível marcar consultas.')).not.toBeInTheDocument();
  });

  it('says that nobody is signed in when the API answers 401', async () => {
    const client = renderApp();

    await waitFor(() => expect(client.getQueryState(queryKeys.me)?.status).toBe('error'));
    expect(screen.getByRole('img', { name: 'Sem sessão' })).toHaveTextContent('—');
    expect(screen.queryByText('Pré-visualização')).not.toBeInTheDocument();
  });

  it('shows the signed-in staff member from the API', async () => {
    fakeApi({ 'GET /me': signedIn });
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

describe('going back with a dialog open', () => {
  const back = () => act(async () => {
    const moved = new Promise((resolve) => { window.addEventListener('popstate', resolve, { once: true }); });
    window.history.back();
    await moved;
    await new Promise((resolve) => { setTimeout(resolve, 20); }); // the app may move on from there
  });

  function open(from: string, answers: Record<string, object>) {
    fakeDialogs();
    fakeApi({
      'GET /contacts': pageOf([{ id: 'contact-1', display_name: 'Ana Fictícia', source: 'WHATSAPP', service_of_interest: null, last_activity_at: '2026-09-24T08:55:00Z' }]),
      'GET /me': signedIn,
      'GET /google-calendar/connection': { state: 'DISCONNECTED' },
      'GET /agenda/options': { calendars: [{ id: 'calendar-1', label: 'Clínica' }], personal_calendars: [], contacts: [], services: [{ id: 'service-1', label: 'Consulta de avaliação' }], integrations: 'fake', connection_state: 'DEMO' },
      ...answers,
    });
    window.history.replaceState(null, '', from);
    renderApp();
  }

  /** From the dashboard, or straight from another site. */
  async function book(answers: Record<string, object> = {}, { from = '/#dashboard' } = {}) {
    open(from, answers);
    window.location.hash = 'contactos';
    fireEvent.click(await screen.findByRole('button', { name: 'Marcar consulta para Ana Fictícia' }));
    const dialog = screen.getByRole('dialog', { name: 'Nova consulta' });
    await within(dialog).findByRole('option', { name: 'Consulta de avaliação' });
    return dialog;
  }
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    window.history.replaceState(null, '', '/');
    wentBack(); // it only notices where the browser is when that moves
  });

  it('leaves the dialog first and the page next', async () => {
    const dialog = await book();

    await back();
    expect(dialog).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Contactos' })).toBeInTheDocument();
    expect(window.location.hash).toBe('#contactos');

    // The entry that the dialog had is skipped.
    await back();
    expect(await screen.findByRole('heading', { level: 1, name: 'Uma visão de cada cuidado.' })).toBeInTheDocument();
  });

  it('has one entry for all the dialogs of a page, and links lead away from it', async () => {
    const dialog = await book();
    const entries = window.history.length;
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
    fireEvent.click(screen.getByRole('button', { name: 'Marcar consulta para Ana Fictícia' }));
    fireEvent.click(within(screen.getByRole('dialog', { name: 'Nova consulta' })).getByRole('button', { name: 'Cancelar' }));
    expect(window.history.length).toBe(entries);

    await act(async () => {
      const left = new Promise((resolve) => { window.addEventListener('hashchange', resolve, { once: true }); });
      fireEvent.click(within(screen.getByRole('navigation', { name: 'Navegação principal' })).getByRole('link', { name: 'Dashboard' }));
      await left;
      await new Promise((resolve) => { setTimeout(resolve, 20); }); // it would go back from here
    });
    expect(window.location.hash).toBe('#dashboard');
    expect(screen.getByRole('heading', { level: 1, name: 'Uma visão de cada cuidado.' })).toBeInTheDocument();
  });

  it('leaves the page scrolled as it is, not as it was when its first dialog opened', async () => {
    // jsdom doesn't scroll. The browser restores an old position only for entries that ask for it.
    const push = window.history.pushState.bind(window.history);
    const restored: unknown[] = [];
    vi.spyOn(window.history, 'pushState').mockImplementation((...entry) => { restored.push(window.history.scrollRestoration); push(...entry); });

    await book();

    expect(restored).toEqual(['manual']);
    expect(window.history.scrollRestoration).toBe('auto');
  });

  it.each([
    ['from the page before', '/#dashboard'],
    ['from another site', '/#contactos'], // nothing of the app is below the page
  ])('keeps one that is saving, so staff see how it ended (%s)', async (_, from) => {
    const [waiting, answer] = later();
    const dialog = await book({ 'POST /appointments': waiting }, { from });
    fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '10:00' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
    await within(dialog).findByRole('button', { name: 'A guardar…' });
    const left = vi.fn();
    window.addEventListener('hashchange', left);
    // Browsers skip an entry from which another was added without a click, and Back would leave.
    const push = vi.spyOn(window.history, 'pushState');
    const asked = vi.fn();
    dialog.addEventListener('cancel', asked);

    await back();
    await back();
    expect(push).not.toHaveBeenCalled();
    expect(asked).toHaveBeenCalledTimes(2);
    await answer(failure(400, 'domain_error', 'Este horário já não está livre.'));

    expect(await within(dialog).findByText('Este horário já não está livre.')).toBeInTheDocument();
    expect(window.location.hash).toBe('#contactos');
    expect(left).not.toHaveBeenCalled();
    window.removeEventListener('hashchange', left);
  });

  it('keeps the page as staff left it when the address changes under a dialog, also where a link led', async () => {
    const address = '#agenda/2026-09/00000000-0000-4000-8000-000000000001';
    open(`/${address}`, { 'GET /appointments': [], 'GET /calendar-events': [], 'GET /appointments/reconciliation': { items: [], unavailable_calendars: [] } });
    await waitFor(() => expect(screen.getByRole('button', { name: 'Nova consulta' })).toBeEnabled());
    fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Nova consulta' })).toBeEnabled());
    fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
    fireEvent.change(await screen.findByLabelText('Nome'), { target: { value: 'Eva a meio' } });
    await visit('#contactos');

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(window.location.hash).toBe(address);
    expect(screen.getByRole('heading', { level: 2, name: 'Outubro de 2026' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
    expect(await screen.findByLabelText('Nome')).toHaveValue('Eva a meio');
  });

  it('keeps the page under a dialog when the address changes', async () => {
    const [waiting, answer] = later();
    const dialog = await book({ 'POST /appointments': waiting });
    fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '10:00' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
    await within(dialog).findByRole('button', { name: 'A guardar…' });
    await act(async () => {
      const changed = new Promise((resolve) => { window.addEventListener('hashchange', resolve, { once: true }); });
      window.location.hash = 'agenda';
      await changed;
    });

    expect(dialog).toBeInTheDocument();
    expect(window.location.hash).toBe('#contactos');
    expect(screen.getByRole('heading', { level: 1, name: 'Contactos' })).toBeInTheDocument();
    await answer(failure(400, 'domain_error', 'Este horário já não está livre.'));
    expect(await within(dialog).findByText('Este horário já não está livre.')).toBeInTheDocument();
  });
});
