import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { failure, fakeApi, fakeDialogs, later } from '../test/fakeApi';
import CampaignsPage from './CampaignsPage';

const account = (changes: object = {}) => ({ account_id: '9001', name: 'Clínica fictícia', currency: 'EUR', active: true, min_daily_budget_cents: 100, ...changes });
const campaign = (changes: object = {}) => ({
  external_campaign_id: '2385', name: 'Verão', objective: 'OUTCOME_LEADS', status: 'ACTIVE', delivery: 'ACTIVE', daily_budget_cents: 1000, lifetime_budget_cents: null,
  created_at: '2026-09-01T09:00:00Z', version: 'v1', ...changes,
});
const list = (...campaigns: object[]) => ({ account: account(), campaigns });
const SUMMARY = 'GET /campaigns/summary', METRICS = 'GET /campaigns/ads/metrics', ADS = 'GET /campaigns/ads', CREATE = 'POST /campaigns/ads', CHANGE = 'PATCH /campaigns/ads/2385';
const lost = () => failure(503, 'outcome_unknown', 'Não foi possível confirmar o resultado.');

async function open(answers: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({ [SUMMARY]: [], [ADS]: list(campaign()), ...answers });
  const client = createQueryClient();
  render(<ApiProvider client={client}><main id="main" tabIndex={-1}><CampaignsPage /></main></ApiProvider>);
  fireEvent.click(screen.getByRole('button', { name: 'Anúncios na Meta' }));
  return { api, client };
}
const press = (name: string | RegExp, inside?: HTMLElement) => fireEvent.click((inside ? within(inside) : screen).getByRole('button', { name }));
const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const row = (name: RegExp) => screen.getByRole('row', { name });
const cells = (name: RegExp) => within(row(name)).getAllByRole('cell').slice(0, 4).map((cell) => cell.textContent);
async function ask(action: string, name = 'Verão') {
  const button = await screen.findByRole('button', { name: `${action} ${name}` });
  button.focus();
  fireEvent.click(button);
  return screen.getByRole('dialog');
}
async function newCampaign(answers: Parameters<typeof fakeApi>[0] = {}) {
  const opened = await open(answers);
  fireEvent.click(await screen.findByRole('button', { name: 'Nova campanha' }));
  return { ...opened, dialog: screen.getByRole('dialog', { name: 'Nova campanha' }) };
}

