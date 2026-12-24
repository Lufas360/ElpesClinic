import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { failure, fakeApi, fakeDialogs, later, pageOf } from '../test/fakeApi';
import ContactsPage from './ContactsPage';

const contact = (changes: object = {}) => ({
  id: 'ana', display_name: 'Ana Teste', phone: '+351910000001', email: 'ana@exemplo.invalid', source: 'LANDING_PAGE', stage: 'ACOMPANHAMENTO',
  service_of_interest: 'Consulta de avaliação', last_activity_at: '2026-09-24T08:55:00Z', version: 1, ...changes,
});
const other = (changes: object = {}) => contact({ id: 'eva', display_name: 'Ana T.', email: 'outra@exemplo.invalid', source: 'INSTAGRAM', stage: 'NOVO_CONTACTO', service_of_interest: null, ...changes });
const pair = (changes: object = {}) => ({ id: 'pair-1', contact_a: contact(), contact_b: other(), reasons: ['PHONE'], state: 'OPEN', detected_at: '2026-09-23T09:00:00Z', version: 4, ...changes });
const LIST = 'GET /duplicates', RESOLVE = 'POST /duplicates/pair-1/resolve';

function Page() {
  const [query, setQuery] = useState('');
  return <main id="main" tabIndex={-1}><input aria-label="Pesquisa" value={query} onChange={(event) => setQuery(event.target.value)} />
    <ContactsPage query={query} onSearch={setQuery} /></main>;
}

const tab = () => screen.getByRole('button', { name: /^Possíveis duplicados/ });
const press = (name: string | RegExp, within_?: HTMLElement) => fireEvent.click((within_ ? within(within_) : screen).getByRole('button', { name }));

async function open(answers: Parameters<typeof fakeApi>[0] = {}, client = createQueryClient()) {
  const api = fakeApi({ 'GET /contacts': pageOf([contact(), other()]), [LIST]: pageOf([pair()]), ...answers });
  render(<ApiProvider client={client}><Page /></ApiProvider>);
  fireEvent.click(tab());
  return api;
}
/** Asks to keep this contact of the only pair, and returns the question. */
async function keep(name: string) {
  const button = await screen.findByRole('button', { name: `Manter ${name}` });
  button.focus();
  fireEvent.click(button);
  return screen.getByRole('dialog', { name: 'Juntar contactos' });
}

