import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { failure, fakeApi, fakeDialogs, later, pageOf } from '../test/fakeApi';
import ContactRecord from './ContactRecord';

const services = [{ id: 'service-1', code: 'avaliacao', label: 'Consulta de avaliação' }, { id: 'service-2', code: 'laser', label: 'Laser' }];
const staff = [{ id: 'staff-1', display_name: 'Equipa Receção' }, { id: 'staff-2', display_name: 'Direção' }];
const contact = (changes: object = {}) => ({
  id: 'contact-1', display_name: 'Ana Fictícia', phone: '+351910000001', email: null, address: 'Rua Fictícia 1', has_citizen_card: true,
  source: 'INSTAGRAM', campaign: 'Verão', entered_at: '2026-09-20T09:00:00Z', last_activity_at: '2026-09-24T08:55:00Z', archived_at: null, version: 1, ...changes,
});
const card = (changes: object = {}) => ({
  id: 'card-1', contact: 'contact-1', contact_name: 'Ana Fictícia', contact_source: 'INSTAGRAM', last_activity_at: '2026-09-24T08:55:00Z',
  stage: 'NOVO_CONTACTO', stage_entered_at: '2026-09-20T09:00:00Z', service_of_interest: services[0], owner: null, owner_name: null, withdrawal_reason: '', version: 1, ...changes,
});
const record = (changes: object = {}) => ({ contact: contact(), card: card(), conversations: [], appointments: [], ...changes });
const task = (changes: object = {}) => ({
  id: 'task-1', contact: 'contact-1', contact_name: 'Ana Fictícia', title: 'Ligar para confirmar', due_at: '2026-09-23T09:00:00Z',
  owner: 'staff-1', owner_name: 'Equipa Receção', waiting_on: 'CLINIC', state: 'OPEN', completed_at: null, version: 1, ...changes,
});
const READ = 'GET /contacts/contact-1/record', MOVE = 'POST /journey/cards/card-1/move', PATCH = 'PATCH /journey/cards/card-1';
const base = {
  [READ]: record(), 'GET /services': services, 'GET /staff': staff,
  'GET /me': { id: 'staff-1', username: 'rececao', display_name: 'Equipa Receção', role: 'STAFF' },
  'GET /follow-ups': pageOf([]), 'GET /contacts/contact-1/notes': pageOf([]), 'GET /journey/cards/card-1/history': [],
};

function Page() {
  const [open, setOpen] = useState(false);
  return <main id="main" tabIndex={-1}><button type="button" onClick={() => setOpen(true)}>Ana Fictícia</button>
    {open && <ContactRecord contactId="contact-1" onClose={() => setOpen(false)} />}</main>;
}

async function open(answers: Parameters<typeof fakeApi>[0] = {}, title = 'Ana Fictícia') {
  const api = fakeApi({ ...base, ...answers });
  const client = createQueryClient();
  render(<ApiProvider client={client}><Page /></ApiProvider>);
  const trigger = screen.getByRole('button', { name: 'Ana Fictícia' });
  trigger.focus();
  fireEvent.click(trigger);
  const dialog = await screen.findByRole('dialog', { name: title });
  return { api, client, trigger, dialog };
}

const choose = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const press = (name: string) => fireEvent.click(screen.getByRole('button', { name }));
const show = (view: string) => press(view);
const options = async () => { await screen.findByRole('option', { name: 'Direção' }); await screen.findByRole('option', { name: 'Laser' }); };
/** Everything on screen is read again, as every 30 seconds. */
const reread = (client: ReturnType<typeof createQueryClient>) => act(async () => { await client.refetchQueries({ type: 'active' }); });

beforeEach(() => {
  fakeDialogs();
  vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true });
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); window.history.replaceState(null, '', '/'); });

