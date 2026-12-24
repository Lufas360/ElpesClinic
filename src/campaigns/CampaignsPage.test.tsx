import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiProvider } from '../api/provider';
import { createQueryClient } from '../api/queryClient';
import { failure, fakeApi, fakeDialogs } from '../test/fakeApi';
import CampaignsPage from './CampaignsPage';
import { periodOf } from './periods';

const row = (changes: object = {}) => ({ campaign: 'c-1', label: 'Verão', source_system: 'LANDING_PAGE', external_campaign_id: null, source: 'LANDING_PAGE', leads: 5, booked: 3, attended: 2, ...changes });
const laser = (changes: object = {}) => row({ campaign: 'c-2', label: 'Laser', source_system: 'META', external_campaign_id: '2385', leads: 4, booked: 1, attended: 0, ...changes });
const without = (changes: object = {}) => row({ campaign: null, label: 'Sem campanha', source_system: null, ...changes });
const SUMMARY = 'GET /campaigns/summary';

function open(answers: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({ [SUMMARY]: [row(), without({ source: 'WHATSAPP', leads: 3, booked: 1, attended: 0 })], ...answers });
  const client = createQueryClient();
  render(<ApiProvider client={client}><CampaignsPage /></ApiProvider>);
  return { api, client };
}
const cells = (name: RegExp) => within(screen.getByRole('row', { name })).getAllByRole('cell').map((cell) => cell.textContent);
const total = (label: string) => within(screen.getByRole('group', { name: 'Totais' })).getByText(label).parentElement;

beforeEach(() => { fakeDialogs(); vi.useFakeTimers({ now: new Date('2026-09-24T09:00:00Z'), shouldAdvanceTime: true }); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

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
    expect(cells(/Verão/)).toEqual(['Verão', '–', '0', '0', '0']);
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

  it('explains what each number means', async () => {
    open();

    expect(await screen.findByText(/Uma consulta sem presença registada não conta como comparência/)).toBeInTheDocument();
  });
});
