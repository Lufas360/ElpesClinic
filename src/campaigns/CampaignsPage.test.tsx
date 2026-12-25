import { onlineManager } from '@tanstack/react-query';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { failure, fakeApi, fakeDialogs, later } from '../test/fakeApi';
import CampaignsPage from './CampaignsPage';
import { periodOf } from './periods';

const row = (changes: object = {}) => ({ campaign: 'c-1', label: 'Verão', source_system: 'LANDING_PAGE', external_campaign_id: null, source: 'LANDING_PAGE', leads: 5, booked: 3, attended: 2, ...changes });
const laser = (changes: object = {}) => row({ campaign: 'c-2', label: 'Laser', source_system: 'META', external_campaign_id: '2385', leads: 4, booked: 1, attended: 0, ...changes });
const without = (changes: object = {}) => row({ campaign: null, label: 'Sem campanha', source_system: null, ...changes });
const SUMMARY = 'GET /campaigns/summary', METRICS = 'GET /campaigns/ads/metrics';
const numbers = (changes: object = {}) => ({ external_campaign_id: '2385', name: 'Laser', spend_cents: 4550, reach: 12_300, clicks: 90, ...changes });
const metrics = (...campaigns: object[]) => ({ currency: 'EUR', campaigns });
const notSetUp = () => failure(400, 'meta_not_configured', 'A ligação aos anúncios da Meta não está configurada. Contacte a administração.');

/** Without ads, unless the answers have some. */
function open(answers: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({ [SUMMARY]: [row(), without({ source: 'WHATSAPP', leads: 3, booked: 1, attended: 0 })], [METRICS]: notSetUp(), ...answers });
  const client = createQueryClient();
  render(<ApiProvider client={client}><CampaignsPage /></ApiProvider>);
  return { api, client };
}
// The id is Meta's only for a campaign on Meta.
const withAds = { [SUMMARY]: [row({ external_campaign_id: '2385' }), laser()], [METRICS]: metrics(numbers()) };
const cells = (name: RegExp) => within(screen.getByRole('row', { name })).getAllByRole('cell').map((cell) => cell.textContent);
const headings = () => screen.getAllByRole('columnheader').map((heading) => heading.textContent);
const total = (label: string) => within(screen.getByRole('group', { name: 'Totais' })).getByText(label).parentElement;

