import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { type ReactNode } from 'react';
import { focusManager, onlineManager } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Schemas } from '../api/client';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { queryKeys } from '../api/queries';
import App from '../App';
import NotificationAttention from './NotificationAttention';

const staffId = '00000000-0000-4000-8000-000000000101';
const jobId = '00000000-0000-4000-8000-000000000102';
const me = { id: staffId, display_name: 'Equipa fictícia', role: 'STAFF' };
const row: Schemas['NotificationAttention'] = {
  id: jobId, appointment: '00000000-0000-4000-8000-000000000103',
  contact_name: 'Contacto fictício', starts_at: '2026-09-25T09:00:00Z', state: 'FAILED',
  task: '00000000-0000-4000-8000-000000000104', task_state: 'OPEN', owner: staffId,
  owner_active: true, due_at: '2026-09-24T10:00:00Z', mine: true, can_recheck: false, reason: 'DELIVERY_FAILED',
};
const page = (rows = [row], extra = {}) => ({ count: rows.length, team_count: 2, mine_count: 1, results: rows, next: null, previous: null, ...extra });
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

function renderPanel(fetcher: (request: Request) => Promise<Response>, client = createQueryClient()) {
  const fetch = vi.fn<typeof globalThis.fetch>((request) => fetcher(request as Request));
  vi.stubGlobal('fetch', fetch);
  const wrapper = ({ children }: { children: ReactNode }) => <ApiProvider client={client}>{children}</ApiProvider>;
  render(<NotificationAttention />, { wrapper });
  return { client, fetch };
}

afterEach(() => { cleanup(); onlineManager.setOnline(true); focusManager.setFocused(undefined); vi.unstubAllGlobals(); window.history.replaceState(null, '', '/'); });

