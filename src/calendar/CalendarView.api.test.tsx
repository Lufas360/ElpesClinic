import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import CalendarView from './CalendarView';

const calendarId = '11111111-1111-4111-8111-111111111111';
const serviceId = '22222222-2222-4222-8222-222222222222';
const persisted = {
  id: '33333333-3333-4333-8333-333333333333', calendar: calendarId,
  contact: '44444444-4444-4444-8444-444444444444', contact_name: 'Pessoa Ficticia',
  service: serviceId, service_name: 'Consulta Teste', calendar_name: 'Agenda Teste',
  owner_name: 'Equipa Teste', starts_at: '2026-09-24T09:00:00Z',
  ends_at: '2026-09-24T09:30:00Z', time_zone: 'Europe/Lisbon', state: 'CONFIRMED',
  sync_state: 'SYNCED', is_first_consultation: false, version: 1,
};

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

function server(initial = [persisted], save?: (request: Request) => Promise<Response>) {
  const rows = [...initial];
  const fetchMock = vi.fn(async (request: Request) => {
    const url = new URL(request.url);
    if (url.pathname === '/api/v1/me') return json({ id: 'staff-test', username: 'rececao', display_name: 'Equipa Teste', role: 'STAFF' });
    if (url.pathname === '/api/v1/calendars') return json([{ id: calendarId, label: 'Agenda Teste', time_zone: 'Europe/Lisbon' }]);
    if (url.pathname === '/api/v1/services') return json([{ id: serviceId, label: 'Consulta Teste' }]);
    if (url.pathname === '/api/v1/appointments' && request.method === 'POST') {
      if (save) return save(request);
      const body = await request.clone().json();
      const created = { ...persisted, ...body, id: '55555555-5555-4555-8555-555555555555' };
      rows.push(created);
      return json(created, 201);
    }
    if (url.pathname === '/api/v1/appointments') {
      const start = Date.parse(url.searchParams.get('start')!);
      const end = Date.parse(url.searchParams.get('end')!);
      return json(rows.filter((row) => Date.parse(row.starts_at) < end && Date.parse(row.ends_at) > start));
    }
    throw new Error(`Unexpected API request ${request.method} ${url.pathname}`);
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

function mount() {
  return render(<ApiProvider><CalendarView /></ApiProvider>);
}

async function fillBooking(date = '2026-09-24') {
  fireEvent.click(screen.getByRole('button', { name: /Nova consulta/ }));
  await screen.findByRole('option', { name: 'Consulta Teste' });
  fireEvent.change(screen.getByLabelText('Nome'), { target: { value: 'Contacto Inventado' } });
  fireEvent.change(screen.getByLabelText('Data'), { target: { value: date } });
  fireEvent.change(screen.getByLabelText('Hora'), { target: { value: '10:00' } });
  fireEvent.click(screen.getByRole('button', { name: 'Guardar consulta' }));
}

afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); });

describe('persisted agenda appointments', () => {
  it('retains the request key after a lost response and remount', async () => {
    let attempt = 0;
    const fetchMock = server([], async (request) => {
      const body = await request.clone().json();
      if (++attempt === 1) throw new TypeError('Network response lost');
      return json({ ...persisted, ...body }, 201);
    });
    const first = mount();
    await fillBooking();
    await screen.findByRole('alert');
    first.unmount();
    mount();
    await fillBooking();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    const writes = fetchMock.mock.calls.filter(([request]) => request.method === 'POST');
    expect(writes).toHaveLength(2);
    expect((await writes[0][0].clone().json()).client_request_key)
      .toBe((await writes[1][0].clone().json()).client_request_key);
    expect(Object.keys(localStorage).filter((key) => key.startsWith('elpes-booking:'))).toHaveLength(0);
  });
  it('loads the API month and requests another month when navigating', async () => {
    const fetchMock = server();
    mount();
    expect(await screen.findByRole('button', { name: /Pessoa Ficticia/ })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
    expect(await screen.findByText('Não existem consultas neste mês.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Pessoa Ficticia/ })).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([request]) => new URL(request.url).searchParams.get('start') === '2026-09-30T23:00:00.000Z')).toBe(true);
  });

  it('saves through the API and reloads the appointment after a fresh mount', async () => {
    const fetchMock = server([]);
    const first = mount();
    await fillBooking();
    expect(await screen.findByRole('button', { name: /Contacto Inventado/ })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    const request = fetchMock.mock.calls.find(([request]) => request.method === 'POST')![0];
    expect(await request.clone().json()).toMatchObject({
      contact_name: 'Contacto Inventado', calendar: calendarId, service: serviceId,
      starts_at: '2026-09-24T09:00:00.000Z', ends_at: '2026-09-24T09:30:00.000Z',
      client_request_key: expect.any(String),
    });
    first.unmount();
    mount();
    expect(await screen.findByRole('button', { name: /Contacto Inventado/ })).toBeInTheDocument();
  });

  it('keeps entered values and the dialog open when saving fails', async () => {
    server([], async () => json({ error: { code: 'provider_unavailable', message: 'Não foi possível confirmar a consulta.', details: {} } }, 400));
    mount();
    await fillBooking();
    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível confirmar a consulta.');
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.getByLabelText('Nome')).toHaveValue('Contacto Inventado');
    expect(screen.getByLabelText('Data')).toHaveValue('2026-09-24');
    expect(screen.getByRole('button', { name: 'Guardar consulta' })).toBeEnabled();
  });

  it('disables duplicate submission while the provider response is pending', async () => {
    let finish!: (response: Response) => void;
    const pending = new Promise<Response>((resolve) => { finish = resolve; });
    const fetchMock = server([], () => pending);
    mount();
    await fillBooking();
    const button = await screen.findByRole('button', { name: 'A guardar…' });
    expect(button).toBeDisabled();
    fireEvent.click(button);
    expect(fetchMock.mock.calls.filter(([request]) => request.method === 'POST')).toHaveLength(1);
    finish(json({ error: { code: 'provider_unavailable', message: 'Tente novamente.', details: {} } }, 400));
    await screen.findByRole('alert');
  });

  it('shows the saved appointment when its date belongs to another month', async () => {
    server([]);
    const first = mount();
    await fillBooking('2026-10-05');
    expect(await screen.findByText('Outubro de 2026')).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: /Contacto Inventado/ })).toBeInTheDocument();
    first.unmount();
    mount();
    expect(await screen.findByText('Outubro de 2026')).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: /Contacto Inventado/ })).toBeInTheDocument();
  });
});
