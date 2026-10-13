import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import CalendarView from './CalendarView';
import type { DemoAppointment } from './demoAppointments';

const originalShowModal = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'showModal');
const originalClose = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'close');

const calendarButton = () => screen.getByRole('button', { name: 'Vista de calendário' });
const listButton = () => screen.getByRole('button', { name: 'Lista de compromissos' });
const viewSelector = () => screen.getByRole('combobox', { name: 'Vista da agenda' });
const dataRows = () => within(screen.getByRole('table')).getAllByRole('row').slice(1);

describe('shared calendar and appointment list views', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-09-24T11:00:00Z'));
    window.history.replaceState(null, '', '/#agenda');
    localStorage.clear();
    // jsdom has no native dialog lifecycle; browser checks cover modal focus.
    Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
      configurable: true,
      value: function (this: HTMLDialogElement) {
        this.setAttribute('open', '');
      },
    });
    Object.defineProperty(HTMLDialogElement.prototype, 'close', {
      configurable: true,
      value: function (this: HTMLDialogElement) {
        this.removeAttribute('open');
        this.dispatchEvent(new Event('close'));
      },
    });
  });

  afterEach(() => {
    cleanup();
    if (originalShowModal) Object.defineProperty(HTMLDialogElement.prototype, 'showModal', originalShowModal);
    else delete (HTMLDialogElement.prototype as Partial<HTMLDialogElement>).showModal;
    if (originalClose) Object.defineProperty(HTMLDialogElement.prototype, 'close', originalClose);
    else delete (HTMLDialogElement.prototype as Partial<HTMLDialogElement>).close;
    vi.useRealTimers();
    window.history.replaceState(null, '', '/');
    localStorage.clear();
  });

  it('defaults to the month calendar and synchronizes both view controls', () => {
    render(<App />);
    expect(calendarButton()).toHaveAttribute('aria-pressed', 'true');
    expect(listButton()).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getByRole('table', { name: 'Setembro de 2026' })).toBeInTheDocument();
    const month = within(viewSelector()).getByRole('option', { name: 'Mês' }) as HTMLOptionElement;
    const list = within(viewSelector()).getByRole('option', { name: 'Lista' }) as HTMLOptionElement;
    expect(viewSelector()).toHaveValue(month.value);

    fireEvent.click(listButton());
    expect(calendarButton()).toHaveAttribute('aria-pressed', 'false');
    expect(listButton()).toHaveAttribute('aria-pressed', 'true');
    expect(viewSelector()).toHaveValue(list.value);
    expect(screen.queryByRole('article')).not.toBeInTheDocument();
    expect(dataRows()).toHaveLength(28);

    fireEvent.change(viewSelector(), { target: { value: month.value } });
    expect(calendarButton()).toHaveAttribute('aria-pressed', 'true');
    expect(listButton()).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getAllByRole('article')).toHaveLength(28);
    fireEvent.change(viewSelector(), { target: { value: list.value } });
    expect(listButton()).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(calendarButton());
    expect(viewSelector()).toHaveValue(month.value);
  });

  it('shows read-only rows with all five columns in chronological Lisbon order', () => {
    const records: DemoAppointment[] = [
      { id: 'late', contact: 'Contacto Tarde', service: 'Consulta de seguimento', startsAt: '2026-09-24T13:00:00Z', status: 'Confirmado' },
      { id: 'early', contact: 'Contacto Cedo', service: 'Consulta de avaliação', startsAt: '2026-09-01T08:30:00Z', status: 'Compareceu' },
      { id: 'middle', contact: 'Contacto Meio', service: 'Primeira consulta', startsAt: '2026-09-24T08:00:00Z', status: 'Confirmado' },
    ];
    render(<CalendarView records={records} onCreate={vi.fn()} />);
    fireEvent.click(listButton());
    const table = screen.getByRole('table');
    expect(within(table).getAllByRole('columnheader').map((header) => header.textContent?.toLocaleLowerCase('pt-PT')))
      .toEqual(['data', 'hora', 'contacto', 'consulta', 'estado']);
    expect(dataRows().map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent))).toEqual([
      ['01/09/2026', '09:30', 'Contacto Cedo', 'Consulta de avaliação', 'Compareceu'],
      ['24/09/2026', '09:00', 'Contacto Meio', 'Primeira consulta', 'Confirmado'],
      ['24/09/2026', '14:00', 'Contacto Tarde', 'Consulta de seguimento', 'Confirmado'],
    ]);
    expect(within(table).queryByRole('button')).not.toBeInTheDocument();
    expect(within(table).queryByRole('link')).not.toBeInTheDocument();
    expect(dataRows().every((row) => !row.hasAttribute('tabindex'))).toBe(true);
    fireEvent.click(within(dataRows()[0]).getByText('Contacto Cedo'));
    expect(screen.queryByRole('complementary', { name: /detalhes/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('preserves month and query across view changes, including an empty month', () => {
    render(<App />);
    const search = screen.getByRole('searchbox', { name: 'Pesquisar contactos e consultas' });
    fireEvent.change(search, { target: { value: '  JOAO  ' } });
    const matchedCards = screen.getAllByRole('article').length;
    fireEvent.click(listButton());
    expect(dataRows()).toHaveLength(matchedCards);
    expect(dataRows().every((row) => within(row).queryByText('João Mendes'))).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
    expect(screen.getByRole('heading', { name: 'Outubro de 2026' })).toBeInTheDocument();
    expect(screen.getByText('Nenhuma consulta neste mês.')).toBeInTheDocument();
    expect(dataRows()).toHaveLength(0);
    fireEvent.click(calendarButton());
    expect(screen.getByRole('table', { name: 'Outubro de 2026' })).toBeInTheDocument();
    expect(search).toHaveValue('  JOAO  ');
    expect(screen.getByText('Nenhuma consulta neste mês.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Hoje' }));
    expect(screen.getAllByRole('article')).toHaveLength(matchedCards);
    fireEvent.click(listButton());
    expect(dataRows()).toHaveLength(matchedCards);
  });

  it('shares accent-insensitive service filtering and the distinct no-match state', () => {
    render(<App />);
    fireEvent.click(listButton());
    const search = screen.getByRole('searchbox', { name: 'Pesquisar contactos e consultas' });
    fireEvent.change(search, { target: { value: ' AVALIACAO ' } });
    const matches = dataRows().length;
    expect(matches).toBeGreaterThan(0);
    expect(dataRows().every((row) => within(row).queryByText('Consulta de avaliação'))).toBe(true);
    fireEvent.click(calendarButton());
    expect(screen.getAllByRole('article')).toHaveLength(matches);
    fireEvent.change(search, { target: { value: 'sem correspondência' } });
    fireEvent.click(listButton());
    expect(dataRows()).toHaveLength(0);
    expect(screen.getByRole('status')).toHaveTextContent('Nenhuma consulta corresponde à pesquisa.');
    expect(screen.queryByText('Nenhuma consulta neste mês.')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Limpar pesquisa' }));
    expect(dataRows()).toHaveLength(28);
  });

  it('keeps truly empty records honest in both views even with an active query', () => {
    render(<CalendarView records={[]} query="avaliação" onCreate={vi.fn()} />);
    expect(screen.getByText('Nenhuma consulta neste mês.')).toBeInTheDocument();
    fireEvent.click(listButton());
    expect(dataRows()).toHaveLength(0);
    expect(screen.getByText('Nenhuma consulta neste mês.')).toBeInTheDocument();
    expect(screen.queryByText('Nenhuma consulta corresponde à pesquisa.')).not.toBeInTheDocument();
  });

  it('uses Lisbon dates at UTC day and month boundaries in both views', () => {
    const records: DemoAppointment[] = [
      { id: 'month-start', contact: 'Contacto Início', service: 'Consulta de avaliação', startsAt: '2026-08-31T23:30:00Z', status: 'Confirmado' },
      { id: 'month-end', contact: 'Contacto Fim', service: 'Consulta de seguimento', startsAt: '2026-09-30T23:30:00Z', status: 'Confirmado' },
    ];
    render(<CalendarView records={records} onCreate={vi.fn()} />);
    expect(screen.getByRole('article', { name: '00:30 Consulta de avaliação — Contacto Início' })).toBeInTheDocument();
    expect(screen.queryByRole('article', { name: /Contacto Fim/ })).not.toBeInTheDocument();
    fireEvent.click(listButton());
    expect(dataRows()).toHaveLength(1);
    expect(within(dataRows()[0]).getByText('01/09/2026')).toBeInTheDocument();
    expect(within(dataRows()[0]).getByText('00:30')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
    expect(dataRows()).toHaveLength(1);
    expect(within(dataRows()[0]).getByText('01/10/2026')).toBeInTheDocument();
    expect(within(dataRows()[0]).getByText('Contacto Fim')).toBeInTheDocument();
    fireEvent.click(calendarButton());
    expect(screen.getByRole('article', { name: '00:30 Consulta de seguimento — Contacto Fim' })).toBeInTheDocument();
  });

  it('shows a session booking in the selected list month and in the calendar', () => {
    render(<App />);
    fireEvent.click(listButton());
    fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
    const form = within(screen.getByRole('dialog', { name: 'Nova consulta' }));
    fireEvent.change(form.getByLabelText('Nome'), { target: { value: 'Contacto Sessão Exemplo' } });
    fireEvent.change(form.getByLabelText('Data'), { target: { value: '2026-10-07' } });
    fireEvent.change(form.getByLabelText('Hora'), { target: { value: '09:30' } });
    fireEvent.click(form.getByRole('button', { name: 'Guardar no exemplo' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(listButton()).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('heading', { name: 'Outubro de 2026' })).toBeInTheDocument();
    expect(dataRows()).toHaveLength(1);
    expect(within(dataRows()[0]).getByText('Contacto Sessão Exemplo')).toBeInTheDocument();
    expect(within(dataRows()[0]).getByText('09:30')).toBeInTheDocument();
    expect(within(dataRows()[0]).getByText('Confirmado')).toBeInTheDocument();
    fireEvent.click(calendarButton());
    expect(screen.getByRole('article', { name: '09:30 Consulta de avaliação — Contacto Sessão Exemplo' })).toBeInTheDocument();
    fireEvent.click(listButton());
    expect(dataRows()).toHaveLength(1);
  });
});
