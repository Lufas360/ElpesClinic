import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { failure, fakeApi, fakeDialogs, pageOf } from '../test/fakeApi';
import JourneyPage from './JourneyPage';

const staff = [{ id: 'staff-1', display_name: 'Equipa Receção' }, { id: 'staff-2', display_name: 'Direção' }];
const card = (changes: object = {}) => ({
  id: 'card-ana', contact: 'ana', contact_name: 'Ana Teste', contact_source: 'WHATSAPP', last_activity_at: '2026-09-24T08:55:00Z', stage: 'NOVO_CONTACTO', stage_entered_at: '2026-09-20T09:00:00Z',
  service_of_interest: { id: 's-1', code: 'avaliacao', label: 'Consulta de avaliação' }, owner: null, owner_name: null, withdrawal_reason: '', version: 1, ...changes,
});
const rui = (changes: object = {}) => card({ id: 'card-rui', contact: 'rui', contact_name: 'Rui Teste', contact_source: 'MANUAL', stage: 'PENDENCIA', service_of_interest: null, owner: 'staff-2', owner_name: 'Direção', ...changes });
const task = (changes: object = {}) => ({ id: 'task-1', contact: 'ana', contact_name: 'Ana Teste', title: 'Ligar', due_at: '2026-09-23T09:00:00Z', owner: 'staff-1', owner_name: 'Equipa Receção', waiting_on: 'CLINIC', state: 'OPEN', completed_at: null, version: 1, ...changes });
const BOARD = 'GET /journey/board', MOVE = 'POST /journey/cards/card-ana/move';

function Page() {
  const [query, setQuery] = useState('');
  return <main id="main" tabIndex={-1}><input aria-label="Pesquisa" value={query} onChange={(event) => setQuery(event.target.value)} />
    <JourneyPage query={query} onClearQuery={() => setQuery('')} /></main>;
}
async function open(answers: Parameters<typeof fakeApi>[0] = {}, ready = true) {
  const api = fakeApi({ [BOARD]: [card(), rui()], 'GET /staff': staff, 'GET /services': [], 'GET /follow-ups': pageOf([]), ...answers });
  const client = createQueryClient();
  render(<ApiProvider client={client}><Page /></ApiProvider>);
  if (ready) await screen.findByRole('region', { name: /^Quadro/ });
  return { api, client };
}
const column = (stage: string) => screen.getByRole('heading', { name: stage }).closest('section')!;
const names = (stage: string) => within(column(stage)).queryAllByRole('article').map((item) => item.getAttribute('aria-label'));
const cardOf = (name: string) => screen.getByRole('article', { name });
function drag(name: string, stage: string) {
  const data: Record<string, string> = {};
  const dataTransfer = { setData: (type: string, value: string) => { data[type] = value; }, getData: (type: string) => data[type], effectAllowed: '', dropEffect: '' };
  fireEvent.dragStart(cardOf(name), { dataTransfer });
  fireEvent.dragOver(column(stage), { dataTransfer });
  fireEvent.drop(column(stage), { dataTransfer });
}
const press = (name: string | RegExp, inside?: HTMLElement) => fireEvent.click((inside ? within(inside) : screen).getByRole('button', { name }));
const choose = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

