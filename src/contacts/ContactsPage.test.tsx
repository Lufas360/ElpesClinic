import { onlineManager } from '@tanstack/react-query';
import { act, cleanup, fireEvent, render, renderHook, screen, waitFor, within } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { useContactSearch } from '../api/queries';
import { createQueryClient } from '../api/queryClient';
import { failure, fakeApi, fakeDialogs, later, pageOf } from '../test/fakeApi';
import ContactsPage from './ContactsPage';

const services = [{ id: 'service-1', code: 'avaliacao', label: 'Consulta de avaliação' }];
const contact = (changes: object = {}) => ({
  id: 'contact-1', display_name: 'Ana Fictícia', phone: '+351910000001', email: null, source: 'WHATSAPP',
  stage: 'NOVO_CONTACTO', service_of_interest: 'Consulta de avaliação', last_activity_at: '2026-09-24T08:55:00Z', ...changes,
});

/** The page as the app shows it: the search lives in the header. */
function Page() {
  const [query, setQuery] = useState('');
  return <><input aria-label="Pesquisa" value={query} onChange={(event) => setQuery(event.target.value)} />
    <main id="main" tabIndex={-1}><ContactsPage query={query} onSearch={setQuery} /></main></>;
}

function open(client = createQueryClient()) {
  render(<ApiProvider client={client}><Page /></ApiProvider>);
  return client;
}

const rows = () => screen.getAllByRole('row').slice(1);
const search = (text: string) => fireEvent.change(screen.getByLabelText('Pesquisa'), { target: { value: text } });