describe('contact record', () => {
  it('shows who it is, where they are in the journey, their appointments and conversations', async () => {
    const { dialog } = await open({ [READ]: record({
      card: card({ stage: 'PRIMEIRA_CONSULTA_MARCADA', owner: 'staff-2', owner_name: 'Direção' }),
      appointments: [{ id: 'a-1', starts_at: '2026-09-25T09:00:00Z', service_name: 'Consulta de avaliação', state: 'CONFIRMED' }],
      conversations: [{ id: 'c-1', provider: 'WHATSAPP', handle: 'Ana WA', waiting_on: 'CLINIC' }],
    }) });
    await options();

    expect(within(dialog).getByText('Consulta de avaliação · Instagram')).toBeInTheDocument();
    expect(screen.getByLabelText('Etapa da jornada')).toHaveDisplayValue('1ª consulta marcada');
    expect(screen.getByLabelText('Responsável')).toHaveDisplayValue('Direção');
    expect(screen.getByLabelText('Interesse')).toHaveDisplayValue('Consulta de avaliação');
    const shown = Object.fromEntries([...dialog.querySelectorAll('dt')].map((term) => [term.textContent, term.nextElementSibling?.textContent]));
    expect(shown).toEqual({
      Telefone: '+351910000001', 'E-mail': 'Não indicado', Morada: 'Rua Fictícia 1', 'Cartão de cidadão': 'Guardado',
      Entrada: '20/09/2026', Campanha: 'Verão', 'Última atividade': 'Há 5 min',
    });
    expect(within(dialog).getByText('25/09/2026, 10:00')).toBeInTheDocument();
    expect(within(dialog).getByText('Consulta de avaliação · Confirmado')).toBeInTheDocument();
    expect(within(dialog).getByText('WhatsApp')).toBeInTheDocument();
    expect(within(dialog).getByText('Ana WA · Aguarda clínica')).toBeInTheDocument();
  });

  const known = { [READ]: record({
    appointments: [{ id: 'a-1', starts_at: '2026-09-25T09:00:00Z', service_name: 'Consulta de avaliação', state: 'CONFIRMED' }],
    conversations: [{ id: 'c-1', provider: 'WHATSAPP', handle: 'Ana WA', waiting_on: 'CLINIC' }],
  }) };

  it('leads to the agenda and to Mensagens, and leaves another tab to the browser', async () => {
    const { dialog } = await open(known);
    const appointment = screen.getByRole('link', { name: 'Ver na agenda: 25/09/2026, 10:00' });
    const conversation = screen.getByRole('link', { name: 'Abrir conversa: WhatsApp, Ana WA' });
    expect(appointment).toHaveAttribute('href', '#agenda/2026-09/a-1');
    expect(conversation).toHaveAttribute('href', '#mensagens/c-1');

    for (const key of ['ctrlKey', 'metaKey', 'shiftKey', 'altKey']) expect(fireEvent.click(appointment, { [key]: true })).toBe(true);
    expect(dialog).toBeInTheDocument();
    expect(fireEvent.click(conversation)).toBe(false); // the app goes there, once the dialog is gone
    expect(dialog).not.toBeInTheDocument();
    expect(window.location.hash).toBe('#mensagens/c-1');
  });

  it('asks before a link leaves something typed behind', async () => {
    const { dialog } = await open(known);
    show('Tarefas e notas');
    choose('Nova nota', 'Prefere a tarde.');
    show('Resumo');
    const link = screen.getByRole('link', { name: 'Abrir conversa: WhatsApp, Ana WA' });
    fireEvent.click(link);
    press('Continuar a editar');
    expect(window.location.hash).toBe('');

    fireEvent.click(link);
    press('Descartar alterações');
    expect(dialog).not.toBeInTheDocument();
    expect(window.location.hash).toBe('#mensagens/c-1');
  });

  it('keeps showing an owner and an interest that can no longer be chosen', async () => {
    await open({ [READ]: record({ card: card({ owner: 'gone', owner_name: 'Antiga', service_of_interest: { id: 'old', code: 'old', label: 'Serviço antigo' } }) }) });
    await options();

    expect(screen.getByLabelText('Responsável')).toHaveDisplayValue('Antiga');
    expect(screen.getByLabelText('Interesse')).toHaveDisplayValue('Serviço antigo');
  });

  it('says that it is loading, then what failed, and tries again', async () => {
    const { api, dialog } = await open({ [READ]: failure(500, 'server_error', 'Erro.') }, 'Contacto');

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Não foi possível carregar o contacto.');
    api.answers[READ] = record();
    press('Tentar novamente');
    expect(await screen.findByRole('dialog', { name: 'Ana Fictícia' })).toBeInTheDocument();
  });

  it.each([[401, 'Inicie sessão para continuar.'], [403, 'Não tem permissão para esta ação.'], [404, 'Este contacto não existe.']])(
    'says why it is not shown on a %i', async (status, message) => {
      const { dialog } = await open({ [READ]: failure(status, 'refused', status === 404 ? 'Não encontrado.' : message) }, 'Contacto');

      expect(await within(dialog).findByRole('alert')).toHaveTextContent(message);
    });

  it('keeps what it shows when a refresh fails, and says that it may be old', async () => {
    const { api, client } = await open();
    api.answers[READ] = failure(503, 'unavailable', 'Indisponível.');
    await reread(client);

    expect(await screen.findByText(/pode estar desatualizado/)).toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Ana Fictícia' })).toBeInTheDocument();
  });

  it('hides everyone when the session ends, and still has what was being written once it is back', async () => {
    const { api, client } = await open();
    show('Tarefas e notas');
    await screen.findByText('Sem notas.');
    choose('Nova nota', 'Prefere a tarde.');
    api.answers[READ] = failure(401, 'not_authenticated', 'Inicie sessão para continuar.');
    await reread(client);

    expect(await screen.findByRole('dialog', { name: 'Contacto' })).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('Inicie sessão para continuar.');
    expect(screen.getByLabelText('Nova nota')).not.toBeVisible();
    api.answers[READ] = record();
    press('Tentar novamente');
    expect(await screen.findByRole('dialog', { name: 'Ana Fictícia' })).toBeInTheDocument();
    expect(screen.getByLabelText('Nova nota')).toBeVisible();
    expect(screen.getByLabelText('Nova nota')).toHaveValue('Prefere a tarde.');
  });

  it('works on the contact that stayed when the link is from before a merge', async () => {
    const { api } = await open({
      [READ]: record({ contact: contact({ id: 'contact-9' }), card: card({ contact: 'contact-9' }) }),
      'GET /contacts/contact-9/notes': pageOf([]), 'POST /contacts/contact-9/notes': { id: 'note-1' },
    });
    show('Tarefas e notas');
    await screen.findByText('Sem notas.');
    fireEvent.change(screen.getByLabelText('Nova nota'), { target: { value: 'Prefere a tarde.' } });
    press('Adicionar nota');

    await waitFor(() => expect(api.to('POST /contacts/contact-9/notes')).toHaveLength(1));
    expect(api.to('GET /follow-ups')[0].query.contact).toBe('contact-9');
  });
});