describe('NotificationAttention', () => {
  it('leads to the appointment that each notification is about', async () => {
    renderPanel(async (request) => json(request.url.endsWith('/me') ? me : page()));

    expect(await screen.findByRole('link', { name: 'Ver na agenda: marcação de Contacto fictício' })).toHaveAttribute('href', `#agenda/2026-09/${row.appointment}`);
  });
  it('explains an outdated reminder review without offering recovery', async () => {
    renderPanel(async (request) => json(request.url.endsWith('/me') ? me : page([{ ...row, reason: 'REMINDER_REVIEW_OBSOLETE', can_recheck: false }])));
    expect(await screen.findByText('A marcação foi alterada ou cancelada; esta revisão é antiga.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Verificar tarefa/ })).not.toBeInTheDocument();
  });
  it('explains a reminder schedule needing review without claiming a delivery failure', async () => {
    renderPanel(async (request) => json(request.url.endsWith('/me') ? me : page([{ ...row, reason: 'REMINDER_SCHEDULE_REVIEW' }])));
    expect(await screen.findByText('É necessário rever a hora do lembrete.')).toBeInTheDocument();
    expect(screen.queryByText('Falha de envio registada.')).not.toBeInTheDocument();
  });

  it.each([
    ['REMINDER_REVIEW_OWNER_UNAVAILABLE', 'É necessário rever a hora do lembrete e indicar um responsável ativo.'],
    ['REMINDER_REVIEW_CONTACT_UNAVAILABLE', 'É necessário rever a hora do lembrete; o contacto está indisponível.'],
  ] as const)('explains both schedule review and routing problem %s', async (reason, explanation) => {
    renderPanel(async (request) => json(request.url.endsWith('/me') ? me : page([{ ...row, reason }])));
    expect(await screen.findByText(explanation)).toBeInTheDocument();
  });
  it('hides cached private work while offline session confirmation is paused', async () => {
    const client = createQueryClient();
    client.setQueryData(queryKeys.messagingSession, me);
    client.setQueryData(queryKeys.notificationAttention(staffId), page());
    onlineManager.setOnline(false);
    const { fetch } = renderPanel(async () => json(me), client);
    expect(await screen.findByText('A confirmar sessão…')).toBeInTheDocument();
    expect(screen.queryByText('Contacto fictício')).not.toBeInTheDocument();
    expect(screen.queryByText('Equipa: 2')).not.toBeInTheDocument();
    expect(fetch).not.toHaveBeenCalled();
  });

  it('waits for focus session confirmation before fetching under the current staff key', async () => {
    focusManager.setFocused(false);
    let checking = false; let release: (() => void) | undefined;
    const nextId = '00000000-0000-4000-8000-000000000199';
    const { client, fetch } = renderPanel(async (request) => {
      if (request.url.endsWith('/me')) {
        if (checking) await new Promise<void>((resolve) => { release = resolve; });
        return json(checking ? { ...me, id: nextId } : me);
      }
      return json(page([{ ...row, contact_name: checking ? 'Atual fictício' : 'Contacto fictício' }]));
    });
    await screen.findByText('Contacto fictício');
    const oldKeys = client.getQueryCache().findAll({ queryKey: ['notification-attention', staffId] }).map((query) => query.queryKey);
    const oldData = oldKeys.map((key) => client.getQueryData(key));
    const before = fetch.mock.calls.filter(([request]) => (request as Request).url.includes('/attention')).length;
    checking = true;
    act(() => focusManager.setFocused(true));
    await waitFor(() => expect(release).toBeDefined());
    expect(fetch.mock.calls.filter(([request]) => (request as Request).url.includes('/attention'))).toHaveLength(before);
    expect(screen.queryByText('Contacto fictício')).not.toBeInTheDocument();
    await act(async () => release?.());
    expect(await screen.findByText('Atual fictício')).toBeInTheDocument();
    expect(oldKeys.map((key) => client.getQueryData(key))).toEqual(oldData);
    expect(client.getQueryCache().findAll({ queryKey: ['notification-attention', nextId] }).some((query) => query.state.status === 'success')).toBe(true);
  });

  it('blocks simultaneous attention invalidation until the session check finishes', async () => {
    let checking = false; let release: (() => void) | undefined;
    const { client, fetch } = renderPanel(async (request) => {
      if (request.url.endsWith('/me') && checking) await new Promise<void>((resolve) => { release = resolve; });
      return json(request.url.endsWith('/me') ? me : page());
    });
    await screen.findByText('Contacto fictício'); checking = true;
    const before = fetch.mock.calls.filter(([request]) => (request as Request).url.includes('/attention')).length;
    act(() => {
      void client.invalidateQueries({ queryKey: queryKeys.messagingSession });
      void client.invalidateQueries({ queryKey: ['notification-attention'] });
    });
    await waitFor(() => expect(release).toBeDefined());
    expect(fetch.mock.calls.filter(([request]) => (request as Request).url.includes('/attention'))).toHaveLength(before);
    await act(async () => release?.());
    expect(await screen.findByText('Contacto fictício')).toBeInTheDocument();
    expect(fetch.mock.calls.filter(([request]) => (request as Request).url.includes('/attention'))).toHaveLength(before + 1);
  });

  it('shows persisted team/personal counts and Lisbon task context', async () => {
    renderPanel(async (request) => json(request.url.endsWith('/me') ? me : page()));
    expect(await screen.findByText('Equipa: 2')).toBeInTheDocument();
    expect(screen.getByText('Atribuídas a si: 1')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Contacto fictício' })).toBeInTheDocument();
    expect(screen.getByText('Falha de envio registada.')).toBeInTheDocument();
    expect(screen.getByText(/Tarefa aberta/)).toBeInTheDocument();
    expect(screen.getByText(/24\/09\/2026, 11:00/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Verificar tarefa/ })).not.toBeInTheDocument();
  });

  it('changes personal scope using the server result and resets pagination', async () => {
    const { fetch } = renderPanel(async (request) => {
      if (request.url.endsWith('/me')) return json(me);
      const url = new URL(request.url);
      return json(page(url.searchParams.get('scope') === 'MINE' ? [] : [row], { next: url.searchParams.get('page') === '1' ? 'http://localhost/page2' : null, previous: url.searchParams.get('page') === '2' ? 'http://localhost/page1' : null }));
    });
    await screen.findByText('Contacto fictício');
    fireEvent.click(screen.getByRole('button', { name: 'Página seguinte' }));
    await waitFor(() => expect(fetch.mock.calls.some(([request]) => new URL((request as Request).url).searchParams.get('page') === '2')).toBe(true));
    fireEvent.change(screen.getByRole('combobox', { name: 'Mostrar avisos' }), { target: { value: 'MINE' } });
    expect(await screen.findByText('Não existem notificações atribuídas a si para acompanhar.')).toBeInTheDocument();
    expect(screen.getByText('Equipa: 2')).toBeInTheDocument();
    const url = new URL((fetch.mock.calls.at(-1)![0] as Request).url);
    expect(url.searchParams.get('scope')).toBe('MINE'); expect(url.searchParams.get('page')).toBe('1');
  });

  it('shows a real zero only after a successful empty read', async () => {
    renderPanel(async (request) => json(request.url.endsWith('/me') ? me : page([], { team_count: 0, mine_count: 0 })));
    expect(await screen.findByText('Sem notificações por acompanhar.')).toBeInTheDocument();
    expect(screen.getByText('Equipa: 0')).toBeInTheDocument();
  });

  it('does not request attention when session confirmation fails', async () => {
    const { fetch } = renderPanel(async () => json({ error: { code: 'not_authenticated', message: 'Inicie sessão.' } }, 401));
    expect(await screen.findByText('Não foi possível confirmar a sessão.')).toBeInTheDocument();
    expect(fetch).toHaveBeenCalledOnce(); expect(screen.queryByText(/Equipa:/)).not.toBeInTheDocument();
  });

  it('hides stale counts/details after a failed refresh and retries explicitly', async () => {
    let failed = false;
    const { client } = renderPanel(async (request) => request.url.endsWith('/me') ? json(me) : failed ? json({ error: { code: 'untrusted', message: 'raw-secret-detail' } }, 503) : json(page()));
    await screen.findByText('Equipa: 2'); failed = true;
    await act(async () => { await client.invalidateQueries({ queryKey: ['notification-attention'] }); });
    expect(await screen.findByText('Não foi possível atualizar os avisos.')).toBeInTheDocument();
    expect(screen.queryByText('Equipa: 2')).not.toBeInTheDocument();
    expect(screen.queryByText('Contacto fictício')).not.toBeInTheDocument();
    expect(screen.queryByText('raw-secret-detail')).not.toBeInTheDocument();
    failed = false; fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
    expect(await screen.findByText('Equipa: 2')).toBeInTheDocument();
  });

  it.each(['__proto__', 'constructor', 'untrusted-code'])('safely renders unknown code %s and names as text', async (reason) => {
    renderPanel(async (request) => json(request.url.endsWith('/me') ? me : page([{ ...row, reason: reason as typeof row.reason, contact_name: '<img src=x onerror=alert(1)>' }])));
    expect(await screen.findByText('Esta notificação precisa de acompanhamento.')).toBeInTheDocument();
    expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeInTheDocument();
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
  });

  it('keeps UNKNOWN a team-level unresolved outcome with no resend action', async () => {
    renderPanel(async (request) => json(request.url.endsWith('/me') ? me : page([{ ...row, state: 'UNKNOWN', task: null, owner: null, task_state: null, mine: false, reason: 'UNKNOWN_OUTCOME', can_recheck: false }], { mine_count: 0 })));
    expect(await screen.findByText('Resultado do envio por confirmar.')).toBeInTheDocument();
    expect(screen.getByText('Atribuídas a si: 0')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Verificar tarefa/ })).not.toBeInTheDocument();
  });

  it('blocks duplicate recovery and shows a task only after the refreshed API confirms it', async () => {
    let recovered = false; let release: (() => void) | undefined;
    const { fetch } = renderPanel(async (request) => {
      if (request.url.endsWith('/me')) return json(me);
      if (request.method === 'POST') { await new Promise<void>((resolve) => { release = resolve; }); recovered = true; return json(row); }
      return json(page(recovered ? [row] : [{ ...row, task: null, owner: null, task_state: null, mine: false, reason: 'OWNER_UNAVAILABLE', can_recheck: true }], { mine_count: recovered ? 1 : 0 }));
    });
    const button = await screen.findByRole('button', { name: 'Verificar tarefa de Contacto fictício' });
    fireEvent.click(button); fireEvent.click(button);
    expect(screen.getByRole('combobox', { name: 'Mostrar avisos' })).toBeDisabled();
    await waitFor(() => expect(release).toBeDefined());
    expect(fetch.mock.calls.filter(([request]) => (request as Request).method === 'POST')).toHaveLength(1);
    expect(screen.queryByText(/Tarefa aberta/)).not.toBeInTheDocument();
    await act(async () => release?.());
    expect(await screen.findByText(/Tarefa aberta/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Verificar tarefa/ })).not.toBeInTheDocument();
    expect(screen.getByText('Atribuídas a si: 1')).toBeInTheDocument();
  });

  it('preserves pending work after a lost recovery response and displays a fixed error', async () => {
    const { fetch } = renderPanel(async (request) => request.url.endsWith('/me') ? json(me) : request.method === 'POST' ? json({ error: { code: 'unsafe', message: 'untrusted-provider-detail' } }, 503) : json(page([{ ...row, task: null, owner: null, task_state: null, mine: false, can_recheck: true, reason: 'FOLLOW_UP_PENDING' }])));
    fireEvent.click(await screen.findByRole('button', { name: 'Verificar tarefa de Contacto fictício' }));
    expect(await screen.findByText('Não foi possível verificar a tarefa. Pode repetir a verificação.')).toBeInTheDocument();
    expect(screen.getByText('Contacto fictício')).toBeInTheDocument();
    expect(screen.queryByText('untrusted-provider-detail')).not.toBeInTheDocument();
    expect(fetch.mock.calls.filter(([request]) => (request as Request).method === 'POST')).toHaveLength(1);
  });

  it('identifies current ownership independently of an UNKNOWN personal exclusion', async () => {
    renderPanel(async (request) => json(request.url.endsWith('/me') ? me : page([{ ...row, state: 'UNKNOWN', mine: false, reason: 'UNKNOWN_OUTCOME' }], { mine_count: 0 })));
    const list = await screen.findByRole('list', { name: 'Notificações a acompanhar' });
    expect(within(list).getByText(/Atribuída a si/)).toBeInTheDocument();
    expect(screen.getByText('Atribuídas a si: 0')).toBeInTheDocument();
  });

  it('keeps malformed dates readable without crashing the inbox', async () => {
    renderPanel(async (request) => json(request.url.endsWith('/me') ? me : page([{ ...row, starts_at: 'invalid-date', due_at: 'invalid-date' }])));
    expect(await screen.findAllByText('Data indisponível')).toHaveLength(2);
    expect(screen.getByText('Equipa: 2')).toBeInTheDocument();
  });

  it.each(['expired', 'changed'] as const)('confirms a cached session before displaying attention after it is %s', async (outcome) => {
    const client = createQueryClient();
    client.setQueryData(queryKeys.me, me);
    client.setQueryData(['messaging-session'], me);
    const oldKey = queryKeys.notificationAttention(staffId);
    client.setQueryData(oldKey, page([{ ...row, contact_name: 'Anterior fictício' }]));
    let release: (() => void) | undefined;
    const nextId = '00000000-0000-4000-8000-000000000199';
    const { fetch } = renderPanel(async (request) => {
      if (request.url.endsWith('/me')) {
        await new Promise<void>((resolve) => { release = resolve; });
        return outcome === 'expired' ? json({ error: { code: 'not_authenticated', message: 'Inicie sessão.' } }, 401) : json({ ...me, id: nextId });
      }
      return json(page([{ ...row, owner: nextId, contact_name: 'Atual fictício' }]));
    }, client);
    expect(screen.queryByText('Anterior fictício')).not.toBeInTheDocument();
    await waitFor(() => expect(release).toBeDefined());
    expect(fetch.mock.calls.filter(([request]) => new URL((request as Request).url).pathname.includes('/attention'))).toHaveLength(0);
    await act(async () => release?.());
    if (outcome === 'expired') {
      expect(await screen.findByText('Não foi possível confirmar a sessão.')).toBeInTheDocument();
      expect(screen.queryByText(/Equipa:/)).not.toBeInTheDocument();
    } else {
      expect(await screen.findByText('Atual fictício')).toBeInTheDocument();
      expect(screen.getByText(/Atribuída a si/)).toBeInTheDocument();
      expect(client.getQueryData(oldKey)).toEqual(page([{ ...row, contact_name: 'Anterior fictício' }]));
    }
  });

  it('hides cached details while a session refresh is unresolved or fails', async () => {
    let refresh = false; let release: (() => void) | undefined;
    const { client } = renderPanel(async (request) => {
      if (request.url.endsWith('/me') && refresh) {
        await new Promise<void>((resolve) => { release = resolve; });
        return json({ error: { code: 'not_authenticated', message: 'Inicie sessão.' } }, 401);
      }
      return json(request.url.endsWith('/me') ? me : page());
    });
    await screen.findByText('Contacto fictício'); refresh = true;
    act(() => { void client.invalidateQueries({ queryKey: ['messaging-session'] }); void client.invalidateQueries({ queryKey: queryKeys.me }); });
    await waitFor(() => expect(release).toBeDefined());
    expect(screen.queryByText('Contacto fictício')).not.toBeInTheDocument();
    expect(screen.queryByText('Equipa: 2')).not.toBeInTheDocument();
    await act(async () => release?.());
    expect(await screen.findByText('Não foi possível confirmar a sessão.')).toBeInTheDocument();
  });

  it('is mounted only on the Mensagens application route', async () => {
    window.history.replaceState(null, '', '/#mensagens');
    vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname;
      return json(path.endsWith('/me') ? me : path.endsWith('/attention') ? page()
        : path.endsWith('/unread') ? { conversations: 0 } : { count: 0, results: [], next: null, previous: null });
    }));
    render(<ApiProvider><App /></ApiProvider>);
    expect(await screen.findByRole('heading', { name: 'Notificações a acompanhar' })).toBeInTheDocument();
    fireEvent.click(within(screen.getByRole('navigation', { name: 'Navegação principal' })).getByRole('link', { name: /^Dashboard$/i }));
    expect(await screen.findByRole('heading', { name: 'Uma visão de cada cuidado.' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Notificações a acompanhar' })).not.toBeInTheDocument();
  });

  it('preserves personal scope while revalidating the same session', async () => {
    const { client } = renderPanel(async (request) => json(request.url.endsWith('/me') ? me : page()));
    await screen.findByText('Equipa: 2');
    fireEvent.change(screen.getByRole('combobox', { name: 'Mostrar avisos' }), { target: { value: 'MINE' } });
    await screen.findByText('Contacto fictício');
    await act(async () => { await client.invalidateQueries({ queryKey: ['messaging-session'] }); });
    expect(await screen.findByRole('combobox', { name: 'Mostrar avisos' })).toHaveValue('MINE');
  });

  it('keeps recovery locked across a session refresh without duplicating the command', async () => {
    let recover: (() => void) | undefined; let recovered = false;
    const { client, fetch } = renderPanel(async (request) => {
      if (request.url.endsWith('/me')) return json(me);
      if (request.method === 'POST') { await new Promise<void>((resolve) => { recover = resolve; }); recovered = true; return json(row); }
      return json(page(recovered ? [row] : [{ ...row, task: null, can_recheck: true }]));
    });
    fireEvent.click(await screen.findByRole('button', { name: 'Verificar tarefa de Contacto fictício' }));
    await waitFor(() => expect(recover).toBeDefined());
    await act(async () => { await client.invalidateQueries({ queryKey: ['messaging-session'] }); });
    const button = await screen.findByRole('button', { name: 'Verificar tarefa de Contacto fictício' });
    expect(button).toBeDisabled(); fireEvent.click(button);
    expect(fetch.mock.calls.filter(([request]) => (request as Request).method === 'POST')).toHaveLength(1);
    await act(async () => recover?.());
    expect(await screen.findByText(/Tarefa aberta/)).toBeInTheDocument();
  });
});