beforeEach(() => { fakeDialogs(); vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true }); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('journey board', () => {
  it('shows the seven stages in order, with who is in each and how many', async () => {
    await open({ [BOARD]: [card(), card({ id: 'card-eva', contact: 'eva', contact_name: 'Eva Teste' }), rui()] });

    expect(screen.getAllByRole('heading', { level: 3 }).map((heading) => heading.textContent)).toEqual([
      'Novo contacto', 'Pendência', 'Acompanhamento', '1ª consulta marcada', 'Faltou', 'Realizada', 'Desistiu']);
    expect(names('Novo contacto')).toEqual(['Ana Teste', 'Eva Teste']);
    expect(column('Novo contacto')).toHaveTextContent('2 oportunidades');
    expect(column('Pendência')).toHaveTextContent('1 oportunidade');
    expect(column('Faltou')).toHaveTextContent('Sem oportunidades');
    expect(screen.getByText('3 oportunidades', { selector: 'strong' })).toBeInTheDocument();
    const facts = Object.fromEntries([...cardOf('Rui Teste').querySelectorAll('dt')].map((term) => [term.textContent, term.nextElementSibling?.textContent]));
    expect(facts).toEqual({ Interesse: 'Sem interesse indicado', Origem: 'Manual', Responsável: 'DDireção' });
    expect(cardOf('Ana Teste')).toHaveTextContent('Há 5 min');
    expect(cardOf('Ana Teste')).toHaveTextContent('Sem responsável');
  });

  it.each(['NEW_CODE', '__proto__', 'constructor'])('does not hide a card in a stage it does not know (%s)', async (stage) => {
    await open({ [BOARD]: [card({ stage })] });

    expect(names('Etapa desconhecida')).toEqual(['Ana Teste']);
  });

  it('marks who has a late task', async () => {
    await open({ 'GET /follow-ups': pageOf([task(), task({ id: 'task-2', contact: 'rui', due_at: '2026-09-25T09:00:00Z' })]) });

    expect(await within(cardOf('Ana Teste')).findByText('Tarefa em atraso')).toBeInTheDocument();
    expect(cardOf('Rui Teste')).not.toHaveTextContent('Tarefa em atraso');
  });

  it('leads to the latest conversation of who has one', async () => {
    await open({ [BOARD]: [card({ conversation: 'c-1' }), rui({ conversation: null })] });

    expect(within(cardOf('Ana Teste')).getByRole('link', { name: 'Abrir conversa com Ana Teste' })).toHaveAttribute('href', '#mensagens/c-1');
    expect(within(cardOf('Rui Teste')).queryByRole('link')).not.toBeInTheDocument();
  });

  it('says that it is loading, then what failed, and tries again', async () => {
    const { api } = await open({ [BOARD]: failure(500, 'server_error', 'Erro.') }, false);

    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível carregar o quadro.');
    api.answers[BOARD] = [card()];
    press('Tentar novamente');
    expect(await screen.findByRole('article', { name: 'Ana Teste' })).toBeInTheDocument();
  });

  it('finds people by name, interest, source and owner, in either order, and clears it all', async () => {
    await open({ [BOARD]: [card({ contact_name: 'Zé Fictício' }), card({ id: 'card-eva', contact: 'eva', contact_name: 'Éva Teste' }), rui()] });
    const type = (text: string) => fireEvent.change(screen.getByLabelText('Pesquisa'), { target: { value: text } });
    type('eva');
    expect(names('Novo contacto')).toEqual(['Éva Teste']);
    type('avaliacao');
    expect(names('Novo contacto')).toEqual(['Zé Fictício', 'Éva Teste']);
    choose('Ordenar', 'name');
    expect(names('Novo contacto')).toEqual(['Éva Teste', 'Zé Fictício']);
    type('');
    await screen.findByRole('option', { name: 'Direção' });
    choose('Responsável', 'staff-2');
    expect(screen.getByText('1 oportunidade', { selector: 'strong' })).toBeInTheDocument();
    choose('Responsável', 'none');
    expect(names('Pendência')).toEqual([]);
    choose('Origem', 'INSTAGRAM');
    expect(screen.getByText('0 oportunidades', { selector: 'strong' })).toBeInTheDocument();

    press('Limpar filtros');
    expect(screen.getByText('3 oportunidades', { selector: 'strong' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Limpar filtros' })).not.toBeInTheDocument();
  });

  it('keeps looking for the cards of someone who left the team meanwhile, and says so', async () => {
    const { api, client } = await open();
    await screen.findByRole('option', { name: 'Direção' });
    choose('Responsável', 'staff-2');
    api.answers['GET /staff'] = [staff[0]];
    await act(async () => { await client.refetchQueries({ type: 'active' }); });

    await waitFor(() => expect(screen.getByLabelText('Responsável')).toHaveDisplayValue('Direção (já não disponível)'));
    expect(names('Pendência')).toEqual(['Rui Teste']);
  });

  it('shows the same people as a list', async () => {
    await open();
    press('Lista');

    const [ana, second] = screen.getAllByRole('row').slice(1);
    expect(within(ana).getAllByRole('cell').slice(0, 5).map((cell) => cell.textContent)).toEqual(['ATAna Teste', 'Consulta de avaliação', 'WhatsApp', 'Novo contacto', 'Sem responsável']);
    expect(second).toHaveTextContent('Pendência');
    expect(screen.queryByRole('region', { name: /^Quadro/ })).not.toBeInTheDocument();
    press('Mover Ana Teste');
    expect(screen.getByRole('dialog', { name: 'Mover contacto' })).toBeInTheDocument();
  });

  it('opens the contact, a booking for them and the form for a new contact', async () => {
    const { api, client } = await open({ 'GET /agenda/options': { calendars: [{ id: 'c', label: 'Clínica' }], personal_calendars: [], services: [], contacts: [], integrations: 'fake', connection_state: 'DEMO' }, 'GET /me': { ...staff[0], username: 'rececao', role: 'STAFF' } });
    press('Ana Teste', cardOf('Ana Teste'));
    await waitFor(() => expect(api.to('GET /contacts/ana/record')).toHaveLength(1));
    press('Fechar janela');
    press('Marcar consulta para Rui Teste');
    const booking = await screen.findByRole('dialog', { name: 'Nova consulta' });
    expect(booking).toHaveTextContent('Rui Teste');
    api.answers['GET /contacts/rui'] = { id: 'rui', display_name: 'Rui Corrigido' };
    await act(async () => { await client.refetchQueries({ type: 'active' }); });
    await waitFor(() => expect(booking).toHaveTextContent('Rui Corrigido'));
    press('Fechar janela');
    press('Adicionar contacto');
    expect(screen.getByRole('dialog', { name: 'Novo contacto' })).toBeInTheDocument();
  });

  it('says when someone was booked, and leads there', async () => {
    await open({
      'GET /me': { id: 'staff-1', role: 'STAFF' }, 'GET /google-calendar/connection': { state: 'DISCONNECTED' },
      'GET /agenda/options': { calendars: [{ id: 'calendar-1', label: 'Clínica' }], personal_calendars: [], contacts: [], services: [{ id: 'service-1', label: 'Consulta' }], integrations: 'fake', connection_state: 'DEMO' },
      'POST /appointments': { id: 'appointment-1', starts_at: '2026-09-25T09:00:00Z', state: 'CONFIRMED', sync_state: 'SYNCED' },
    });
    press('Marcar consulta para Rui Teste');
    await screen.findByRole('option', { name: 'Consulta' });
    choose('Data', '2026-09-25');
    choose('Hora', '10:00');
    press('Guardar consulta');

    expect(await screen.findByText('Consulta marcada para 25/09/2026.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ver na agenda ↗' })).toHaveAttribute('href', '#agenda/2026-09/appointment-1');
  });

  it('shows a new contact whatever was being looked for', async () => {
    const { api } = await open({ 'POST /contacts': { id: 'eva' } });
    choose('Origem', 'WHATSAPP');
    choose('Pesquisa', 'Ana');
    press('Adicionar contacto');
    choose('Nome', 'Eva Teste');
    api.answers[BOARD] = [card(), rui(), card({ id: 'card-eva', contact: 'eva', contact_name: 'Eva Teste', contact_source: 'MANUAL' })];
    press('Guardar contacto');

    expect(await screen.findByText('Contacto adicionado.')).toBeInTheDocument();
    await waitFor(() => expect(names('Novo contacto')).toEqual(['Ana Teste', 'Eva Teste']));
    expect(screen.getByLabelText('Pesquisa')).toHaveValue('');
  });

  it('hides an open question with the board when the session ends, and then shows it as it was', async () => {
    const { api, client } = await open();
    press('Mover Ana Teste');
    choose('Nova etapa', 'DESISTIU');
    const question = screen.getByRole('dialog', { name: 'Mover contacto' });
    api.answers[BOARD] = failure(401, 'not_authenticated', 'Inicie sessão para continuar.');
    await act(async () => { await client.refetchQueries({ type: 'active' }); });
    expect(await screen.findByRole('dialog', { name: 'Sem acesso' })).toBe(question);
    expect(within(question).getByText('Mover contacto')).not.toBeVisible();

    api.answers[BOARD] = [card(), rui()];
    press('Tentar novamente', question);
    expect(await screen.findByRole('dialog', { name: 'Mover contacto' })).toBe(question);
    expect(screen.getByLabelText('Nova etapa')).toHaveValue('DESISTIU');
  });
});

describe('moving a card', () => {
  it('by dragging: it is there at once, and stays when the server agrees', async () => {
    let answer!: (response: object) => void;
    const { api } = await open({ [MOVE]: () => new Promise<object>((resolve) => { answer = resolve; }) });
    drag('Ana Teste', 'Acompanhamento');

    expect(names('Acompanhamento')).toEqual(['Ana Teste']);
    expect(cardOf('Ana Teste')).toHaveAttribute('aria-busy', 'true');
    drag('Ana Teste', 'Faltou'); // still on its way
    api.answers[BOARD] = [card({ stage: 'ACOMPANHAMENTO', version: 2 }), rui()];
    await waitFor(() => expect(api.to(MOVE)).toHaveLength(1));
    await act(async () => answer(card({ stage: 'ACOMPANHAMENTO', version: 2 })));

    expect(await screen.findByText('Movido para Acompanhamento.')).toBeInTheDocument();
    expect(api.to(MOVE).map((call) => call.body)).toEqual([{ version: 1, to_stage: 'ACOMPANHAMENTO', reason: '' }]);
    expect(names('Acompanhamento')).toEqual(['Ana Teste']);
    expect(cardOf('Ana Teste')).not.toHaveAttribute('aria-busy', 'true');
  });

  it('puts it back and says why when the server refuses', async () => {
    await open({ [MOVE]: failure(400, 'contact_unavailable', 'Contacto indisponível.') });
    drag('Ana Teste', 'Acompanhamento');

    expect(await screen.findByRole('alert')).toHaveTextContent('Contacto indisponível.');
    expect(names('Novo contacto')).toEqual(['Ana Teste']);
    expect(names('Acompanhamento')).toEqual([]);
  });

  it('shows where a colleague put it meanwhile, and moves from there', async () => {
    const { api } = await open({ [MOVE]: failure(409, 'conflict', 'O registo foi alterado entretanto.') });
    api.answers[BOARD] = [card({ stage: 'PENDENCIA', version: 2 }), rui()];
    drag('Ana Teste', 'Acompanhamento');

    expect(await screen.findByRole('alert')).toHaveTextContent('Alguém alterou estes dados entretanto. Reveja-os e tente novamente.');
    expect(names('Pendência')).toEqual(['Ana Teste', 'Rui Teste']);
    api.answers[MOVE] = card({ stage: 'ACOMPANHAMENTO', version: 3 });
    drag('Ana Teste', 'Acompanhamento');
    await waitFor(() => expect(api.to(MOVE)[1]?.body).toMatchObject({ version: 2 }));
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument());
  });

  it('finds out by itself that a move whose answer was lost happened', async () => {
    const { api } = await open({ [MOVE]: () => { throw new TypeError('Resposta perdida'); } });
    api.answers[BOARD] = [card({ stage: 'ACOMPANHAMENTO', version: 2 }), rui()];
    drag('Ana Teste', 'Acompanhamento');

    expect(await screen.findByText('Movido para Acompanhamento.')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('does nothing when it is dropped where it was', async () => {
    const { api } = await open();
    drag('Ana Teste', 'Novo contacto');

    expect(api.to(MOVE)).toHaveLength(0);
  });

  it('asks for the reason when someone gives up, also when dragged there', async () => {
    const { api } = await open({ [MOVE]: card({ stage: 'DESISTIU', withdrawal_reason: 'Adiou.', version: 2 }) });
    drag('Ana Teste', 'Desistiu');
    const dialog = screen.getByRole('dialog', { name: 'Mover contacto' });
    expect(within(dialog).getByLabelText('Nova etapa')).toHaveDisplayValue('Desistiu');
    expect(names('Novo contacto')).toEqual(['Ana Teste']);
    press('Mover', dialog);
    expect(within(dialog).getByLabelText('Motivo')).toHaveAccessibleDescription('Indique o motivo.');
    expect(within(dialog).getByLabelText('Motivo')).toHaveFocus();
    expect(api.to(MOVE)).toHaveLength(0);

    choose('Motivo', 'Adiou.');
    api.answers[BOARD] = [card({ stage: 'DESISTIU', withdrawal_reason: 'Adiou.', version: 2 }), rui()];
    press('Mover', dialog);
    expect(await screen.findByText('Movido para Desistiu.')).toBeInTheDocument();
    expect(api.to(MOVE)[0].body).toEqual({ version: 1, to_stage: 'DESISTIU', reason: 'Adiou.' });
    expect(names('Desistiu')).toEqual(['Ana Teste']);
  });

  it("does not take a colleague's reason for the one given here", async () => {
    const { api } = await open({ [MOVE]: failure(409, 'conflict', 'O registo foi alterado entretanto.') });
    drag('Ana Teste', 'Desistiu');
    const dialog = screen.getByRole('dialog', { name: 'Mover contacto' });
    choose('Motivo', 'Sem horário.');
    api.answers[BOARD] = [card({ stage: 'DESISTIU', withdrawal_reason: 'Preço.', version: 2 }), rui()];
    press('Mover', dialog);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Alguém alterou estes dados entretanto.');
    expect(dialog).toHaveTextContent('Ana Teste está em Desistiu.');
  });

  it('works by keyboard and on a phone, and leaves the focus on the card that moved', async () => {
    const { api } = await open({ [MOVE]: card({ stage: 'PENDENCIA', version: 2 }) });
    press('Mover Ana Teste');
    const dialog = screen.getByRole('dialog', { name: 'Mover contacto' });
    expect(dialog).toHaveTextContent('Ana Teste está em Novo contacto.');
    expect(within(dialog).queryByRole('option', { name: 'Novo contacto' })).not.toBeInTheDocument();
    press('Mover', dialog);
    expect(within(dialog).getByLabelText('Nova etapa')).toHaveAccessibleDescription('Escolha a nova etapa.');
    choose('Nova etapa', 'PENDENCIA');
    api.answers[BOARD] = [rui(), card({ stage: 'PENDENCIA', version: 2 })];
    press('Mover', dialog);

    expect(await screen.findByText('Movido para Pendência.')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    await waitFor(() => expect(within(cardOf('Ana Teste')).getByRole('button', { name: 'Ana Teste' })).toHaveFocus());
  });

  it('keeps the question open with what went wrong', async () => {
    const { api } = await open({ [MOVE]: failure(409, 'conflict', 'O registo foi alterado entretanto.') });
    press('Mover Ana Teste');
    const dialog = screen.getByRole('dialog', { name: 'Mover contacto' });
    choose('Nova etapa', 'PENDENCIA');
    api.answers[BOARD] = [card({ stage: 'FALTOU', version: 4 }), rui()];
    press('Mover', dialog);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Alguém alterou estes dados entretanto.');
    expect(dialog).toHaveTextContent('Ana Teste está em Faltou.');
    api.answers[MOVE] = card({ stage: 'PENDENCIA', version: 5 });
    press('Mover', dialog);
    await waitFor(() => expect(api.to(MOVE)[1]?.body).toMatchObject({ version: 4 }));
  });
});