beforeEach(() => {
  fakeDialogs();
  vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true });
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('possible duplicates', () => {
  it('counts them, and shows both contacts of each pair and what they share', async () => {
    await open({ [LIST]: pageOf([pair({ reasons: ['PHONE', 'EMAIL'] })], { count: 3 }) });

    const shown = await screen.findByRole('listitem');
    expect(tab()).toHaveAccessibleName('Possíveis duplicados · 3');
    expect(tab()).toHaveAttribute('aria-pressed', 'true');
    expect(within(shown).getByText('Mesmo telefone e mesmo e-mail')).toBeInTheDocument();
    const [ana, eva] = within(shown).getAllByRole('group');
    const facts = (side: HTMLElement) => Object.fromEntries([...side.querySelectorAll('dt')].map((term) => [term.textContent, term.nextElementSibling?.textContent]));
    expect(ana).toHaveAccessibleName('Ana Teste');
    expect(facts(ana)).toEqual({
      Telefone: '+351910000001', 'E-mail': 'ana@exemplo.invalid', Origem: 'Landing page', Interesse: 'Consulta de avaliação', Etapa: 'Acompanhamento', 'Última atividade': 'Há 5 min',
    });
    expect(facts(eva)).toMatchObject({ Origem: 'Instagram', Interesse: 'Sem interesse indicado', Etapa: 'Novo contacto' });
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });

  it.each(['NEW_CODE', '__proto__', 'constructor'])('shows a reason it does not know (%s) in general terms', async (reason) => {
    await open({ [LIST]: pageOf([pair({ reasons: [reason] })]) });

    expect(await screen.findByText('Dados em comum')).toBeInTheDocument();
  });

  it('says that it is loading, then what failed, tries again, and says when there are none', async () => {
    const api = await open({ [LIST]: failure(500, 'server_error', 'Erro.') });

    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível carregar os possíveis duplicados.');
    expect(tab()).toHaveAccessibleName('Possíveis duplicados');
    api.answers[LIST] = pageOf([]);
    press('Tentar novamente');
    expect(await screen.findByText('Sem possíveis duplicados.')).toBeInTheDocument();
    expect(tab()).toHaveAccessibleName('Possíveis duplicados · 0');
  });

  it('asks for the next page, and nobody can decide on the pairs of the last one meanwhile', async () => {
    let answer!: (page: object) => void;
    const api = await open({ [LIST]: ({ query }) => query.page === '1' ? pageOf([pair()], { count: 21, more: true }) : new Promise<object>((resolve) => { answer = resolve; }) });
    await screen.findByRole('listitem');
    press('Página seguinte');

    await waitFor(() => expect(api.to(LIST).at(-1)!.query.page).toBe('2'));
    expect(screen.getByRole('list', { name: 'Possíveis duplicados' })).toHaveAttribute('inert');
    expect(screen.getByText('A carregar…')).toBeInTheDocument();
    expect(screen.getAllByText('Há 5 min')).toHaveLength(2);
    await act(async () => answer(pageOf([pair({ id: 'pair-21', contact_a: contact({ display_name: 'Rita Teste' }) })], { count: 21, previous: true })));
    expect(await screen.findByRole('button', { name: 'Rita Teste' })).toBeInTheDocument();
    expect(screen.getByRole('list', { name: 'Possíveis duplicados' })).not.toHaveAttribute('inert');
    expect(screen.getByText('Página 2')).toBeInTheDocument();
  });

  it('shows neither the pairs nor how many there are once the session ended', async () => {
    const client = createQueryClient();
    const api = await open({}, client);
    await screen.findByRole('listitem');
    api.answers[LIST] = failure(401, 'not_authenticated', 'Inicie sessão para continuar.');
    await act(async () => { await client.refetchQueries({ type: 'active' }); });

    expect(await screen.findByRole('alert')).toHaveTextContent('Inicie sessão para continuar.');
    expect(screen.queryByRole('listitem')).not.toBeInTheDocument();
    expect(tab()).toHaveAccessibleName('Possíveis duplicados');
  });

  it('hides the question about a pair too, and asks it again afterwards', async () => {
    const client = createQueryClient();
    const api = await open({}, client);
    const question = await keep('Ana Teste');
    api.answers[LIST] = failure(401, 'not_authenticated', 'Inicie sessão para continuar.');
    await act(async () => { await client.refetchQueries({ type: 'active' }); });
    expect(await screen.findByRole('dialog', { name: 'Sem acesso' })).toBe(question);
    expect(within(question).getByText('Não é possível desfazer.')).not.toBeVisible();

    api.answers[LIST] = pageOf([pair()]);
    press('Tentar novamente', question);
    expect(await screen.findByRole('dialog', { name: 'Juntar contactos' })).toBe(question);
  });

  it('opens a contact of the pair', async () => {
    const api = await open();
    press('Ana T.', await screen.findByRole('listitem'));

    await waitFor(() => expect(api.to('GET /contacts/eva/record')).toHaveLength(1));
  });

  it('gives way to the list while staff search, and clears the search to come back', async () => {
    await open();
    await screen.findByRole('listitem');
    fireEvent.change(screen.getByLabelText('Pesquisa'), { target: { value: 'Rui' } });
    expect(await screen.findByRole('table')).toBeInTheDocument();
    expect(tab()).toHaveAttribute('aria-pressed', 'false');

    fireEvent.click(tab());
    expect(screen.getByLabelText('Pesquisa')).toHaveValue('');
    expect(await screen.findByRole('listitem')).toBeInTheDocument();
  });
});