describe('journey of a contact', () => {
  it('saves only what changed, one after the other, each on the version before it', async () => {
    let saved = card();
    const { api } = await open({
      [READ]: () => record({ card: saved }),
      [PATCH]: ({ body }) => (saved = card({ ...saved, version: saved.version + 1, ...('owner' in (body as object) ? { owner: 'staff-2', owner_name: 'Direção' } : { service_of_interest: null }) })),
      [MOVE]: () => (saved = card({ ...saved, version: saved.version + 1, stage: 'ACOMPANHAMENTO' })),
    });
    await options();
    choose('Responsável', 'staff-2');
    choose('Interesse', '');
    choose('Etapa da jornada', 'ACOMPANHAMENTO');
    press('Guardar alterações');

    expect(await screen.findByText('Alterações guardadas.')).toBeInTheDocument();
    expect(api.to(PATCH).map((call) => call.body)).toEqual([{ version: 1, owner: 'staff-2' }, { version: 2, service_of_interest: null }]);
    expect(api.to(MOVE).map((call) => call.body)).toEqual([{ version: 3, to_stage: 'ACOMPANHAMENTO', reason: '' }]);
    expect(screen.getByLabelText('Etapa da jornada')).toHaveValue('ACOMPANHAMENTO');
    expect(screen.getByRole('button', { name: 'Guardar alterações' })).toHaveAttribute('aria-disabled', 'true');
  });

  it('is sent once, however often the button is pressed, and stays open meanwhile', async () => {
    const [waiting, answer] = later();
    const { api } = await open({ [MOVE]: waiting });
    choose('Etapa da jornada', 'PENDENCIA');
    const button = screen.getByRole('button', { name: 'Guardar alterações' });
    act(() => { button.click(); button.click(); });

    expect(await screen.findByRole('button', { name: 'A guardar…' })).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByRole('button', { name: 'Fechar janela' })).toBeDisabled();
    api.answers[READ] = record({ card: card({ stage: 'PENDENCIA', version: 2 }) });
    await answer(card({ stage: 'PENDENCIA', version: 2 }));
    await screen.findByText('Alterações guardadas.');
    expect(api.to(MOVE)).toHaveLength(1);
  });

  it('gives the focus back when saving is over', async () => {
    const [waiting, answer] = later();
    const { api } = await open({ [MOVE]: waiting });
    choose('Etapa da jornada', 'PENDENCIA');
    const field = screen.getByLabelText('Etapa da jornada');
    field.focus();
    fireEvent.submit(field.closest('form')!);
    await screen.findByRole('button', { name: 'A guardar…' });
    field.blur(); // as browsers do with a field that gets disabled
    api.answers[READ] = record({ card: card({ stage: 'PENDENCIA', version: 2 }) });
    await answer(card({ stage: 'PENDENCIA', version: 2 }));

    await screen.findByText('Alterações guardadas.');
    expect(field).toHaveFocus();
  });

  it('asks why someone gave up', async () => {
    const { api } = await open({ [MOVE]: card({ stage: 'DESISTIU', withdrawal_reason: 'Adiou.', version: 2 }) });
    choose('Etapa da jornada', 'DESISTIU');
    press('Guardar alterações');
    expect(screen.getByLabelText('Motivo')).toHaveAccessibleDescription('Indique o motivo.');
    expect(screen.getByLabelText('Motivo')).toHaveFocus();
    expect(api.to(MOVE)).toHaveLength(0);

    choose('Motivo', 'Adiou.');
    api.answers[READ] = record({ card: card({ stage: 'DESISTIU', withdrawal_reason: 'Adiou.', version: 2 }) });
    press('Guardar alterações');
    expect(await screen.findByText('Alterações guardadas.')).toBeInTheDocument();
    expect(api.to(MOVE)[0].body).toEqual({ version: 1, to_stage: 'DESISTIU', reason: 'Adiou.' });
    expect(await screen.findByText('Motivo: Adiou.')).toBeInTheDocument();
  });

  it('shows what a colleague saved meanwhile and saves over it only when asked again', async () => {
    const { api } = await open({ [MOVE]: failure(409, 'conflict', 'O registo foi alterado entretanto.') });
    choose('Etapa da jornada', 'ACOMPANHAMENTO');
    api.answers[READ] = record({ card: card({ stage: 'PENDENCIA', version: 2 }) });
    press('Guardar alterações');

    expect(await screen.findByRole('alert')).toHaveTextContent('Alguém alterou estes dados entretanto. Reveja-os e tente novamente.');
    expect(screen.getByLabelText('Etapa da jornada')).toHaveValue('ACOMPANHAMENTO');
    expect(screen.getByLabelText('Etapa da jornada')).toHaveAccessibleDescription('Alterado entretanto para: Pendência');
    api.answers[MOVE] = card({ stage: 'ACOMPANHAMENTO', version: 3 });
    press('Guardar alterações');
    expect(await screen.findByText('Alterações guardadas.')).toBeInTheDocument();
    expect(api.to(MOVE)[1].body).toMatchObject({ version: 2 });
  });

  it("does not take a colleague's reason for the one given here", async () => {
    const { api } = await open({ [MOVE]: failure(409, 'conflict', 'O registo foi alterado entretanto.') });
    choose('Etapa da jornada', 'DESISTIU');
    choose('Motivo', 'Sem horário.');
    api.answers[READ] = record({ card: card({ stage: 'DESISTIU', withdrawal_reason: 'Preço.', version: 2 }) });
    press('Guardar alterações');

    expect(await screen.findByRole('alert')).toHaveTextContent('Alguém alterou estes dados entretanto.');
    expect(screen.getByText('Motivo: Preço.')).toBeInTheDocument();
    expect(screen.queryByText('Alterações guardadas.')).not.toBeInTheDocument();
  });

  it('follows a colleague where nothing was changed here', async () => {
    const { api, client } = await open();
    choose('Etapa da jornada', 'PENDENCIA');
    api.answers[READ] = record({ card: card({ owner: 'staff-2', owner_name: 'Direção', version: 2 }) });
    await options();
    await reread(client);

    await waitFor(() => expect(screen.getByLabelText('Responsável')).toHaveValue('staff-2'));
    expect(screen.getByLabelText('Etapa da jornada')).toHaveValue('PENDENCIA');
    expect(screen.queryByText(/Alterado entretanto/)).not.toBeInTheDocument();
  });

  it('finds out by itself that a change whose answer was lost is saved', async () => {
    const { api } = await open({ [MOVE]: () => { throw new TypeError('Resposta perdida'); } });
    choose('Etapa da jornada', 'PENDENCIA');
    api.answers[READ] = record({ card: card({ stage: 'PENDENCIA', version: 2 }) });
    press('Guardar alterações');

    expect(await screen.findByText('Alterações guardadas.')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('says so when a change whose answer was lost is not saved', async () => {
    const { api } = await open({ [MOVE]: () => { throw new TypeError('Pedido perdido'); } });
    choose('Etapa da jornada', 'PENDENCIA');
    press('Guardar alterações');

    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível confirmar se ficou guardado. Tente novamente.');
    api.answers[MOVE] = card({ stage: 'PENDENCIA', version: 2 });
    press('Guardar alterações');
    expect(await screen.findByText('Alterações guardadas.')).toBeInTheDocument();
  });

  it('keeps a choice that was taken away meanwhile, until staff choose another', async () => {
    const { api, client } = await open();
    await options();
    choose('Responsável', 'staff-2');
    choose('Interesse', 'service-2');
    Object.assign(api.answers, { 'GET /staff': [staff[0]], 'GET /services': [services[0]] });
    await reread(client);

    await waitFor(() => expect(screen.getByLabelText('Responsável')).toHaveDisplayValue('Direção (já não disponível)'));
    expect(screen.getByLabelText('Interesse')).toHaveDisplayValue('Laser (já não disponível)');
    choose('Responsável', '');
    choose('Interesse', 'service-1');
    expect(screen.queryByRole('option', { name: /já não disponível/ })).not.toBeInTheDocument();
  });

  it('can save the rest when the team or the services do not load', async () => {
    const { api } = await open({ 'GET /staff': failure(500, 'server_error', 'Erro.'), 'GET /services': failure(500, 'server_error', 'Erro.'), [MOVE]: card({ stage: 'PENDENCIA', version: 2 }) });

    expect(await screen.findByText(/Não foi possível carregar a equipa/)).toBeInTheDocument();
    expect(await screen.findByText(/Não foi possível carregar os serviços/)).toBeInTheDocument();
    choose('Etapa da jornada', 'PENDENCIA');
    press('Guardar alterações');
    await waitFor(() => expect(api.to(MOVE)).toHaveLength(1));
  });
});

describe('details of a contact', () => {
  const EDIT = 'PATCH /contacts/contact-1', CARD = 'POST /contacts/contact-1/citizen-card';
  const admin = { 'GET /me': { id: 'staff-2', username: 'direcao', display_name: 'Direção', role: 'ADMIN' } };

  it('saves only the fields that changed, and an emptied one as none', async () => {
    const { api } = await open({ [EDIT]: contact({ display_name: 'Ana Nova', phone: null, version: 2 }) });
    press('Editar dados');
    expect(screen.getByLabelText('Nome')).toHaveFocus();
    choose('Nome', 'Ana Nova');
    choose('Telefone', '');
    api.answers[READ] = record({ contact: contact({ display_name: 'Ana Nova', phone: null, version: 2 }) });
    press('Guardar dados');

    expect(await screen.findByText('Dados guardados.')).toBeInTheDocument();
    expect(api.to(EDIT)[0].body).toEqual({ version: 1, display_name: 'Ana Nova', phone: null });
    expect(screen.getByRole('dialog', { name: 'Ana Nova' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Editar dados' })).toHaveFocus();
  });

  it('says what is wrong beside the field and keeps what was typed', async () => {
    const { api } = await open({ [EDIT]: failure(400, 'validation_error', 'Alguns campos não são válidos.', { phone: ['Número de telefone inválido.'] }) });
    press('Editar dados');
    choose('Telefone', '12');
    press('Guardar dados');

    expect(await screen.findByText('Número de telefone inválido.')).toBeInTheDocument();
    expect(screen.getByLabelText('Telefone')).toHaveValue('12');
    choose('Nome', ' ');
    press('Guardar dados');
    expect(screen.getByLabelText('Nome')).toHaveAccessibleDescription('Indique o nome.');
    expect(api.to(EDIT)).toHaveLength(1);
  });

  it.each(['sem telefone', '0001'])('does not take what the server refused for saved (%s)', async (phone) => {
    await open({ [EDIT]: failure(400, 'validation_error', 'Alguns campos não são válidos.', { phone: ['Número de telefone inválido.'] }) });
    press('Editar dados');
    choose('Telefone', phone);
    press('Guardar dados');

    expect(await screen.findByText('Número de telefone inválido.')).toBeInTheDocument();
    expect(screen.getByLabelText('Telefone')).toHaveValue(phone);
  });

  it('finds out that details whose answer was lost are saved, as the server writes them', async () => {
    const { api } = await open({ [EDIT]: () => { throw new TypeError('Resposta perdida'); } });
    press('Editar dados');
    choose('Telefone', '910 000 002');
    choose('E-mail', 'Ana@Exemplo.test');
    api.answers[READ] = record({ contact: contact({ phone: '+351910000002', email: 'ana@exemplo.test', version: 2 }) });
    press('Guardar dados');

    expect(await screen.findByText('Dados guardados.')).toBeInTheDocument();
  });

  it('does not take a name for saved that still has other capital letters', async () => {
    const { api } = await open({ [READ]: record({ contact: contact({ display_name: 'ana fictícia' }) }), [EDIT]: failure(409, 'conflict', 'O registo foi alterado entretanto.') }, 'ana fictícia');
    press('Editar dados');
    choose('Nome', 'Ana Fictícia');
    api.answers[READ] = record({ contact: contact({ display_name: 'ana fictícia', version: 2 }) });
    press('Guardar dados');

    expect(await screen.findByRole('alert')).toHaveTextContent('Alguém alterou estes dados entretanto.');
    expect(screen.getByLabelText('Nome')).toHaveValue('Ana Fictícia');
  });

  it('shows what a colleague changed in the same field', async () => {
    const { api } = await open({ [EDIT]: failure(409, 'conflict', 'O registo foi alterado entretanto.') });
    press('Editar dados');
    choose('Telefone', '910000002');
    api.answers[READ] = record({ contact: contact({ phone: '+351910000003', version: 2 }) });
    press('Guardar dados');

    expect(await screen.findByRole('alert')).toHaveTextContent('Alguém alterou estes dados entretanto. Reveja-os e tente novamente.');
    expect(screen.getByLabelText('Telefone')).toHaveAccessibleDescription('Alterado entretanto para: +351910000003');
    api.answers[EDIT] = contact({ version: 3 });
    press('Guardar dados');
    await screen.findByText('Dados guardados.');
    expect(api.to(EDIT)[1].body).toEqual({ version: 2, phone: '910000002' });
  });

  it('lets only the administration read the citizen card, and change it and the address', async () => {
    await open();
    expect(screen.queryByRole('button', { name: 'Mostrar número' })).not.toBeInTheDocument();
    press('Editar dados');
    expect(screen.queryByLabelText('Morada')).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Cartão de cidadão')).not.toBeInTheDocument();
    cleanup();

    const { api } = await open({ ...admin, [CARD]: { citizen_card: '0000' }, [EDIT]: contact({ version: 2 }) });
    fireEvent.click(await screen.findByRole('button', { name: 'Mostrar número' }));
    expect(await screen.findByText('0000')).toBeInTheDocument();
    press('Ocultar número');
    expect(screen.queryByText('0000')).not.toBeInTheDocument();
    expect(api.to(CARD)).toHaveLength(1);
    press('Editar dados');
    choose('Morada', 'Rua Fictícia 2');
    choose('Cartão de cidadão', '1111');
    press('Guardar dados');
    await screen.findByText('Dados guardados.');
    expect(api.to(EDIT)[0].body).toEqual({ version: 1, address: 'Rua Fictícia 2', citizen_card: '1111' });
  });

  it('can delete the stored citizen card', async () => {
    const { api } = await open({ ...admin, [EDIT]: contact({ has_citizen_card: false, version: 2 }) });
    await screen.findByRole('button', { name: 'Mostrar número' });
    press('Editar dados');
    fireEvent.click(screen.getByLabelText('Apagar o número guardado'));
    press('Guardar dados');

    await screen.findByText('Dados guardados.');
    expect(api.to(EDIT)[0].body).toEqual({ version: 1, citizen_card: null });
  });

  it('asks before leaving the form with changes, and goes back to the contact', async () => {
    await open();
    press('Editar dados');
    press('Cancelar');
    expect(screen.getByRole('button', { name: 'Editar dados' })).toHaveFocus();
    press('Editar dados');
    choose('Nome', 'Outro nome');
    press('Cancelar');
    press('Descartar alterações');

    expect(screen.getByRole('dialog', { name: 'Ana Fictícia' })).toBeInTheDocument();
    press('Editar dados');
    expect(screen.getByLabelText('Nome')).toHaveValue('Ana Fictícia');
  });
});

describe('tasks and notes of a contact', () => {
  const NOTES = 'POST /contacts/contact-1/notes';

  it('shows what is due, who has to act and what is late, and closes a task', async () => {
    const { api } = await open({
      'GET /follow-ups': pageOf([task(), task({ id: 'task-2', title: 'Aguardar resposta', due_at: '2026-09-25T09:00:00Z', waiting_on: 'CONTACT' })]),
      'POST /follow-ups/task-1/complete': task({ state: 'DONE', version: 2 }),
    });
    show('Tarefas e notas');

    const [late, ahead] = (await screen.findAllByRole('listitem'));
    expect(late).toHaveTextContent('Ligar para confirmar');
    expect(late).toHaveTextContent('Em atraso');
    expect(late).toHaveTextContent('23/09/2026, 10:00 · Equipa Receção · Aguarda clínica');
    expect(ahead).not.toHaveTextContent('Em atraso');
    expect(ahead).toHaveTextContent('Aguarda contacto');
    api.answers['GET /follow-ups'] = pageOf([]);
    fireEvent.click(within(late).getByRole('button', { name: 'Concluir: Ligar para confirmar' }));

    expect(await screen.findByText('Tarefa concluída.')).toBeInTheDocument();
    expect(await screen.findByText('Sem tarefas por fazer.')).toBeInTheDocument();
    expect(api.to('POST /follow-ups/task-1/complete')[0].body).toEqual({ version: 1 });
    expect(screen.getByRole('heading', { name: 'Tarefas por fazer' })).toHaveFocus();
  });

  it('adds a task for Lisbon time, and the same one again when its answer is lost', async () => {
    const { api } = await open({ 'POST /follow-ups': () => { throw new TypeError('Resposta perdida'); } });
    await options();
    show('Tarefas e notas');
    press('Adicionar tarefa');
    expect(screen.getByLabelText('O que fazer')).toHaveAccessibleDescription('Indique o que fazer.');
    expect(screen.getByLabelText('Data')).toHaveAccessibleDescription('Indique a data e a hora.');

    choose('O que fazer', 'Ligar de tarde');
    choose('Data', '2026-09-25');
    choose('Hora', '15:00');
    choose('Quem tem de agir', 'CONTACT');
    press('Adicionar tarefa');
    fireEvent.click(await screen.findByRole('button', { name: 'Confirmar o mesmo pedido' }));
    await waitFor(() => expect(api.to('POST /follow-ups')).toHaveLength(2));
    api.answers['POST /follow-ups'] = task();
    fireEvent.click(await screen.findByRole('button', { name: 'Confirmar o mesmo pedido' }));

    expect(await screen.findByText('Tarefa adicionada.')).toBeInTheDocument();
    const sent = api.to('POST /follow-ups').map((call) => call.body as { id: string });
    expect(sent[0]).toEqual({ id: sent[0].id, contact: 'contact-1', title: 'Ligar de tarde', due_at: '2026-09-25T14:00:00.000Z', owner: 'staff-1', waiting_on: 'CONTACT' });
    expect(sent[2]).toEqual(sent[0]);
    expect(screen.getByLabelText('O que fazer')).toHaveValue('');
    expect(screen.getByRole('button', { name: 'Adicionar tarefa' })).toBeInTheDocument();
  });

  it('asks who looks after a task when it is not known who is signed in', async () => {
    const { api } = await open({ 'GET /me': failure(500, 'server_error', 'Erro.'), 'POST /follow-ups': task() });
    await options();
    show('Tarefas e notas');
    expect(screen.getByLabelText('Responsável pela tarefa')).toHaveDisplayValue('Escolher…');
    choose('O que fazer', 'Ligar');
    choose('Data', '2026-09-25');
    choose('Hora', '15:00');
    press('Adicionar tarefa');
    expect(screen.getByLabelText('Responsável pela tarefa')).toHaveAccessibleDescription('Escolha quem fica responsável.');
    expect(screen.getByLabelText('Responsável pela tarefa')).toHaveFocus();
    expect(api.to('POST /follow-ups')).toHaveLength(0);

    choose('Responsável pela tarefa', 'staff-1');
    press('Adicionar tarefa');
    expect(await screen.findByText('Tarefa adicionada.')).toBeInTheDocument();
    expect(api.to('POST /follow-ups')[0].body).toMatchObject({ owner: 'staff-1' });
  });

  it('says when the owner chosen for a task left the team meanwhile', async () => {
    const { api, client } = await open();
    await options();
    show('Tarefas e notas');
    choose('Responsável pela tarefa', 'staff-2');
    api.answers['GET /staff'] = [staff[0]];
    await reread(client);

    await waitFor(() => expect(screen.getByLabelText('Responsável pela tarefa')).toHaveDisplayValue('Direção (já não disponível)'));
  });

  it('adds a note and shows the newest first, with who wrote it', async () => {
    const note = { id: 'note-1', body: 'Prefere a tarde.\nLigar depois das 15h.', author: 'staff-1', author_name: 'Equipa Receção', created_at: '2026-09-24T08:30:00Z' };
    const { api } = await open({ [NOTES]: note });
    show('Tarefas e notas');
    await screen.findByText('Sem notas.');
    press('Adicionar nota');
    expect(screen.getByLabelText('Nova nota')).toHaveAccessibleDescription('Escreva a nota.');
    choose('Nova nota', note.body);
    api.answers['GET /contacts/contact-1/notes'] = pageOf([note]);
    press('Adicionar nota');

    expect(await screen.findByText('Nota adicionada.')).toBeInTheDocument();
    expect(await screen.findByText(/Ligar depois das 15h/)).toBeInTheDocument();
    expect(screen.getByText('24/09/2026, 09:30 · Equipa Receção')).toBeInTheDocument();
    expect(api.to(NOTES)[0].body).toEqual({ id: expect.any(String), body: note.body });
    expect(screen.getByLabelText('Nova nota')).toHaveValue('');
  });

  it('says what failed to load and tries again', async () => {
    const { api } = await open({ 'GET /follow-ups': failure(500, 'server_error', 'Erro.') });
    show('Tarefas e notas');
    expect(await screen.findByText('Não foi possível carregar as tarefas.')).toBeInTheDocument();
    api.answers['GET /follow-ups'] = pageOf([task()]);
    press('Tentar novamente');
    expect(await screen.findByText('Ligar para confirmar')).toBeInTheDocument();
  });

  it('keeps a task that a colleague changed, and says so', async () => {
    const { api } = await open({ 'GET /follow-ups': pageOf([task()]), 'POST /follow-ups/task-1/complete': failure(409, 'conflict', 'O registo foi alterado entretanto.') });
    show('Tarefas e notas');
    fireEvent.click(await screen.findByRole('button', { name: 'Concluir: Ligar para confirmar' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Alguém alterou estes dados entretanto. Reveja-os e tente novamente.');
    expect(api.to('POST /follow-ups/task-1/complete')).toHaveLength(1);
  });
});

describe('history of a contact', () => {
  const step = (changes: object) => ({ id: Math.random().toString(), from_stage: null, to_stage: 'NOVO_CONTACTO', source: 'MANUAL', actor: null, actor_name: null, reason: '', occurred_at: '2026-09-24T08:00:00Z', ...changes });

  it('says from where to where, who, when and why, and names merges', async () => {
    await open({ 'GET /journey/cards/card-1/history': [
      step({ from_stage: 'PENDENCIA', to_stage: 'PENDENCIA', source: 'MERGE', actor_name: 'Direção' }),
      step({ from_stage: 'NOVO_CONTACTO', to_stage: 'DESISTIU', actor_name: 'Equipa Receção', reason: 'Adiou.' }),
      step({ source: 'LEAD_INTAKE' }),
    ] });
    show('Histórico');

    const steps = (await screen.findAllByRole('listitem')).map((item) => item.textContent);
    expect(steps).toEqual([
      'Pendência24/09/2026, 09:00 · Fusão de contactos · Direção',
      'Novo contacto → Desistiu24/09/2026, 09:00 · Equipa ReceçãoMotivo: Adiou.',
      'Novo contacto24/09/2026, 09:00 · Entrada de lead',
    ]);
  });

  it.each(['NEW_CODE', '__proto__', 'constructor'])('shows a code it does not know (%s) as unknown', async (code) => {
    await open({
      [READ]: record({ appointments: [{ id: 'a-1', starts_at: '2026-09-25T09:00:00Z', service_name: null, state: code }] }),
      'GET /journey/cards/card-1/history': [step({ to_stage: code, source: code })],
    });
    expect(screen.getByText('Consulta · Estado desconhecido')).toBeInTheDocument();
    show('Histórico');

    expect(await screen.findByRole('listitem')).toHaveTextContent('Etapa desconhecida24/09/2026, 09:00 · Origem desconhecida');
  });
});

describe('leaving the contact record', () => {
  it('keeps what was typed when staff look at another view', async () => {
    await open();
    choose('Etapa da jornada', 'PENDENCIA');
    show('Tarefas e notas');
    fireEvent.change(await screen.findByLabelText('Nova nota'), { target: { value: 'A meio' } });
    show('Resumo');
    expect(screen.getByLabelText('Etapa da jornada')).toHaveValue('PENDENCIA');
    show('Tarefas e notas');
    expect(screen.getByLabelText('Nova nota')).toHaveValue('A meio');
  });

  it('asks before losing any of it, and gives the focus back', async () => {
    const { trigger } = await open();
    show('Tarefas e notas');
    fireEvent.change(await screen.findByLabelText('Nova nota'), { target: { value: 'A meio' } });
    show('Resumo');
    press('Fechar janela');
    expect(screen.getByText('Existem alterações por guardar.')).toBeInTheDocument();
    press('Descartar alterações');

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it('closes at once when nothing was changed', async () => {
    await open();
    press('Fechar janela');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});