beforeEach(() => { fakeDialogs(); vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true }); });
afterEach(() => { cleanup(); onlineManager.setOnline(true); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('periods', () => {
  it.each([
    ['2026-09-24T09:00:00Z', 'month', '2026-09-01', '2026-09-24'],
    ['2026-09-30T23:30:00Z', 'month', '2026-10-01', '2026-10-01'], // already October in Lisbon
    ['2026-01-10T09:00:00Z', 'previous', '2025-12-01', '2025-12-31'],
    ['2028-03-31T09:00:00Z', 'previous', '2028-02-01', '2028-02-29'],
    ['2026-09-24T09:00:00Z', 'quarter', '2026-06-27', '2026-09-24'],
    ['2026-11-02T09:00:00Z', 'quarter', '2026-08-05', '2026-11-02'], // the clock changed in between
  ] as const)('at %s, %s goes from %s to %s', (now, name, start, end) => {
    expect(periodOf(name, Date.parse(now))).toEqual({ start, end });
  });
});

describe('campaigns page', () => {
  it('shows who came from where and what came of it, and the totals', async () => {
    const { api } = open();

    await screen.findByRole('row', { name: /Verão/ });
    expect(cells(/Verão/)).toEqual(['Verão', 'Landing page', '5', '360%', '240%']);
    expect(cells(/Sem campanha/)).toEqual(['Sem campanha', 'WhatsApp', '3', '133%', '00%']);
    expect(total('Contactos')).toHaveTextContent('Contactos8');
    expect(total('Marcaram')).toHaveTextContent('Marcaram450% dos contactos');
    expect(total('Compareceram')).toHaveTextContent('Compareceram225% dos contactos');
    expect(api.to(SUMMARY)[0].query).toEqual({ start: '2026-09-01', end: '2026-09-24' });
    expect(screen.getByText('01/09/2026 a 24/09/2026')).toBeInTheDocument();
  });

  it('has a line for each source that the people of a campaign came from', async () => {
    open({ [SUMMARY]: [laser(), laser({ source: 'WEBSITE_FORM', leads: 2, booked: 0 }), row({ source: null, leads: 0, booked: 0, attended: 0 }), without({ leads: 1, booked: 0, attended: 0 }), without({ source: 'MANUAL', leads: 1, booked: 0, attended: 0 })] });

    await screen.findByRole('row', { name: /Laser/ });
    const lines = screen.getAllByRole('row').slice(1).map((line) => within(line).getAllByRole('cell').map((cell) => cell.textContent).slice(0, 2));
    expect(lines).toEqual([['Laser Meta', 'Landing page'], ['Formulário do site', '2'], ['Verão', '–'], ['Sem campanha', 'Landing page'], ['Manual', '1']]);
    expect(screen.getByText('Laser').closest('td')).toHaveAttribute('rowspan', '2');
    expect(cells(/Verão/)).toEqual(['Verão', '–', '–', '–', '–', '0', '0', '0', '–']);
  });

  it('changes the period, and never shows the numbers of one under the other', async () => {
    const { api } = open();
    await screen.findByRole('row', { name: /Verão/ });
    let answer!: (rows: object) => void;
    api.answers[SUMMARY] = () => new Promise<object>((resolve) => { answer = resolve; });
    fireEvent.click(screen.getByRole('button', { name: 'Mês passado' }));

    await waitFor(() => expect(api.to(SUMMARY).at(-1)!.query).toEqual({ start: '2026-08-01', end: '2026-08-31' }));
    expect(screen.getByText('01/08/2026 a 31/08/2026')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('A carregar as campanhas…');
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    await act(async () => answer([row({ label: 'Primavera' })]));
    expect(await screen.findByRole('row', { name: /Primavera/ })).toBeInTheDocument();
    expect(screen.queryByRole('row', { name: /Verão/ })).not.toBeInTheDocument();
  });

  it('says nothing about ads while the clinic has none', async () => {
    const { api } = open();
    await screen.findByRole('row', { name: /Verão/ });
    await waitFor(() => expect(api.to(METRICS)).toHaveLength(1));
    await act(async () => { await vi.advanceTimersByTimeAsync(20); });

    expect(headings()).toEqual(['Campanha', 'Origem', 'Contactos', 'Marcaram', 'Compareceram']);
    expect(screen.queryByText('Gasto em anúncios')).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.queryByText(/da Meta/)).not.toBeInTheDocument();
  });

  it.each(['NEW_CODE', '__proto__', 'constructor'])('says that it does not know a source (%s)', async (source) => {
    open({ [SUMMARY]: [without({ source })] });

    expect(await screen.findByText('Origem desconhecida')).toBeInTheDocument();
  });

  it('says that it is loading, then what failed, tries again, and says when nobody came', async () => {
    const { api } = open({ [SUMMARY]: failure(500, 'server_error', 'Erro.') });

    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível carregar as campanhas.');
    api.answers[SUMMARY] = [];
    fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
    expect(await screen.findByText('Ninguém chegou neste período.')).toBeInTheDocument();
  });

  it("keeps each contact's numbers when Meta's are refused to this person", async () => {
    const { api, client } = open(withAds);
    await screen.findByText('45,50 €', { selector: 'td' });
    api.answers[METRICS] = failure(403, 'permission_denied', 'Não tem permissão para esta ação.');
    await act(async () => { await client.refetchQueries({ queryKey: ['ad-metrics'] }); });

    expect(await screen.findByRole('alert')).toHaveTextContent('Não tem permissão para esta ação.');
    expect(cells(/Laser/)).toEqual(['Laser Meta', 'Landing page', '–', '–', '–', '4', '125%', '00%', '–']);
  });

  it('explains what each number means', async () => {
    open();

    expect(await screen.findByText(/Uma consulta sem presença registada não conta como comparência/)).toBeInTheDocument();
  });
});

describe("Meta's numbers beside the contacts", () => {
  it('shows what each ad campaign spent and did, and what a contact cost', async () => {
    const { api } = open(withAds);

    await screen.findByText('45,50 €', { selector: 'td' });
    expect(headings()).toEqual(['Campanha', 'Origem', 'Gasto', 'Alcance', 'Cliques', 'Contactos', 'Marcaram', 'Compareceram', 'Custo por contacto']);
    expect(cells(/Laser/)).toEqual(['Laser Meta', 'Landing page', '45,50\u00a0€', '12\u00a0300', '90', '4', '125%', '00%', '11,38\u00a0€']);
    expect(cells(/Verão/)).toEqual(['Verão', 'Landing page', '–', '–', '–', '5', '360%', '240%', '–']);
    expect(total('Gasto em anúncios')).toHaveTextContent('Gasto em anúncios45,50 €11,38 € por contacto dos anúncios');
    expect(api.to(METRICS)[0].query).toEqual({ start: '2026-09-01', end: '2026-09-24' });
    expect(screen.getByText(/Gasto, alcance e cliques na ligação são da Meta, lidos em 24\/09\/2026, 10:00/)).toHaveTextContent('pode corrigi-los durante 28 dias');
  });

  it('has them once for a campaign whose people came in two ways', async () => {
    open({ [SUMMARY]: [laser(), laser({ source: 'WEBSITE_FORM', leads: 1, booked: 0 })], [METRICS]: metrics(numbers()) });

    await screen.findByText('45,50 €', { selector: 'td' });
    expect(cells(/Laser/).at(-1)).toBe('9,10\u00a0€');
    expect(cells(/Formulário do site/)).toEqual(['Formulário do site', '1', '00%', '00%']);
    for (const once of ['45,50 €', '90', '9,10 €']) expect(screen.getByText(once, { selector: 'td' })).toHaveAttribute('rowspan', '2');
    expect(total('Gasto em anúncios')).toHaveTextContent('9,10 € por contacto dos anúncios');
  });

  it('lists a campaign that spent and brought nobody, but not one that did nothing', async () => {
    open({ [SUMMARY]: [row()], [METRICS]: metrics(numbers({ external_campaign_id: '1', name: 'Barata', spend_cents: 100 }), numbers({ external_campaign_id: '2', name: 'Cara', spend_cents: 9000 }), numbers({ external_campaign_id: '3', name: 'Parada', spend_cents: 0, reach: 0, clicks: 0 })) });

    await screen.findByRole('row', { name: /Cara/ });
    expect(cells(/Cara/)).toEqual(['Cara Meta', '–', '90,00\u00a0€', '12\u00a0300', '90', '0', '0', '0', '–']);
    expect(screen.getAllByRole('row').slice(1).map((shown) => shown.textContent!.slice(0, 5))).toEqual(['Verão', 'Cara ', 'Barat']);
    expect(total('Gasto em anúncios')).toHaveTextContent('Gasto em anúncios91,00 €Ninguém chegou dos anúncios');
    expect(screen.queryByText('Parada')).not.toBeInTheDocument();
  });

  it('has no numbers for an archived campaign, and leaves its contacts out of what one cost', async () => {
    open({ [SUMMARY]: [laser(), laser({ campaign: 'c-3', label: 'Antiga', external_campaign_id: '99', leads: 6 })], [METRICS]: metrics(numbers()) });

    await screen.findByText('45,50 €', { selector: 'td' });
    expect(cells(/Antiga/)).toEqual(['Antiga Meta', 'Landing page', '–', '–', '–', '6', '117%', '00%', '–']);
    expect(total('Gasto em anúncios')).toHaveTextContent('11,38 € por contacto dos anúncios');
  });

  it('shows the contacts at once, and says that the numbers of Meta are on their way', async () => {
    const [waiting, answer] = later();
    open({ ...withAds, [METRICS]: waiting });

    await screen.findByRole('row', { name: /Laser/ });
    expect(cells(/Laser/)).toEqual(['Laser Meta', 'Landing page', '…', '…', '…', '4', '125%', '00%', '…']);
    expect(total('Gasto em anúncios')).toHaveTextContent('Gasto em anúncios…');
    expect(screen.getByText('A ler os números da Meta…')).toHaveAttribute('role', 'status');
    await answer(metrics(numbers()));
    expect(await screen.findByText('45,50 €', { selector: 'td' })).toBeInTheDocument();
    expect(screen.queryByText('A ler os números da Meta…')).not.toBeInTheDocument();
  });

  it('looks for the contacts of new campaigns again, since Meta just named those', async () => {
    let rows = [without({ leads: 2 })];
    const { api } = open({ [SUMMARY]: () => rows, [METRICS]: () => { rows = [laser({ leads: 2 })]; return metrics(numbers()); } });

    await waitFor(() => expect(cells(/Laser/).slice(5, 6)).toEqual(['2']));
    expect(screen.queryByText('Sem campanha')).not.toBeInTheDocument();
    expect(api.to(METRICS)).toHaveLength(1);
  });

  it.each([
    ['in its own words', failure(400, 'ads_throttled', 'A Meta recebeu demasiados pedidos.'), 'Não foi possível ler os números da Meta. A Meta recebeu demasiados pedidos.'],
    ['without any', failure(500, 'server_error', 'Erro interno.'), /^Não foi possível ler os números da Meta\.$/],
    ['also when it is not set up any more', notSetUp(), 'não está configurada'],
  ])('says why there are none, %s, keeps the contacts and tries again', async (_, refusal, says) => {
    const { api } = open({ ...withAds, [METRICS]: refusal });

    expect(await screen.findByRole('alert')).toHaveTextContent(says);
    expect(cells(/Laser/)).toEqual(['Laser Meta', 'Landing page', '–', '–', '–', '4', '125%', '00%', '–']);
    expect(total('Gasto em anúncios')).toHaveTextContent('Gasto em anúncios–');
    api.answers[METRICS] = metrics(numbers());
    fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
    expect(await screen.findByText('45,50 €', { selector: 'td' })).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('says so at once when there is no connection', async () => {
    onlineManager.setOnline(false);
    open({ ...withAds, [METRICS]: () => { throw new TypeError('Failed to fetch'); } });

    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível ler os números da Meta.');
  });

  it('says so too when nobody came from an ad in these days, because one may have spent', async () => {
    const { api } = open({ [METRICS]: failure(400, 'meta_authorization_required', 'A Meta já não autoriza a ligação aos anúncios.') });

    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível ler os números da Meta. A Meta já não autoriza a ligação aos anúncios.');
    api.answers[METRICS] = metrics(numbers());
    fireEvent.click(screen.getByRole('button', { name: 'Tentar novamente' }));
    expect(await screen.findByText('45,50 €', { selector: 'td' })).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('keeps the last ones when they cannot be read again, and says from when they are', async () => {
    const { api } = open(withAds);
    await screen.findByText('45,50 €', { selector: 'td' });
    api.answers[METRICS] = failure(400, 'provider_unavailable', 'A Meta não respondeu.');
    await act(async () => { await vi.advanceTimersByTimeAsync(15 * 60_000 + 1_000); });

    expect(await screen.findByRole('alert')).toHaveTextContent('Os números da Meta podem estar desatualizados. A Meta não respondeu.');
    expect(cells(/Laser/)[2]).toBe('45,50\u00a0€');
    expect(screen.getByText(/lidos em 24\/09\/2026, 10:00/)).toBeInTheDocument();
  });

  it('never shows the numbers of one period beside the contacts of another', async () => {
    const { api } = open(withAds);
    await screen.findByText('45,50 €', { selector: 'td' });
    const [waiting, answer] = later();
    api.answers[METRICS] = waiting;
    fireEvent.click(screen.getByRole('button', { name: 'Mês passado' }));

    await waitFor(() => expect(cells(/Laser/)[2]).toBe('…'));
    await answer(metrics(numbers({ spend_cents: 100 })));
    expect(await screen.findByText('1,00 €', { selector: 'td' })).toBeInTheDocument();
    expect(api.to(METRICS).at(-1)!.query).toEqual({ start: '2026-08-01', end: '2026-08-31' });
  });

  it('asks Meta again when staff come back, after five minutes at the earliest', async () => {
    const { api } = open(withAds);
    await screen.findByText('45,50 €', { selector: 'td' });
    const back = () => act(async () => { window.dispatchEvent(new Event('focus')); await vi.advanceTimersByTimeAsync(50); });
    await back();
    expect(api.to(METRICS)).toHaveLength(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(5 * 60_000); });
    await back();
    await waitFor(() => expect(api.to(METRICS)).toHaveLength(2));
  });
});