beforeEach(() => {
  fakeDialogs();
  vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true });
});
afterEach(() => { cleanup(); onlineManager.setOnline(true); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('contact list', () => {
  it('shows who each contact is, where they came from and when something last happened', async () => {
    fakeApi({ 'GET /contacts': pageOf([
      contact(),
      contact({ id: 'contact-2', display_name: 'Rui Fictício', source: 'GT_IMPORT', service_of_interest: null, last_activity_at: '2026-09-22T09:00:00Z' }),
    ], { count: 21, more: true }) });
    open();

    expect(await screen.findByText('21 contactos')).toBeInTheDocument();
    const [ana, rui] = rows();
    expect(within(ana).getAllByRole('cell').map((cell) => cell.textContent)).toEqual([
      'AFAna Fictícia', 'Consulta de avaliação', 'WhatsApp', 'Há 5 min', 'Marcar consulta ↗']);
    expect(within(rui).getAllByRole('cell').map((cell) => cell.textContent)).toEqual([
      'RFRui Fictício', 'Sem interesse indicado', 'Importação GT', '22/09/2026', 'Marcar consulta ↗']);
  });

  it.each(['NEW_CODE', '__proto__', 'constructor'])('shows a source it does not know (%s) as unknown', async (source) => {
    fakeApi({ 'GET /contacts': pageOf([contact({ source })]) });
    open();

    expect(await screen.findByText('Origem desconhecida')).toBeInTheDocument();
  });

  it('says that it is loading, then what failed, and tries again', async () => {
    const [waiting, answer] = later();
    const api = fakeApi({ 'GET /contacts': waiting });
    open();
    expect(screen.getByText('A carregar contactos…')).toBeInTheDocument();

    await answer(failure(500, 'server_error', 'Ocorreu um erro inesperado.'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível carregar os contactos.');

    api.answers['GET /contacts'] = pageOf([contact()]);
    fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
    expect(await screen.findByText('Ana Fictícia')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it.each([[401, 'Inicie sessão para continuar.'], [403, 'Não tem permissão para esta ação.']])(
    'says why the contacts are not shown on a %i', async (status, message) => {
      fakeApi({ 'GET /contacts': failure(status, 'refused', message) });
      open();

      expect(await screen.findByRole('alert')).toHaveTextContent(message);
    });

  it.each([[401, 'Inicie sessão para continuar.'], [403, 'Não tem permissão para esta ação.']])(
    'stops showing the contacts on a %i, also when they were there', async (status, message) => {
      const api = fakeApi({ 'GET /contacts': pageOf([contact()]) });
      const client = open();
      await screen.findByText('Ana Fictícia');

      api.answers['GET /contacts'] = failure(status, 'refused', message);
      await act(async () => { await client.refetchQueries(); });
      expect(await screen.findByRole('alert')).toHaveTextContent(message);
      expect(screen.getByText('Ana Fictícia')).not.toBeVisible();
      expect(screen.queryByRole('table')).not.toBeInTheDocument();
      expect(screen.queryByText('1 contacto')).not.toBeInTheDocument();

      api.answers['GET /contacts'] = pageOf([contact()]);
      fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
      expect(await screen.findByRole('table')).toBeInTheDocument();
      expect(screen.getByText('Ana Fictícia')).toBeVisible();
    });

  it('keeps them hidden until they were read again, whatever fails in between', async () => {
    const api = fakeApi({ 'GET /contacts': pageOf([contact()]) });
    const client = open();
    await screen.findByText('Ana Fictícia');
    api.answers['GET /contacts'] = failure(403, 'permission_denied', 'Não tem permissão para esta ação.');
    await act(async () => { await client.refetchQueries(); });
    api.answers['GET /contacts'] = () => { throw new TypeError('Failed to fetch'); };

    for (const reads of [3, 4]) {
      fireEvent.click(await screen.findByRole('button', { name: 'Tentar novamente' }));
      await waitFor(() => expect(api.to('GET /contacts')).toHaveLength(reads));
      expect(await screen.findByRole('button', { name: 'Tentar novamente' })).toBeInTheDocument();
      expect(screen.getByRole('alert')).toHaveTextContent('Não tem permissão para esta ação.');
      expect(screen.queryByRole('table')).not.toBeInTheDocument();
      expect(screen.queryByText('1 contacto')).not.toBeInTheDocument();
    }

    api.answers['GET /contacts'] = pageOf([contact()]);
    fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
    await screen.findByText('Ana Fictícia');
    api.answers['GET /contacts'] = failure(503, 'unavailable', 'Indisponível.');
    await act(async () => { await client.refetchQueries(); });
    expect(await screen.findByText(/pode estar desatualizado/)).toBeInTheDocument();
    expect(screen.getByText('Ana Fictícia')).toBeInTheDocument();
  });

  it('brings nobody back while it asks again, however long ago the list was read', async () => {
    const api = fakeApi({ 'GET /contacts': pageOf([contact()]) });
    open();
    await screen.findByText('Ana Fictícia');
    const [unanswered, answer] = later();
    api.answers['GET /contacts'] = unanswered;
    fireEvent.click(screen.getByRole('button', { name: 'Instagram' }));
    await act(async () => { await vi.advanceTimersByTimeAsync(6 * 60_000); }); // by now the list before is forgotten
    await answer(failure(401, 'not_authenticated', 'Inicie sessão para continuar.'));
    await screen.findByText('Inicie sessão para continuar.');
    const reads = api.to('GET /contacts').length;
    [api.answers['GET /contacts']] = later();
    await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });

    await waitFor(() => expect(api.to('GET /contacts').length).toBeGreaterThan(reads));
    expect(screen.queryByText('Ana Fictícia')).not.toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('Inicie sessão para continuar.');
    expect(screen.getByRole('button', { name: 'A atualizar…' })).toBeInTheDocument();
  });

  it('forgets what it showed under other filters too, until they are read again', async () => {
    const api = fakeApi({ 'GET /contacts': ({ query }: { query: Record<string, string> }) => pageOf([contact({ display_name: query.source ? 'Rui Fictício' : 'Ana Fictícia' })]) });
    const client = open();
    await screen.findByText('Ana Fictícia');
    fireEvent.click(screen.getByRole('button', { name: 'Instagram' }));
    await screen.findByText('Rui Fictício');
    const answer = api.answers['GET /contacts'];
    api.answers['GET /contacts'] = failure(403, 'permission_denied', 'Não tem permissão para esta ação.');
    await act(async () => { await client.refetchQueries({ type: 'active' }); });
    await screen.findByRole('alert');

    api.answers['GET /contacts'] = () => new Promise<object>(() => {});
    for (const filter of ['Todos', 'WhatsApp']) {
      fireEvent.click(screen.getByRole('button', { name: filter }));
      expect(await screen.findByText('A carregar contactos…')).toBeInTheDocument();
      expect(screen.queryByText(/Fictíci/)).not.toBeInTheDocument();
      expect(screen.queryByText('1 contacto')).not.toBeInTheDocument();
    }
    api.answers['GET /contacts'] = answer;
    fireEvent.click(screen.getByRole('button', { name: 'Messenger' }));
    expect(await screen.findByText('Rui Fictício')).toBeInTheDocument();
  });

  it('keeps showing the list when a refresh fails, and says that it may be old', async () => {
    const api = fakeApi({ 'GET /contacts': pageOf([contact()]) });
    const client = open();
    await screen.findByText('Ana Fictícia');

    api.answers['GET /contacts'] = failure(503, 'unavailable', 'Indisponível.');
    await act(async () => { await client.refetchQueries(); });
    expect(await screen.findByText(/pode estar desatualizado/)).toBeInTheDocument();
    expect(screen.getByText('Ana Fictícia')).toBeInTheDocument();

    api.answers['GET /contacts'] = pageOf([contact({ display_name: 'Ana Atualizada' })]);
    fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
    expect(await screen.findByText('Ana Atualizada')).toBeInTheDocument();
    expect(screen.queryByText(/pode estar desatualizado/)).not.toBeInTheDocument();
  });

  it('says that it is trying again, and when that failed too', async () => {
    const api = fakeApi({ 'GET /contacts': pageOf([contact()]) });
    const client = open();
    await screen.findByText('Ana Fictícia');
    api.answers['GET /contacts'] = failure(503, 'unavailable', 'Indisponível.');
    await act(async () => { await client.refetchQueries(); });
    const [waiting, answer] = later();
    api.answers['GET /contacts'] = waiting;
    const before = api.to('GET /contacts').length;

    const retry = await screen.findByRole('button', { name: 'Tentar novamente' });
    retry.focus();
    fireEvent.click(retry);
    await waitFor(() => expect(retry).toHaveAccessibleName('A atualizar…'));
    expect(retry).toHaveFocus();
    // Only the sentence is an alert, so nothing is read out again with every attempt.
    expect(screen.getByRole('alert')).toHaveTextContent(/^Não foi possível atualizar\. O que vê pode estar desatualizado\.$/);
    fireEvent.click(retry);

    await answer(failure(503, 'unavailable', 'Indisponível.'));
    expect(api.to('GET /contacts')).toHaveLength(before + 1);
    await waitFor(() => expect(retry).toHaveAccessibleName('Tentar novamente'));
  });

  it('says that there are no contacts yet', async () => {
    fakeApi({ 'GET /contacts': pageOf([]) });
    open();

    expect(await screen.findByText('Ainda não há contactos.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Limpar filtros' })).not.toBeInTheDocument();
  });

  it('says that nothing matches, and clears the search and the source', async () => {
    fakeApi({ 'GET /contacts': ({ query }) => pageOf(query.q || query.source ? [] : [contact()]) });
    open();
    await screen.findByText('Ana Fictícia');

    search('ninguém');
    fireEvent.click(screen.getByRole('button', { name: 'Instagram' }));
    expect(await screen.findByText('Nenhum contacto encontrado.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Limpar filtros' }));

    expect(await screen.findByText('Ana Fictícia')).toBeInTheDocument();
    expect(screen.getByLabelText('Pesquisa')).toHaveValue('');
    expect(screen.getByRole('button', { name: 'Todos' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'Todos' })).toHaveFocus();
  });

  it('offers nothing from the list while someone types another search', async () => {
    fakeApi({ 'GET /contacts': pageOf([contact()]) });
    open();
    await screen.findByText('1 contacto');
    const list = screen.getByRole('region', { name: /Lista de contactos/ });

    search('rui');
    expect(list).toHaveAttribute('inert');
    expect(screen.queryByText('1 contacto')).not.toBeInTheDocument();
    search(' ');
    expect(list).not.toHaveAttribute('inert');
    expect(screen.getByText('1 contacto')).toBeInTheDocument();
  });

  it('does not say that nothing matches a search before it was answered', async () => {
    const api = fakeApi({ 'GET /contacts': pageOf([]) });
    open();
    await screen.findByText('Ainda não há contactos.');
    const [waiting, answer] = later();
    api.answers['GET /contacts'] = waiting;
    search('ana');

    expect(await screen.findByText('A carregar contactos…')).toBeInTheDocument();
    expect(screen.queryByText(/Ainda não há|Nenhum contacto/)).not.toBeInTheDocument();
    await answer(pageOf([]));
    expect(await screen.findByText('Nenhum contacto encontrado.')).toBeInTheDocument();
  });

  it('says that a search failed without a connection, and searches when it is back', async () => {
    const api = fakeApi({ 'GET /contacts': pageOf([contact()]) });
    open();
    await screen.findByText('Ana Fictícia');
    onlineManager.setOnline(false);
    api.answers['GET /contacts'] = () => { throw new TypeError('Failed to fetch'); };
    search('rui');

    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível carregar os contactos.');
    expect(screen.queryByText('Ana Fictícia')).not.toBeInTheDocument();
    api.answers['GET /contacts'] = pageOf([contact({ display_name: 'Rui Fictício' })]);
    act(() => { onlineManager.setOnline(true); });
    expect(await screen.findByText('Rui Fictício')).toBeInTheDocument();
  });

  it('offers to clear a filter that has matches too, and only then', async () => {
    fakeApi({ 'GET /contacts': pageOf([contact()]) });
    open();
    await screen.findByText('Ana Fictícia');
    expect(screen.queryByRole('button', { name: 'Limpar filtros' })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Instagram' }));
    fireEvent.click(screen.getByRole('button', { name: 'Limpar filtros' }));

    expect(screen.getByRole('button', { name: 'Todos' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.queryByRole('button', { name: 'Limpar filtros' })).not.toBeInTheDocument();
  });

  it('searches once typing pauses, from the first page', async () => {
    const api = fakeApi({ 'GET /contacts': ({ query }) => pageOf([contact({ display_name: `Lista ${query.page}` })], { count: 45, more: query.page !== '3', previous: query.page !== '1' }) });
    open();
    await screen.findByText('Lista 1');
    fireEvent.click(screen.getByRole('button', { name: 'Página seguinte' }));
    await screen.findByText('Lista 2');

    for (const text of ['a', 'an', 'ana']) search(text);
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });

    expect(await screen.findByText('Lista 1')).toBeInTheDocument();
    const searches = api.to('GET /contacts').filter((call) => call.query.q);
    expect(searches.map((call) => call.query)).toEqual([{ q: 'ana', page: '1', page_size: '20' }]);
  });

  it('filters by source, from the first page', async () => {
    const api = fakeApi({ 'GET /contacts': pageOf([contact()], { count: 45, more: true }) });
    open();
    await screen.findByText('Ana Fictícia');
    fireEvent.click(screen.getByRole('button', { name: 'Página seguinte' }));
    await waitFor(() => expect(api.calls.at(-1)?.query.page).toBe('2'));

    fireEvent.click(screen.getByRole('button', { name: 'Landing page' }));

    await waitFor(() => expect(api.calls.at(-1)?.query).toEqual({ q: '', source: 'LANDING_PAGE', page: '1', page_size: '20' }));
    expect(screen.getByRole('button', { name: 'Landing page' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'Todos' })).toHaveAttribute('aria-pressed', 'false');
  });

  it('starts a filter from the first page again after another one', async () => {
    const api = fakeApi({ 'GET /contacts': pageOf([contact()], { count: 45, more: true }) });
    open();
    await screen.findByText('Ana Fictícia');
    fireEvent.click(screen.getByRole('button', { name: 'Página seguinte' }));
    await waitFor(() => expect(api.calls.at(-1)?.query.page).toBe('2'));

    for (const name of ['Instagram', 'Todos']) fireEvent.click(screen.getByRole('button', { name }));

    expect(await screen.findByText('Página 1')).toBeInTheDocument();
  });

  it('does not pass one list off as another while the next one loads', async () => {
    const api = fakeApi({ 'GET /contacts': pageOf([contact()], { count: 45, more: true }) });
    open();
    await screen.findByText('45 contactos');
    const [waiting, answer] = later();
    api.answers['GET /contacts'] = waiting;

    fireEvent.click(screen.getByRole('button', { name: 'Instagram' }));

    // Neither the count nor the page is known yet.
    expect(await screen.findAllByText('A carregar…')).toHaveLength(2);
    expect(screen.queryByText('45 contactos')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Página seguinte' })).toHaveAttribute('aria-disabled', 'true');
    // The rows stay in place but nobody can use them, and they are no newer than they were.
    expect(screen.getByRole('region', { name: /Lista de contactos/ })).toHaveAttribute('inert');
    expect(screen.getByText('Há 5 min')).toBeInTheDocument();
    await answer(pageOf([contact({ display_name: 'Rita Instagram' })]));
    expect(await screen.findByText('Rita Instagram')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: /Lista de contactos/ })).not.toHaveAttribute('inert');
  });

  it('keeps the place of keyboard users on the last page', async () => {
    fakeApi({ 'GET /contacts': ({ query }) => pageOf([contact({ display_name: `Lista ${query.page}` })], { count: 21, more: query.page === '1', previous: query.page === '2' }) });
    open();
    await screen.findByText('Lista 1');
    const next = screen.getByRole('button', { name: 'Página seguinte' });
    next.focus();
    fireEvent.click(next);

    expect(await screen.findByText('Lista 2')).toBeInTheDocument();
    expect(next).toHaveFocus();
    expect(next).toHaveAttribute('aria-disabled', 'true');
    fireEvent.click(next);
    expect(screen.getByText('Página 2')).toBeInTheDocument();
  });

  it('goes back to the first page when the one shown no longer exists', async () => {
    const api = fakeApi({ 'GET /contacts': pageOf([contact()], { count: 21, more: true }) });
    open();
    await screen.findByText('Ana Fictícia');
    api.answers['GET /contacts'] = ({ query }: { query: Record<string, string> }) =>
      query.page === '1' ? pageOf([contact({ display_name: 'Ana Primeira' })]) : failure(404, 'not_found', 'Não encontrado.');

    fireEvent.click(screen.getByRole('button', { name: 'Página seguinte' }));

    expect(await screen.findByText('Ana Primeira')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('looks for changes made by others', async () => {
    const api = fakeApi({ 'GET /contacts': pageOf([contact()]) });
    open();
    await screen.findByText('Ana Fictícia');

    api.answers['GET /contacts'] = pageOf([contact({ display_name: 'Ana Renomeada' })]);
    await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });

    expect(await screen.findByText('Ana Renomeada')).toBeInTheDocument();
  });

  it('looks again when staff come back from a window beside it', async () => {
    const api = fakeApi({ 'GET /contacts': pageOf([contact()]) });
    open();
    await screen.findByText('Ana Fictícia');

    api.answers['GET /contacts'] = pageOf([contact({ display_name: 'Ana Renomeada' })]);
    act(() => { window.dispatchEvent(new Event('focus')); });

    expect(await screen.findByText('Ana Renomeada')).toBeInTheDocument();
    expect(api.to('GET /contacts')).toHaveLength(2);
  });
});

it('says when something last happened also when the inbox looked for contacts first', async () => {
  const api = fakeApi({ 'GET /contacts': pageOf([contact()]) });
  const client = createQueryClient();
  const inbox = renderHook(() => useContactSearch(), { wrapper: ({ children }) => <ApiProvider client={client}>{children}</ApiProvider> });
  await waitFor(() => expect(inbox.result.current.isSuccess).toBe(true));
  inbox.unmount();
  api.answers['GET /contacts'] = () => new Promise<object>(() => {});
  open(client);

  expect(screen.getByText('Há 5 min')).toBeInTheDocument();
});

describe('new contact', () => {
  const made = { id: 'contact-9', display_name: 'Rui Fictício' };
  async function form(answers: Record<string, object> = {}) {
    const api = fakeApi({ 'GET /contacts': pageOf([]), 'GET /services': services, ...answers });
    open();
    await screen.findByText('Ainda não há contactos.');
    const trigger = screen.getByRole('button', { name: 'Adicionar contacto' });
    trigger.focus();
    fireEvent.click(trigger);
    await screen.findByRole('option', { name: 'Consulta de avaliação' });
    return { api, trigger, dialog: screen.getByRole('dialog', { name: 'Novo contacto' }) };
  }
  const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  const save = () => fireEvent.click(screen.getByRole('button', { name: 'Guardar contacto' }));

  it('leaves the focus on the page when the click gave it to nothing, as in Safari', async () => {
    fakeApi({ 'GET /contacts': pageOf([]), 'GET /services': services });
    open();
    const focus = vi.spyOn(screen.getByRole('main'), 'focus');
    fireEvent.click(await screen.findByRole('button', { name: 'Adicionar contacto' }));
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }));

    expect(screen.getByRole('main')).toHaveFocus();
    expect(focus).toHaveBeenCalledWith({ preventScroll: true }); // it is taller than the screen
  });

  it('makes the browser ask before it leaves the app once something was typed', async () => {
    const leaves = () => window.dispatchEvent(new Event('beforeunload', { cancelable: true }));
    await form();
    expect(leaves()).toBe(true);
    type('Nome', 'Rui');
    expect(leaves()).toBe(false);
    type('Nome', '');
    expect(leaves()).toBe(true);
  });

  it('stays closed while access is asked for again, also when nobody was signed in from the start', async () => {
    const api = fakeApi({ 'GET /contacts': failure(401, 'not_authenticated', 'Inicie sessão para continuar.') });
    open();
    await screen.findByRole('alert');
    fireEvent.click(screen.getByRole('button', { name: 'Adicionar contacto' }));
    const dialog = await screen.findByRole('dialog', { name: 'Sem acesso' });
    const [unanswered, answer] = later();
    api.answers['GET /contacts'] = unanswered;
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tentar novamente' }));

    expect(await within(dialog).findByRole('button', { name: 'A atualizar…' })).toBeVisible();
    expect(dialog).toHaveAccessibleName('Sem acesso');
    await answer(pageOf([contact()]));
    expect(await screen.findByRole('dialog', { name: 'Novo contacto' })).toBe(dialog);
  });

  it('asks before what was typed is left while the session is over', async () => {
    const { api, dialog } = await form();
    type('Nome', 'Rui Fictício');
    api.answers['GET /contacts'] = failure(401, 'not_authenticated', 'Inicie sessão para continuar.');
    await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });
    await screen.findByRole('dialog', { name: 'Sem acesso' });
    fireEvent(dialog, new Event('cancel', { cancelable: true }));

    expect(await within(dialog).findByText('Existem alterações por guardar.')).toBeVisible();
    expect(within(dialog).getByRole('button', { name: 'Continuar a editar' })).toHaveFocus();
    api.answers['GET /contacts'] = pageOf([]);
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tentar novamente' }));
    expect(await screen.findByRole('dialog', { name: 'Novo contacto' })).toBe(dialog);
    expect(screen.getByLabelText('Nome')).toHaveValue('Rui Fictício');
    expect(within(dialog).getByText('Existem alterações por guardar.')).toBeVisible();
  });

  it('is created with what was typed, and the list shows it', async () => {
    const { api, trigger } = await form({ 'POST /contacts': made });
    expect(screen.getByLabelText('Nome')).toHaveFocus();
    type('Nome', '  Rui Fictício ');
    type('Telefone', '912 345 678');
    type('Interesse', 'service-1');
    type('Origem', 'INSTAGRAM');
    api.answers['GET /contacts'] = pageOf([contact({ display_name: 'Rui Fictício' })]);
    save();

    expect(await screen.findByText('Rui Fictício')).toBeInTheDocument();
    expect(screen.getByText('Contacto adicionado.')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
    expect(api.to('POST /contacts').map((call) => call.body)).toEqual([{
      id: expect.stringMatching(/^[0-9a-f-]{36}$/), display_name: 'Rui Fictício', phone: '912 345 678', service_of_interest: 'service-1', source: 'INSTAGRAM',
    }]);
  });

  it('is what the list shows, whatever it showed before', async () => {
    const { api } = await form({ 'POST /contacts': made });
    fireEvent.click(screen.getByRole('button', { name: 'Instagram' }));
    api.answers['GET /contacts'] = ({ query }: { query: Record<string, string> }) =>
      query.q === 'Rui Fictício' && !query.source ? pageOf([contact({ display_name: 'Rui Fictício' })]) : pageOf([contact()], { count: 45, more: true });
    type('Nome', ' Rui Fictício ');
    save();

    expect(await screen.findByText('1 contacto')).toBeInTheDocument();
    expect(within(screen.getByRole('table')).getByText('Rui Fictício')).toBeInTheDocument();
    expect(screen.getByLabelText('Pesquisa')).toHaveValue('Rui Fictício');
    expect(screen.getByRole('button', { name: 'Limpar filtros' })).toBeInTheDocument();
    // More people can have that name than a page shows.
    expect(api.calls.at(-1)?.query).toEqual({ q: 'Rui Fictício', first: 'contact-9', page: '1', page_size: '20' });
    search('Ana');
    await waitFor(() => expect(api.calls.at(-1)?.query).toEqual({ q: 'Ana', page: '1', page_size: '20' }));
  });

  it('is what the list shows also from a later page of the same search', async () => {
    const same = (id: number) => contact({ id: `same-${id}`, display_name: 'Rui Fictício' });
    const api = fakeApi({
      'GET /services': services, 'POST /contacts': made,
      'GET /contacts': ({ query }: { query: Record<string, string> }) => pageOf([query.first ? { ...same(9), id: query.first, phone: 'novo' } : same(Number(query.page))], { count: 45, more: true, previous: query.page !== '1' }),
    });
    open();
    search('Rui Fictício');
    await waitFor(() => expect(api.calls.at(-1)?.query.q).toBe('Rui Fictício'));
    await screen.findByText('45 contactos');
    fireEvent.click(screen.getByRole('button', { name: 'Página seguinte' }));
    await waitFor(() => expect(api.calls.at(-1)?.query.page).toBe('2'));
    fireEvent.click(screen.getByRole('button', { name: 'Adicionar contacto' }));
    type('Nome', 'Rui Fictício');
    save();

    await screen.findByText('Contacto adicionado.');
    await waitFor(() => expect(api.to('GET /contacts').at(-1)?.query).toEqual({ q: 'Rui Fictício', first: 'contact-9', page: '1', page_size: '20' }));
  });

  it('keeps what was typed and shows what is wrong beside each field', async () => {
    const { api } = await form({
      'POST /contacts': failure(400, 'validation_error', 'Alguns campos não são válidos.', { phone: ['Número de telefone inválido.'] }),
    });
    type('Nome', 'Rui Fictício');
    type('Telefone', '12');
    save();

    expect(await screen.findByText('Número de telefone inválido.')).toBeInTheDocument();
    expect(screen.getByLabelText('Telefone')).toHaveAccessibleDescription('Número de telefone inválido.');
    expect(screen.getByLabelText('Telefone')).toBeInvalid();
    expect(screen.getByLabelText('Telefone')).toHaveFocus();
    expect(screen.getByLabelText('Nome')).toHaveValue('Rui Fictício');

    api.answers['POST /contacts'] = made;
    type('Telefone', '912 345 678');
    save();
    expect(await screen.findByText('Contacto adicionado.')).toBeInTheDocument();
  });

  it('needs a name', async () => {
    const { api } = await form();
    type('Nome', '   ');
    save();

    expect(screen.getByLabelText('Nome')).toHaveAccessibleDescription('Indique o nome.');
    expect(screen.getByLabelText('Nome')).toHaveFocus();
    expect(api.to('POST /contacts')).toHaveLength(0);
  });

  it('is sent once, however often the button is pressed', async () => {
    const [waiting, answer] = later();
    const { api } = await form({ 'POST /contacts': waiting });
    type('Nome', 'Rui Fictício');
    const button = screen.getByRole('button', { name: 'Guardar contacto' });
    act(() => { button.click(); button.click(); });

    const pending = await screen.findByRole('button', { name: 'A guardar…' });
    expect(pending).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Fechar janela' })).toBeDisabled();
    fireEvent(screen.getByRole('dialog'), new Event('cancel', { cancelable: true }));
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    await answer(made);
    await screen.findByText('Contacto adicionado.');
    expect(api.to('POST /contacts')).toHaveLength(1);
  });

  it('repeats the very same request when its answer is lost', async () => {
    const { api } = await form({ 'POST /contacts': () => { throw new TypeError('Resposta perdida'); } });
    type('Nome', 'Rui Fictício');
    save();

    expect(await screen.findByText(/Não foi possível confirmar/)).toBeInTheDocument();
    expect(screen.getByLabelText('Nome')).toBeDisabled();
    api.answers['POST /contacts'] = made;
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar o mesmo pedido' }));

    expect(await screen.findByText('Contacto adicionado.')).toBeInTheDocument();
    const [first, second] = api.to('POST /contacts');
    expect(second.body).toEqual(first.body);
  });

  it('can be corrected when the answer to it says what is wrong, because then nothing was saved', async () => {
    const { api } = await form({ 'POST /contacts': () => { throw new TypeError('Resposta perdida'); } });
    type('Nome', 'Rui Fictício');
    type('Telefone', '912 34');
    save();
    const confirm = await screen.findByRole('button', { name: 'Confirmar o mesmo pedido' });
    api.answers['POST /contacts'] = failure(400, 'validation_error', 'Alguns campos não são válidos.', { phone: ['Introduza um telefone válido.'] });
    fireEvent.click(confirm);

    expect(await screen.findByText('Introduza um telefone válido.')).toBeInTheDocument();
    expect(screen.queryByText(/Não foi possível confirmar/)).not.toBeInTheDocument();
    expect(screen.getByLabelText('Telefone')).toHaveFocus();
    type('Telefone', '912 345 678');
    api.answers['POST /contacts'] = made;
    save();
    expect(await screen.findByText('Contacto adicionado.')).toBeInTheDocument();
    const [first, second, third] = api.to('POST /contacts').map((call) => call.body as { id: string });
    expect(second).toEqual(first);
    expect(third).toMatchObject({ display_name: 'Rui Fictício', phone: '912 345 678' });
    expect(third.id).not.toBe(first.id);
  });

  it('stays the same request when it is refused for another reason before it is confirmed', async () => {
    const { api } = await form({ 'POST /contacts': () => { throw new TypeError('Resposta perdida'); } });
    type('Nome', 'Rui Fictício');
    save();
    const confirm = await screen.findByRole('button', { name: 'Confirmar o mesmo pedido' });

    api.answers['POST /contacts'] = failure(400, 'unavailable', 'Agora não é possível.');
    fireEvent.click(confirm);
    expect(await screen.findByRole('alert')).toHaveTextContent('Agora não é possível.');
    expect(screen.getByLabelText('Nome')).toBeDisabled();
    api.answers['POST /contacts'] = made;
    fireEvent.click(await screen.findByRole('button', { name: 'Confirmar o mesmo pedido' }));

    expect(await screen.findByText('Contacto adicionado.')).toBeInTheDocument();
    const [first, ...others] = api.to('POST /contacts').map((call) => call.body);
    expect(others).toEqual([first, first]);
  });

  it('stays the same request when the session ended before it is confirmed', async () => {
    const { api, dialog } = await form({ 'POST /contacts': () => { throw new TypeError('Resposta perdida'); } });
    type('Nome', 'Rui Fictício');
    save();
    const confirm = await screen.findByRole('button', { name: 'Confirmar o mesmo pedido' });
    api.answers['POST /contacts'] = failure(401, 'not_authenticated', 'Inicie sessão para continuar.');
    fireEvent.click(confirm);
    expect(await screen.findByRole('dialog', { name: 'Sem acesso' })).toBe(dialog);

    api.answers['POST /contacts'] = made;
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tentar novamente' }));
    await screen.findByRole('dialog', { name: 'Novo contacto' });
    expect(screen.getByLabelText('Nome')).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Fechar janela' })).toHaveFocus(); // no field can have it
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar o mesmo pedido' }));

    expect(await screen.findByText('Contacto adicionado.')).toBeInTheDocument();
    const [first, ...others] = api.to('POST /contacts').map((call) => call.body);
    expect(others).toEqual([first, first]);
  });

  it('is found by the name it has now, when a colleague renamed it before it was confirmed', async () => {
    const { api } = await form({ 'POST /contacts': () => { throw new TypeError('Resposta perdida'); } });
    type('Nome', 'Rui Fictício');
    save();
    const confirm = await screen.findByRole('button', { name: 'Confirmar o mesmo pedido' });
    api.answers['POST /contacts'] = { id: 'contact-9', display_name: 'Rui Fictício Sousa' };
    fireEvent.click(confirm);

    expect(await screen.findByText('Contacto adicionado.')).toBeInTheDocument();
    expect(screen.getByLabelText('Pesquisa')).toHaveValue('Rui Fictício Sousa');
    await waitFor(() => expect(api.calls.at(-1)?.query).toMatchObject({ q: 'Rui Fictício Sousa', first: 'contact-9' }));
  });

  it('can be left without an answer, and says what to check first', async () => {
    await form({ 'POST /contacts': () => { throw new TypeError('Resposta perdida'); } });
    type('Nome', 'Rui Fictício');
    save();
    await screen.findByRole('button', { name: 'Confirmar o mesmo pedido' });
    fireEvent.click(screen.getByRole('button', { name: 'Fechar janela' }));

    expect(screen.getByText(/pode já ter sido guardado/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Descartar alterações' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('shows a refusal that is not about a field', async () => {
    const { api } = await form({ 'POST /contacts': failure(403, 'permission_denied', 'Não tem permissão para esta ação.') });
    type('Nome', 'Rui Fictício');
    save();

    expect(await screen.findByRole('alert')).toHaveTextContent('Não tem permissão para esta ação.');
    api.answers['POST /contacts'] = made;
    save();
    expect(await screen.findByText('Contacto adicionado.')).toBeInTheDocument();
    const [first, second] = api.to('POST /contacts') as { body: { id: string } }[];
    expect(second.body.id).not.toBe(first.body.id);
  });

  it('asks before losing what was typed', async () => {
    const { trigger } = await form();
    type('Nome', 'Rui Fictício');
    fireEvent(screen.getByRole('dialog'), new Event('cancel', { cancelable: true }));

    expect(screen.getByText('Existem alterações por guardar.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Continuar a editar' })).toHaveFocus();
    fireEvent.click(screen.getByRole('button', { name: 'Continuar a editar' }));
    expect(screen.getByLabelText('Nome')).toHaveValue('Rui Fictício');
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }));
    fireEvent.click(screen.getByRole('button', { name: 'Descartar alterações' }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it('asks once, and not again by itself after everything was cleared', async () => {
    await form();
    type('Nome', 'Rui');
    fireEvent(screen.getByRole('dialog'), new Event('cancel', { cancelable: true }));
    expect(screen.getByText('Existem alterações por guardar.')).toBeInTheDocument();

    screen.getByLabelText('Nome').focus();
    type('Nome', '');
    expect(screen.queryByText('Existem alterações por guardar.')).not.toBeInTheDocument();
    type('Nome', 'R');
    expect(screen.queryByText('Existem alterações por guardar.')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Nome')).toHaveFocus();
  });

  it('stays open when the browser closes it by itself, as Chrome does on a second Escape', async () => {
    await form();
    type('Nome', 'Rui Fictício');
    const dialog = screen.getByRole<HTMLDialogElement>('dialog');
    fireEvent(dialog, new Event('cancel', { cancelable: true }));
    dialog.close();
    fireEvent(dialog, new Event('close'));

    expect(screen.getByRole('dialog', { name: 'Novo contacto' })).toHaveAttribute('open');
    expect(screen.getByRole('button', { name: 'Continuar a editar' })).toHaveFocus();
    expect(screen.getByLabelText('Nome')).toHaveValue('Rui Fictício');
  });

  it('keeps showing an interest that was retired, until staff choose another', async () => {
    const { api } = await form({ 'POST /contacts': failure(400, 'validation_error', 'Pedido inválido.', { service_of_interest: ['Este interesse já não está disponível.'] }) });
    type('Nome', 'Rui Fictício');
    type('Telefone', '912 345 678');
    type('Interesse', 'service-1');
    api.answers['GET /services'] = [];
    save();

    expect(await screen.findByRole('option', { name: 'Consulta de avaliação (já não disponível)' })).toBeInTheDocument();
    expect(screen.getByLabelText('Interesse')).toHaveValue('service-1');
    expect(screen.getByLabelText('Interesse')).toHaveAccessibleDescription('Este interesse já não está disponível.');
    type('Interesse', '');
    expect(screen.queryByRole('option', { name: /já não disponível/ })).not.toBeInTheDocument();
    api.answers['POST /contacts'] = made;
    save();

    expect(await screen.findByText('Contacto adicionado.')).toBeInTheDocument();
    expect(api.to('POST /contacts').at(-1)!.body).toEqual({ id: expect.any(String), display_name: 'Rui Fictício', phone: '912 345 678', source: 'MANUAL' });
  });

  it('closes at once when nothing was typed', async () => {
    await form();
    fireEvent.click(screen.getByRole('button', { name: 'Fechar janela' }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('can be saved without the services, and says that they are missing', async () => {
    const api = fakeApi({ 'GET /contacts': pageOf([]), 'GET /services': failure(500, 'server_error', 'Erro.'), 'POST /contacts': made });
    open();
    await screen.findByText('Ainda não há contactos.');
    fireEvent.click(screen.getByRole('button', { name: 'Adicionar contacto' }));
    expect(await screen.findByText('Não foi possível carregar os serviços.')).toBeInTheDocument();
    api.answers['GET /services'] = services;
    fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
    expect(await screen.findByRole('option', { name: 'Consulta de avaliação' })).toBeInTheDocument();
    expect(screen.queryByText('Não foi possível carregar os serviços.')).not.toBeInTheDocument();
    type('Nome', 'Rui Fictício');
    save();

    expect(await screen.findByText('Contacto adicionado.')).toBeInTheDocument();
    expect(api.to('POST /contacts')).toHaveLength(1);
  });
});

describe('booking from the list', () => {
  const answers = {
    'GET /contacts': pageOf([contact(), contact({ id: 'contact-2', display_name: 'Rui Fictício' })]),
    'GET /me': { id: 'staff-1', role: 'STAFF' },
    'GET /google-calendar/connection': { state: 'DISCONNECTED' },
    'GET /agenda/options': { calendars: [{ id: 'calendar-1', label: 'Clínica' }], personal_calendars: [], contacts: [], services, integrations: 'fake', connection_state: 'DEMO' },
  };

  async function book(changes: Record<string, object> = {}) {
    const api = fakeApi({ ...answers, ...changes });
    open();
    const trigger = await screen.findByRole('button', { name: 'Marcar consulta para Rui Fictício' });
    trigger.focus();
    fireEvent.click(trigger);
    const dialog = await screen.findByRole<HTMLDialogElement>('dialog', { name: 'Nova consulta' });
    await within(dialog).findByRole('option', { name: 'Consulta de avaliação' });
    return { api, trigger, dialog };
  }
  function save(dialog: HTMLElement) {
    fireEvent.change(within(dialog).getByLabelText('Data'), { target: { value: '2026-09-25' } });
    fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '10:00' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar consulta' }));
  }

  it('books for that contact, says when, and reads the list again', async () => {
    const { api, trigger, dialog } = await book({ 'POST /appointments': { id: 'appointment-1', state: 'CONFIRMED', sync_state: 'SYNCED' } });
    expect(within(dialog).getByText('Rui Fictício')).toBeInTheDocument();
    expect(within(dialog).queryByLabelText('Nome')).not.toBeInTheDocument();
    expect(within(dialog).getByLabelText('Data')).toHaveFocus();
    const reads = api.to('GET /contacts').length;
    save(dialog);

    expect(await screen.findByText('Consulta marcada para 25/09/2026.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ver na agenda ↗' })).toHaveAttribute('href', '#agenda');
    expect(api.to('POST /appointments')[0].body).toMatchObject({ contact: 'contact-2', starts_at: '2026-09-25T09:00:00.000Z' });
    expect(trigger).toHaveFocus();
    await waitFor(() => expect(api.to('GET /contacts').length).toBeGreaterThan(reads));
  });

  it('shows the whole agenda afterwards, not what a search for the contact would find there', async () => {
    const { dialog } = await book({ 'POST /appointments': { id: 'appointment-1', state: 'CONFIRMED', sync_state: 'SYNCED' } });
    search('912 345 678');
    save(dialog);
    fireEvent.click(await screen.findByRole('link', { name: 'Ver na agenda ↗' }));

    expect(screen.getByLabelText('Pesquisa')).toHaveValue('');
  });

  it('stays open while it saves, also when the browser closes it, and then says what failed', async () => {
    const [waiting, answer] = later();
    const { dialog } = await book({ 'POST /appointments': waiting });
    save(dialog);
    await within(dialog).findByRole('button', { name: 'A guardar…' });
    fireEvent(dialog, new Event('cancel', { cancelable: true }));
    dialog.close();
    fireEvent(dialog, new Event('close'));

    expect(dialog).toHaveAttribute('open');
    await answer(failure(400, 'domain_error', 'Este horário já não está livre.'));
    expect(await within(dialog).findByText('Este horário já não está livre.')).toBeInTheDocument();
  });

  it.each([
    ['the session ends', 401, 'Inicie sessão para continuar.'],
    ['staff may no longer see the contacts', 403, 'Não tem permissão para esta ação.'],
  ])('only says why when %s, and comes back as it was', async (_, status, message) => {
    const { api, trigger, dialog } = await book();
    fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '10:00' } });
    api.answers['GET /contacts'] = failure(status, 'refused', message);
    await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });

    expect(await screen.findByRole('dialog', { name: 'Sem acesso' })).toBe(dialog);
    expect(within(dialog).getByRole('alert')).toHaveTextContent(message);
    expect(within(dialog).getByText('Rui Fictício')).not.toBeVisible();
    expect(within(dialog).queryByLabelText('Hora')).not.toBeVisible();
    const retry = within(dialog).getByRole('button', { name: 'Tentar novamente' });
    expect(retry).toHaveFocus();
    api.answers['GET /contacts'] = answers['GET /contacts'];
    fireEvent.click(retry);

    expect(await screen.findByRole('dialog', { name: 'Nova consulta' })).toBe(dialog);
    expect(within(dialog).getByLabelText('Hora')).toHaveValue('10:00');
    expect(within(dialog).getByLabelText('Data')).toHaveFocus();
    expect(within(dialog).queryByText('Sem acesso')).not.toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
    expect(trigger).toHaveFocus();
  });

  it('can be left while the session is over', async () => {
    const { api, dialog } = await book();
    api.answers['GET /contacts'] = failure(401, 'not_authenticated', 'Inicie sessão para continuar.');
    await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });
    fireEvent.click(await within(dialog).findByRole('button', { name: 'Fechar janela' }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('calls the contact what they are called now, also when the list no longer finds them, and keeps what was typed', async () => {
    const { api, dialog } = await book({ 'GET /contacts/contact-2': { id: 'contact-2', display_name: 'Rui Fictício' } });
    fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '10:00' } });
    api.answers['GET /contacts/contact-2'] = { id: 'contact-2', display_name: 'Rui Corrigido' };
    api.answers['GET /contacts'] = pageOf([contact()]);
    await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });

    expect(await within(dialog).findByText('Rui Corrigido')).toBeInTheDocument();
    expect(within(dialog).queryByText('Rui Fictício')).not.toBeInTheDocument();
    expect(within(dialog).getByLabelText('Hora')).toHaveValue('10:00');
    // When the name can't be read, the last one stays.
    api.answers['GET /contacts/contact-2'] = failure(500, 'server_error', 'Erro.');
    await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });
    expect(within(dialog).getByText('Rui Corrigido')).toBeInTheDocument();
  });

  it('opens again with the name the list has now, not the one the form had', async () => {
    const { api, dialog } = await book({ 'GET /contacts/contact-2': { id: 'contact-2', display_name: 'Rui Fictício' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
    api.answers['GET /contacts'] = pageOf([contact(), contact({ id: 'contact-2', display_name: 'Rui Corrigido' })]);
    await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });
    [api.answers['GET /contacts/contact-2']] = later();
    fireEvent.click(await screen.findByRole('button', { name: 'Marcar consulta para Rui Corrigido' }));

    expect(within(await screen.findByRole('dialog')).getByText('Rui Corrigido')).toBeInTheDocument();
  });

  it('only asks for the same request again when its answer is lost and nothing can be read either', async () => {
    const { api, dialog } = await book();
    for (const call of ['GET /agenda/options', 'GET /me', 'POST /appointments']) api.answers[call] = failure(503, 'unavailable', 'Indisponível.');
    const reads = api.to('GET /agenda/options').length;
    save(dialog);
    expect(await within(dialog).findByText(/A tentativa anterior está por confirmar/)).toBeInTheDocument();
    await waitFor(() => expect(api.to('GET /agenda/options').length).toBeGreaterThan(reads));
    await act(async () => { await vi.advanceTimersByTimeAsync(20); });

    expect(within(dialog).queryByText(/Feche e tente novamente/)).not.toBeInTheDocument();
  });

  it('can be used when who is signed in is known and only cannot be read again', async () => {
    const { api, trigger, dialog } = await book();
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
    api.answers['GET /me'] = failure(503, 'unavailable', 'Indisponível.');
    vi.setSystemTime(Date.now() + 6 * 60_000);
    const reads = api.to('GET /me').length;
    fireEvent.click(trigger);
    await waitFor(() => expect(api.to('GET /me').length).toBeGreaterThan(reads));
    await act(async () => { await vi.advanceTimersByTimeAsync(20); });

    expect(screen.queryByText(/Feche e tente novamente/)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Guardar consulta' })).toBeEnabled();
  });

  it('keeps showing a consultation that was retired, until staff choose another', async () => {
    const { api, trigger, dialog } = await book({ 'POST /appointments': failure(400, 'validation_error', 'Esta consulta já não está disponível.') });
    api.answers['GET /agenda/options'] = { ...answers['GET /agenda/options'], services: [{ id: 'service-2', label: 'Outra consulta' }] };
    save(dialog);

    expect(await within(dialog).findByRole('option', { name: 'Consulta de avaliação (já não disponível)' })).toBeInTheDocument();
    expect(within(dialog).getByLabelText('Consulta')).toHaveValue('service-1');
    // Also after the form was closed, when only what it held is known.
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
    fireEvent.click(trigger);
    const again = screen.getByRole('dialog', { name: 'Nova consulta' });
    expect(within(again).getByRole('option', { name: 'Escolha anterior (já não disponível)' })).toBeInTheDocument();
    expect(within(again).getByLabelText('Consulta')).toHaveValue('service-1');

    fireEvent.change(within(again).getByLabelText('Consulta'), { target: { value: 'service-2' } });
    expect(within(again).queryByRole('option', { name: /já não disponível/ })).not.toBeInTheDocument();
    api.answers['POST /appointments'] = { id: 'appointment-1', state: 'CONFIRMED', sync_state: 'SYNCED' };
    save(again);
    expect(await screen.findByText('Consulta marcada para 25/09/2026.')).toBeInTheDocument();
    expect(api.to('POST /appointments').map(({ body }) => (body as { service: string }).service)).toEqual(['service-1', 'service-2']);
  });

  it.each([
    ['what the form needs', 'GET /agenda/options'],
    ['the answer to a save', 'POST /appointments'],
  ])('hides everything at once when %s says that the session ended', async (_, key) => {
    const { api, trigger, dialog } = await book();
    fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '10:00' } });
    // The list doesn't know yet: its own answer takes its time.
    api.answers['GET /contacts'] = () => new Promise<object>(() => {});
    const before = (api.answers as Record<string, object>)[key];
    api.answers[key] = failure(401, 'not_authenticated', 'Inicie sessão para continuar.');
    if (key.startsWith('POST')) save(dialog);
    else { fireEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' })); fireEvent.click(trigger); }

    const refused = await screen.findByRole('dialog', { name: 'Sem acesso' });
    expect(within(refused).getByRole('alert')).toHaveTextContent('Inicie sessão para continuar.');
    expect(screen.queryByRole('table', { hidden: true })).not.toBeVisible();
    for (const name of screen.getAllByText('Rui Fictício')) expect(name).not.toBeVisible();
    expect(screen.queryByText('2 contactos')).not.toBeInTheDocument();

    api.answers['GET /contacts'] = answers['GET /contacts'];
    api.answers[key] = before;
    fireEvent.click(within(refused).getByRole('button', { name: 'Tentar novamente' }));
    const back = await screen.findByRole('dialog', { name: 'Nova consulta' });
    expect(within(back).getByLabelText('Hora')).toHaveValue('10:00');
    // What the form needs comes back with it.
    await waitFor(() => expect(within(back).queryByText('Não foi possível carregar os dados. Feche e tente novamente.')).not.toBeInTheDocument());
    expect(within(back).getByRole('option', { name: 'Consulta de avaliação' })).toBeInTheDocument();
    expect(screen.getByText('2 contactos')).toBeInTheDocument();
  });

  it('shows nothing from an answer that was already on its way when the session ended', async () => {
    const { api, dialog } = await book();
    let late!: (page: object) => void;
    api.answers['GET /contacts'] = () => new Promise<object>((resolve) => { late = resolve; });
    act(() => { window.dispatchEvent(new Event('focus')); });
    api.answers['POST /appointments'] = failure(401, 'not_authenticated', 'Inicie sessão para continuar.');
    save(dialog);
    await screen.findByRole('dialog', { name: 'Sem acesso' });
    await act(async () => { late(pageOf([contact({ display_name: 'Ana Tardia' })])); await vi.advanceTimersByTimeAsync(20); });

    expect(screen.getByRole('dialog', { name: 'Sem acesso' })).toBe(dialog);
    expect(screen.queryByText('Ana Tardia')).not.toBeInTheDocument();
  });

  it('makes the browser ask before it leaves the app, from what is typed until it is booked', async () => {
    const leaves = () => window.dispatchEvent(new Event('beforeunload', { cancelable: true }));
    const cancel = (dialog: HTMLElement) => fireEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
    const [waiting, answer] = later();
    const { dialog, trigger } = await book({ 'POST /appointments': waiting });
    expect(leaves()).toBe(true);
    fireEvent.change(within(dialog).getByLabelText('Hora'), { target: { value: '10:00' } });
    expect(leaves()).toBe(false);
    save(dialog);
    await within(dialog).findByRole('button', { name: 'A guardar…' });
    expect(leaves()).toBe(false);
    await answer(failure(400, 'domain_error', 'Este horário já não está livre.'));
    expect(leaves()).toBe(false);

    // Closed, the page keeps it for the next time.
    cancel(dialog);
    expect(leaves()).toBe(true);
    fireEvent.click(trigger);
    expect(await screen.findByLabelText('Hora')).toHaveValue('10:00');
    expect(leaves()).toBe(false);
    save(screen.getByRole('dialog'));
    await screen.findByRole('button', { name: 'A guardar…' });
    await answer({ id: 'appointment-1', sync_state: 'SYNCED', state: 'CONFIRMED' });
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(leaves()).toBe(true);
  });

  it('leaves the focus on the page when the contact is no longer in the list', async () => {
    const { api, dialog } = await book();
    api.answers['GET /contacts'] = pageOf([contact()]);
    await act(async () => { await vi.advanceTimersByTimeAsync(31_000); });
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Marcar consulta para Rui Fictício' })).not.toBeInTheDocument());
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' }));

    expect(screen.getByRole('main')).toHaveFocus();
  });
});