beforeEach(() => { fakeDialogs(); vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true }); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('campaigns on Meta', () => {
  it('says in words what each one is for, how it is and what it may spend', async () => {
    await open({ [ADS]: list(
      campaign(),
      campaign({ external_campaign_id: '2', name: 'Outono', objective: 'OUTCOME_TRAFFIC', status: 'PAUSED', delivery: 'PAUSED', daily_budget_cents: null, lifetime_budget_cents: 30050 }),
      campaign({ external_campaign_id: '3', name: 'Laser', objective: 'OUTCOME_SALES', delivery: 'WITH_ISSUES', daily_budget_cents: null }),
      campaign({ external_campaign_id: '4', name: 'Pele', delivery: 'IN_PROCESS' }),
      campaign({ external_campaign_id: '5', name: 'Natal', delivery: 'PAUSED' }),
    ) });

    await screen.findByRole('table', { name: 'Campanhas na Meta' });
    expect(screen.getByText('5 campanhas')).toBeInTheDocument();
    expect(cells(/Verão/)).toEqual(['Verão', 'Contactos', 'Ativa', '10,00\u00a0€ por dia']);
    expect(cells(/Outono/)).toEqual(['Outono', 'Tráfego', 'Em pausa', '300,50\u00a0€ no total']);
    expect(cells(/Laser/)).toEqual(['Laser', 'Vendas', 'Com problemas', 'Nos conjuntos de anúncios']);
    expect(cells(/Pele/)).toEqual(['Pele', 'Contactos', 'Em processamento', '10,00\u00a0€ por dia']);
    expect(cells(/Natal/)[2]).toBe('Em pausa');
    expect(within(row(/Outono/)).getByRole('button', { name: 'Retomar Outono' })).toBeInTheDocument();
    expect(within(row(/Laser/)).getByRole('link', { name: 'Abrir Laser no Gestor de anúncios' }))
      .toHaveAttribute('href', 'https://adsmanager.facebook.com/adsmanager/manage/campaigns?act=9001&selected_campaign_ids=3');
    expect(screen.getByRole('link', { name: 'Abrir o Gestor de anúncios ↗' })).toHaveAttribute('href', 'https://adsmanager.facebook.com/adsmanager/manage/campaigns?act=9001');
    for (const link of screen.getAllByRole('link')) expect(link).toHaveAttribute('target', '_blank');
  });

  it.each(['NEW_CODE', '__proto__', 'constructor'])('says that it does not know a code (%s), and offers nothing for a state it does not know', async (code) => {
    await open({ [ADS]: list(campaign({ objective: code, delivery: code }), campaign({ external_campaign_id: '2', name: 'Outono', status: code })) });

    await screen.findByRole('table');
    expect(cells(/Verão/).slice(1, 3)).toEqual(['Outro objetivo', 'Estado desconhecido']);
    expect(cells(/Outono/)[2]).toBe('Estado desconhecido');
    expect(screen.queryByRole('button', { name: /^(Pausar|Retomar) Outono/ })).not.toBeInTheDocument();
  });

  it('leaves Meta alone until somebody wants to see it, and then asks again only after a minute', async () => {
    const api = fakeApi({ [SUMMARY]: [], [ADS]: list(campaign()) });
    render(<ApiProvider client={createQueryClient()}><CampaignsPage /></ApiProvider>);
    await screen.findByText('Ninguém chegou neste período.');
    expect(api.to(ADS)).toHaveLength(0);

    press('Anúncios na Meta');
    await screen.findByRole('row', { name: /Verão/ });
    act(() => { window.dispatchEvent(new Event('focus')); });
    await act(async () => { await vi.advanceTimersByTimeAsync(61_000); });
    expect(api.to(ADS)).toHaveLength(1);
    api.answers[ADS] = list(campaign({ name: 'Verão 2026' }));
    act(() => { window.dispatchEvent(new Event('focus')); });
    expect(await screen.findByRole('row', { name: /Verão 2026/ })).toBeInTheDocument();
    expect(api.to(ADS)).toHaveLength(2);
  });

  it('says why there is nothing to see, and the numbers of the clinic still work', async () => {
    const { api } = await open({ [ADS]: failure(400, 'meta_not_configured', 'A ligação aos anúncios da Meta não está configurada. Contacte a administração.') });

    expect(await screen.findByRole('alert')).toHaveTextContent('A ligação aos anúncios da Meta não está configurada. Contacte a administração.');
    expect(screen.queryByRole('button', { name: 'Nova campanha' })).not.toBeInTheDocument();
    press('Contactos por campanha');
    expect(await screen.findByText('Ninguém chegou neste período.')).toBeInTheDocument();
    api.answers[ADS] = failure(500, 'server_error', 'Erro.');
    press('Anúncios na Meta');
    expect(await screen.findByText('Não foi possível carregar as campanhas da Meta.')).toBeInTheDocument();
    api.answers[ADS] = list();
    press('Tentar novamente');
    expect(await screen.findByText('Ainda não há campanhas na Meta.')).toBeInTheDocument();
  });

  it('warns that nothing is shown while the account is off', async () => {
    await open({ [ADS]: { ...list(campaign()), account: account({ active: false }) } });

    expect(await screen.findByText('A conta de anúncios está desativada na Meta: nenhuma campanha aparece a ninguém. Veja porquê no Gestor de anúncios.')).toBeInTheDocument();
  });

  it('gives the text that tells which ad a contact came from', async () => {
    await open();

    expect(await screen.findByText('utm_source=meta&utm_medium=paid&utm_campaign={{campaign.id}}')).toBeInTheDocument();
  });
});