describe('merging a pair', () => {
  it('says who stays, who leaves and what is lost before anything happens', async () => {
    const api = await open();
    const dialog = await keep('Ana T.');

    expect(dialog).toHaveTextContent('Ana T. (Instagram) fica e recebe as consultas, conversas, tarefas, notas e o histórico de Ana Teste (Landing page), que deixa de aparecer na lista.');
    expect(dialog).toHaveTextContent('Não passa: e-mail ana@exemplo.invalid, porque Ana T. já tem outro.');
    expect(dialog).toHaveTextContent('Não é possível desfazer.');
    press('Cancelar', dialog);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(api.to(RESOLVE)).toHaveLength(0);
    expect(screen.getByRole('button', { name: 'Manter Ana T.' })).toHaveFocus();
  });

  it('names every detail that is lost, and none when nothing is', async () => {
    await open({ [LIST]: pageOf([pair({ contact_a: contact({ phone: '+351910000009' }) })]) });
    expect(await keep('Ana Teste')).toHaveTextContent('Não passam: telefone +351910000001 e e-mail outra@exemplo.invalid, porque Ana Teste já tem outros.');
    cleanup();

    await open({ [LIST]: pageOf([pair({ contact_b: other({ email: null }) })]) });
    expect(await keep('Ana Teste')).not.toHaveTextContent('Não passa');
  });

  it('merges once into the chosen one, and the pair leaves the list', async () => {
    const [waiting, answer] = later();
    const api = await open({ [RESOLVE]: waiting });
    const dialog = await keep('Ana T.');
    const button = within(dialog).getByRole('button', { name: 'Juntar contactos' });
    fireEvent.click(button); fireEvent.click(button);
    expect(await within(dialog).findByRole('button', { name: 'A juntar…' })).toHaveAttribute('aria-disabled', 'true');
    expect(within(dialog).getByRole('button', { name: 'Fechar janela' })).toBeDisabled();
    expect(window.dispatchEvent(new Event('beforeunload', { cancelable: true }))).toBe(false);
    api.answers[LIST] = pageOf([]);
    await answer(pair({ state: 'MERGED' }));

    expect(await screen.findByText('Contactos juntados.')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(api.to(RESOLVE).map((call) => call.body)).toEqual([{ decision: 'MERGED', keep: 'eva', version: 4 }]);
    expect(screen.queryByRole('listitem')).not.toBeInTheDocument();
    expect(tab()).toHaveFocus();
  });

  it('can say that they are two people', async () => {
    const api = await open({ [RESOLVE]: pair({ state: 'NOT_DUPLICATE' }) });
    press('São pessoas diferentes', await screen.findByRole('listitem'));
    const dialog = screen.getByRole('dialog', { name: 'Pessoas diferentes' });
    expect(dialog).toHaveTextContent('Ana Teste (Landing page) e Ana T. (Instagram) ficam como dois contactos, e este par deixa de aparecer aqui.');
    api.answers[LIST] = pageOf([]);
    press('São pessoas diferentes', dialog);

    expect(await screen.findByText('Ficam como duas pessoas.')).toBeInTheDocument();
    expect(api.to(RESOLVE)[0].body).toEqual({ decision: 'NOT_DUPLICATE', version: 4 });
  });

  it('shows what a colleague corrected meanwhile, and decides on that', async () => {
    const api = await open({ [RESOLVE]: failure(409, 'conflict', 'O registo foi alterado entretanto.') });
    const dialog = await keep('Ana Teste');
    api.answers[LIST] = pageOf([pair({ contact_a: contact({ display_name: 'Ana Fictícia', version: 2 }), version: 5 })]);
    press('Juntar contactos', dialog);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Alguém alterou estes dados entretanto. Reveja-os e tente novamente.');
    expect(dialog).toHaveTextContent('Ana Fictícia (Landing page) fica');
    api.answers[RESOLVE] = pair({ state: 'MERGED' });
    press('Juntar contactos', dialog);
    expect(await screen.findByText('Contactos juntados.')).toBeInTheDocument();
    expect(api.to(RESOLVE)[1].body).toEqual({ decision: 'MERGED', keep: 'ana', version: 5 });
  });

  it('says so when the pair was decided meanwhile', async () => {
    const api = await open({ [RESOLVE]: failure(409, 'conflict', 'O registo foi alterado entretanto.') });
    const dialog = await keep('Ana Teste');
    api.answers[LIST] = pageOf([]);
    press('Juntar contactos', dialog);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Este par já não está por decidir.');
    expect(within(dialog).queryByRole('button', { name: 'Juntar contactos' })).not.toBeInTheDocument();
    press('Fechar', dialog);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(tab()).toHaveFocus();
  });

  it('asks again for the very same thing when the answer was lost', async () => {
    const api = await open({ [RESOLVE]: () => { throw new TypeError('Resposta perdida'); } });
    const dialog = await keep('Ana Teste');
    api.answers[LIST] = pageOf([]); // it did happen
    press('Juntar contactos', dialog);
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Não foi possível confirmar se ficou guardado. Tente novamente.');
    api.answers[RESOLVE] = pair({ state: 'MERGED' });
    press('Juntar contactos', dialog);

    expect(await screen.findByText('Contactos juntados.')).toBeInTheDocument();
    const [first, second] = api.to(RESOLVE);
    expect(second.body).toEqual(first.body);
  });
});