describe('new campaign', () => {
  it('is made once, paused, and says that it still needs an ad', async () => {
    const [waiting, answer] = later();
    const { api, dialog } = await newCampaign({ [CREATE]: waiting });
    type('Nome', ' Outono ');
    type('Objetivo', 'OUTCOME_TRAFFIC');
    type('Orçamento por dia', '12,5');
    expect(dialog).toHaveTextContent('Em média por dia, no máximo 87,50 € por semana.');
    const button = within(dialog).getByRole('button', { name: 'Criar campanha' });
    fireEvent.click(button); fireEvent.click(button);
    expect(await within(dialog).findByRole('button', { name: 'A criar…' })).toBeInTheDocument();
    await answer(campaign({ external_campaign_id: '77', name: 'Outono', objective: 'OUTCOME_TRAFFIC', status: 'PAUSED', delivery: 'PAUSED', daily_budget_cents: 1250 }));

    expect(await screen.findByText(/Campanha criada, em pausa/)).toBeInTheDocument();
    expect(api.to(CREATE).map((call) => call.body)).toEqual([{ id: expect.any(String), name: 'Outono', objective: 'OUTCOME_TRAFFIC', daily_budget_cents: 1250 }]);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Criar o anúncio no Gestor de anúncios ↗' })).toHaveAttribute('href', expect.stringContaining('selected_campaign_ids=77'));
    expect(cells(/Outono/)).toEqual(['Outono', 'Tráfego', 'Em pausa', '12,50\u00a0€ por dia']);
    // Meta said what it has, so nobody has to ask again.
    expect(api.to(ADS)).toHaveLength(1);
  });

  it.each([
    ['', 'Indique o orçamento.'], ['dez', 'Escreva um valor como 10 ou 10,50.'], ['1.000', 'Escreva um valor como 10 ou 10,50.'],
    ['10,505', 'Escreva um valor como 10 ou 10,50.'], ['-5', 'Escreva um valor como 10 ou 10,50.'], ['0,99', 'O mínimo é 1,00\u00a0€.'],
  ])('asks for a clear amount instead of guessing (%s)', async (written, says) => {
    const { api } = await newCampaign();
    type('Nome', 'Outono');
    type('Orçamento por dia', written);
    press('Criar campanha');

    expect(screen.getByLabelText('Orçamento por dia')).toHaveAccessibleDescription(expect.stringContaining(says));
    expect(screen.getByLabelText('Orçamento por dia')).toHaveFocus();
    expect(api.to(CREATE)).toHaveLength(0);
  });

  it.each([['1 000', 100_000], ['1000,00', 100_000], ['10.5', 1050], ['0010', 1000]])('understands %s', async (written, cents) => {
    const { api } = await newCampaign({ [CREATE]: campaign() });
    type('Nome', 'Outono');
    type('Orçamento por dia', written);
    press('Criar campanha');

    await waitFor(() => expect(api.to(CREATE)[0]?.body).toMatchObject({ daily_budget_cents: cents }));
  });

  it('needs a name', async () => {
    const { api } = await newCampaign();
    type('Orçamento por dia', '10');
    press('Criar campanha');

    expect(screen.getByLabelText('Nome')).toHaveAccessibleDescription('Indique o nome.');
    expect(screen.getByLabelText('Nome')).toHaveFocus();
    expect(api.to(CREATE)).toHaveLength(0);
  });

  it("explains what Meta refuses beside the field, in Meta's words, and can be sent again", async () => {
    const { api } = await newCampaign({ [CREATE]: failure(400, 'validation_error', 'Alguns campos não são válidos.', { daily_budget_cents: ['O orçamento é demasiado baixo.'] }) });
    type('Nome', 'Outono');
    type('Orçamento por dia', '2');
    press('Criar campanha');

    await waitFor(() => expect(screen.getByLabelText('Orçamento por dia')).toHaveAccessibleDescription(expect.stringContaining('O orçamento é demasiado baixo.')));
    expect(screen.getByLabelText('Nome')).toHaveValue('Outono');
    api.answers[CREATE] = campaign({ external_campaign_id: '77', name: 'Outono' });
    type('Orçamento por dia', '5');
    press('Criar campanha');
    expect(await screen.findByText(/Campanha criada/)).toBeInTheDocument();
    const [first, second] = api.to(CREATE).map((call) => call.body as { id: string });
    expect(second.id).not.toBe(first.id);
  });

  it.each([
    ['ads_throttled', 'A Meta recebeu demasiados pedidos e não fez nada.'], ['ads_rejected', 'A Meta recusou este nome.'],
  ])('is the same campaign when its answer was lost, whatever Meta says next (%s)', async (code, says) => {
    const { api, dialog } = await newCampaign({ [CREATE]: lost() });
    type('Nome', 'Outono');
    type('Orçamento por dia', '10');
    press('Criar campanha');
    const confirm = await within(dialog).findByRole('button', { name: 'Confirmar o mesmo pedido' });
    expect(screen.getByLabelText('Nome')).toBeDisabled();

    api.answers[CREATE] = failure(400, code, says);
    fireEvent.click(confirm);
    expect(await within(dialog).findByText(says)).toBeInTheDocument();
    api.answers[CREATE] = campaign({ external_campaign_id: '77', name: 'Outono' });
    fireEvent.click(await within(dialog).findByRole('button', { name: 'Confirmar o mesmo pedido' }));
    expect(await screen.findByText(/Campanha criada/)).toBeInTheDocument();
    const [first, ...others] = api.to(CREATE).map((call) => call.body);
    expect(others).toEqual([first, first]);
  });

  it('can be corrected when Meta names what is wrong, because then nothing was made', async () => {
    const { api, dialog } = await newCampaign({ [CREATE]: lost() });
    type('Nome', 'Outono');
    type('Orçamento por dia', '10');
    press('Criar campanha');
    const confirm = await within(dialog).findByRole('button', { name: 'Confirmar o mesmo pedido' });
    api.answers[CREATE] = failure(400, 'validation_error', 'Alguns campos não são válidos.', { daily_budget_cents: ['O orçamento é demasiado baixo.'] });
    fireEvent.click(confirm);

    expect(await within(dialog).findByText('O orçamento é demasiado baixo.')).toBeInTheDocument();
    type('Orçamento por dia', '20');
    api.answers[CREATE] = campaign({ external_campaign_id: '77', name: 'Outono' });
    press('Criar campanha');
    expect(await screen.findByText(/Campanha criada/)).toBeInTheDocument();
    const [first, second, third] = api.to(CREATE).map((call) => call.body as { id: string; daily_budget_cents: number });
    expect(second).toEqual(first);
    expect(third.daily_budget_cents).toBe(2000);
    expect(third.id).not.toBe(first.id);
  });

  it('warns before leaving while it may be there already', async () => {
    const { dialog } = await newCampaign({ [CREATE]: lost() });
    type('Nome', 'Outono');
    type('Orçamento por dia', '10');
    press('Criar campanha');
    await within(dialog).findByRole('button', { name: 'Confirmar o mesmo pedido' });
    press('Cancelar', dialog);

    expect(within(dialog).getByText(/A campanha pode já ter sido criada, em pausa/)).toBeInTheDocument();
  });

  it('is shown as it is on Meta now, when it was changed there before it was confirmed', async () => {
    const { api, dialog } = await newCampaign({ [CREATE]: lost() });
    type('Nome', 'Outono');
    type('Orçamento por dia', '10');
    press('Criar campanha');
    const confirm = await within(dialog).findByRole('button', { name: 'Confirmar o mesmo pedido' });
    api.answers[CREATE] = campaign({ external_campaign_id: '77', name: 'Outono da Ana' });
    fireEvent.click(confirm);

    expect(await screen.findByText(/Campanha criada/)).toBeInTheDocument();
    expect(screen.getByRole('row', { name: /Outono da Ana/ })).toBeInTheDocument();
  });

  it.each([['Nome', 'Outono'], ['Orçamento por dia', '10']])('asks before leaving what was typed (%s)', async (label, text) => {
    const { dialog } = await newCampaign();
    type(label, text);
    press('Cancelar', dialog);

    expect(within(dialog).getByText('Existem alterações por guardar.')).toBeInTheDocument();
    press('Descartar alterações', dialog);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});

describe('changing a campaign', () => {
  it('sends only what changed', async () => {
    const { api } = await open({ [CHANGE]: campaign({ daily_budget_cents: 1500, version: 'v2' }) });
    const dialog = await ask('Editar');
    expect(screen.getByLabelText('Orçamento por dia')).toHaveValue('10');
    type('Orçamento por dia', '15,00');
    press('Guardar', dialog);

    expect(await screen.findByText('Campanha guardada.')).toBeInTheDocument();
    expect(api.to(CHANGE).map((call) => call.body)).toEqual([{ version: 'v1', daily_budget_cents: 1500 }]);
    expect(cells(/Verão/)[3]).toBe('15,00\u00a0€ por dia');
    expect(screen.getByRole('button', { name: 'Editar Verão' })).toHaveFocus();
  });

  it('changes a total budget, and leaves alone one that the ad sets have', async () => {
    const { api } = await open({
      [ADS]: list(campaign({ daily_budget_cents: null, lifetime_budget_cents: 30050 }), campaign({ external_campaign_id: '3', name: 'Laser', daily_budget_cents: null })),
      [CHANGE]: campaign({ daily_budget_cents: null, lifetime_budget_cents: 40000, version: 'v2' }),
    });
    await ask('Editar');
    expect(screen.getByLabelText('Orçamento total')).toHaveValue('300,50');
    type('Orçamento total', '400');
    press('Guardar');
    await screen.findByText('Campanha guardada.');
    expect(api.to(CHANGE)[0].body).toEqual({ version: 'v1', lifetime_budget_cents: 40000 });

    const dialog = await ask('Editar', 'Laser');
    expect(screen.queryByLabelText(/Orçamento/)).not.toBeInTheDocument();
    expect(dialog).toHaveTextContent('O orçamento está nos conjuntos de anúncios');
  });

  it('shows what someone changed meanwhile, and replaces it only when staff save again', async () => {
    const { api } = await open({ [CHANGE]: failure(409, 'conflict', 'O registo foi alterado entretanto.') });
    const dialog = await ask('Editar');
    type('Orçamento por dia', '15');
    api.answers[ADS] = list(campaign({ daily_budget_cents: 2000, version: 'v2' }));
    press('Guardar', dialog);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Alguém alterou estes dados entretanto.');
    expect(screen.getByLabelText('Orçamento por dia')).toHaveValue('15');
    expect(dialog).toHaveTextContent('Alterado entretanto para: 20,00 €.');
    api.answers[CHANGE] = campaign({ daily_budget_cents: 1500, version: 'v3' });
    press('Guardar', dialog);
    expect(await screen.findByText('Campanha guardada.')).toBeInTheDocument();
    expect(api.to(CHANGE)[1].body).toEqual({ version: 'v2', daily_budget_cents: 1500 });
  });

  it('finds out by itself that a change whose answer was lost is there', async () => {
    const { api } = await open({ [CHANGE]: lost() });
    await ask('Editar');
    type('Nome', 'Verão 2026');
    api.answers[ADS] = list(campaign({ name: 'Verão 2026', version: 'v2' }));
    press('Guardar');

    expect(await screen.findByText('Campanha guardada.')).toBeInTheDocument();
    expect(api.to(CHANGE)).toHaveLength(1);
  });

  it('says that it does not know, and confirms with the same request, when Meta does not answer at all', async () => {
    const { api } = await open({ [CHANGE]: lost() });
    const dialog = await ask('Editar');
    type('Nome', 'Verão 2026');
    api.answers[ADS] = failure(400, 'provider_unavailable', 'A Meta não respondeu.');
    press('Guardar', dialog);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Não foi possível confirmar se ficou guardado. Tente novamente.');
    api.answers[CHANGE] = campaign({ name: 'Verão 2026', version: 'v2' });
    press('Guardar', dialog);
    expect(await screen.findByText('Campanha guardada.')).toBeInTheDocument();
    expect(api.to(CHANGE).map((call) => call.body)).toEqual(Array(2).fill({ version: 'v1', name: 'Verão 2026' }));
  });

  it.each([['is confirmed', () => campaign({ name: 'Verão 2', version: 'v2' })], ['gets lost', lost]])('is also what the numbers of Meta are called when staff go back to them (the answer %s)', async (_, answer) => {
    const numbers = (name: string) => ({ currency: 'EUR', campaigns: [{ external_campaign_id: '2385', name, spend_cents: 4550, reach: 100, clicks: 9 }] });
    const { api } = await open({ [METRICS]: numbers('Verão'), [CHANGE]: answer() });
    await ask('Editar');
    type('Nome', 'Verão 2');
    Object.assign(api.answers, { [METRICS]: numbers('Verão 2'), [ADS]: list(campaign({ name: 'Verão 2', version: 'v2' })) });
    press('Guardar');
    await screen.findByText('Campanha guardada.');
    // What is on screen is read again shortly after any change. These numbers aren't, yet.
    await act(async () => { await vi.advanceTimersByTimeAsync(200); });
    press('Contactos por campanha');

    expect(await screen.findByRole('row', { name: /^Verão 2/ })).toBeInTheDocument();
  });

  it('closes without asking Meta when nothing changed', async () => {
    const { api } = await open();
    await ask('Editar');
    press('Guardar');

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(api.to(CHANGE)).toHaveLength(0);
  });
});

describe('pausing and resuming', () => {
  it('says what stops, and pauses once', async () => {
    const [waiting, answer] = later();
    const { api } = await open({ [CHANGE]: waiting });
    const dialog = await ask('Pausar');
    expect(dialog).toHaveAccessibleName('Pausar campanha');
    expect(dialog).toHaveTextContent('Os anúncios de Verão deixam de aparecer e de gastar, até alguém a retomar.');
    const button = within(dialog).getByRole('button', { name: 'Pausar campanha' });
    fireEvent.click(button); fireEvent.click(button);
    expect(await within(dialog).findByRole('button', { name: 'A pausar…' })).toBeInTheDocument();
    await answer(campaign({ status: 'PAUSED', delivery: 'PAUSED', version: 'v2' }));

    expect(await screen.findByText('Verão está em pausa.')).toBeInTheDocument();
    expect(api.to(CHANGE).map((call) => call.body)).toEqual([{ version: 'v1', status: 'PAUSED' }]);
    expect(cells(/Verão/)[2]).toBe('Em pausa');
    expect(screen.getByRole('button', { name: 'Retomar Verão' })).toHaveFocus();
  });

  it.each([
    [{}, 'gasta em média 10,00 € por dia, no máximo 70,00 € por semana'],
    [{ daily_budget_cents: null, lifetime_budget_cents: 30050 }, 'gasta até 300,50 € no total'],
    [{ daily_budget_cents: null }, 'gasta o orçamento dos conjuntos de anúncios'],
  ])('says what it can spend before resuming (%o)', async (budget, says) => {
    const paused = campaign({ status: 'PAUSED', delivery: 'PAUSED', ...budget });
    const { api } = await open({ [ADS]: list(paused), [CHANGE]: { ...paused, status: 'ACTIVE', delivery: 'IN_PROCESS', version: 'v2' } });
    const dialog = await ask('Retomar');
    expect(dialog).toHaveTextContent(says);
    press('Retomar campanha', dialog);

    expect(await screen.findByText('Verão está ativa.')).toBeInTheDocument();
    expect(api.to(CHANGE).map((call) => call.body)).toEqual([{ version: 'v1', status: 'ACTIVE' }]);
  });

  it('shows the new budget before anyone resumes a campaign that changed meanwhile', async () => {
    const paused = (changes: object = {}) => campaign({ status: 'PAUSED', delivery: 'PAUSED', ...changes });
    const { api } = await open({ [ADS]: list(paused()), [CHANGE]: failure(409, 'conflict', 'O registo foi alterado entretanto.') });
    const dialog = await ask('Retomar');
    api.answers[ADS] = list(paused({ daily_budget_cents: 50_000, version: 'v2' }));
    press('Retomar campanha', dialog);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Alguém alterou estes dados entretanto.');
    expect(dialog).toHaveTextContent('gasta em média 500,00 € por dia');
    expect(screen.queryByText('Verão está ativa.')).not.toBeInTheDocument();
  });

  it('keeps the question that was asked while someone else changes the campaign', async () => {
    const { api } = await open({ [CHANGE]: campaign({ status: 'PAUSED', delivery: 'PAUSED', version: 'v2' }) });
    const dialog = await ask('Pausar');
    api.answers[ADS] = list(campaign({ status: 'PAUSED', delivery: 'PAUSED', version: 'v2' }));
    await act(async () => { await vi.advanceTimersByTimeAsync(61_000); });
    act(() => { window.dispatchEvent(new Event('focus')); });
    await waitFor(() => expect(screen.getByText('Em pausa')).toBeInTheDocument());

    press('Pausar campanha', dialog);
    expect(await screen.findByText('Verão está em pausa.')).toBeInTheDocument();
    expect(api.to(CHANGE).map((call) => call.body)).toEqual([{ version: 'v2', status: 'PAUSED' }]);
  });

  it('says why Meta refuses it, also when Meta blames the state, which has no field here', async () => {
    await open({ [CHANGE]: failure(400, 'validation_error', 'Alguns campos não são válidos.', { status: ['Há um pagamento em falta.'] }) });
    const dialog = await ask('Pausar');
    press('Pausar campanha', dialog);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Há um pagamento em falta.');
  });

  it('says so when the campaign is gone', async () => {
    const { api } = await open({ [CHANGE]: failure(400, 'provider_not_found', 'Esta campanha já não existe na Meta.') });
    const dialog = await ask('Pausar');
    api.answers[ADS] = list();
    press('Pausar campanha', dialog);

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Esta campanha já não existe na Meta.');
    press('Cancelar', dialog);
    expect(await screen.findByText('Ainda não há campanhas na Meta.')).toBeInTheDocument();
  });
});
