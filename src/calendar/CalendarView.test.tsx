import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';

describe('empty monthly agenda', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-09-24T11:00:00Z'));
    window.history.replaceState(null, '', '/#agenda');
  });

  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    window.history.replaceState(null, '', '/');
  });

  it('opens the demonstration calendar and keeps empty months honest', () => {
    render(<App />);
    const main = within(screen.getByRole('main'));

    expect(main.getByRole('heading', { level: 1, name: 'Agenda' })).toBeInTheDocument();
    expect(main.getByRole('table', { name: 'Setembro de 2026' })).toBeInTheDocument();
    expect(main.queryByText('Nenhuma consulta neste mês.')).not.toBeInTheDocument();
    expect(main.getAllByRole('article')).toHaveLength(28);
    expect(main.queryByText('Demonstração: ainda não é possível marcar consultas.')).not.toBeInTheDocument();
    expect(main.getByText(/Europe\/Lisbon/)).toBeInTheDocument();
    expect(main.queryByRole('button', { name: /Nova consulta/i })).not.toBeInTheDocument();

    fireEvent.click(main.getByRole('button', { name: 'Mês seguinte' }));
    expect(main.getByRole('table', { name: 'Outubro de 2026' })).toBeInTheDocument();
    expect(main.getByText('Nenhuma consulta neste mês.')).toBeInTheDocument();
    expect(main.queryByRole('article')).not.toBeInTheDocument();
    fireEvent.click(main.getByRole('button', { name: 'Hoje' }));
    expect(main.getByRole('table', { name: 'Setembro de 2026' })).toBeInTheDocument();
  });

  it('places September in five complete weeks under Sunday-first weekday headers', () => {
    render(<App />);
    const calendar = within(screen.getByRole('table', { name: 'Setembro de 2026' }));

    expect(calendar.getAllByRole('columnheader').map((header) => header.textContent)).toEqual([
      'Dom.', 'Seg.', 'Ter.', 'Qua.', 'Qui.', 'Sex.', 'Sáb.',
    ]);
    const weeks = calendar.getAllByRole('row').slice(1);
    expect(weeks).toHaveLength(5);
    for (const week of weeks) {
      expect(within(week).getAllByRole('cell')).toHaveLength(7);
    }
    for (const cell of calendar.getAllByRole('cell')) {
      const date = within(cell).getByLabelText(/\d{1,2} de (agosto|setembro|outubro) de 2026/i);
      expect(date.tagName).toBe('TIME');
      expect(date).toHaveAttribute('datetime');
    }

    const firstWeek = within(weeks[0]).getAllByRole('cell');
    expect(within(firstWeek[2]).getByLabelText(/1 de setembro de 2026/i)).toHaveTextContent(/^1$/);
    expect(within(firstWeek[6]).getByLabelText(/5 de setembro de 2026/i)).toHaveTextContent(/^5$/);
  });

  it('keeps adjacent-month dates visible with unambiguous full date labels', () => {
    render(<App />);
    const weeks = within(screen.getByRole('table', { name: 'Setembro de 2026' })).getAllByRole('row').slice(1);
    const firstWeek = within(weeks[0]).getAllByRole('cell');
    const lastWeek = within(weeks[4]).getAllByRole('cell');
    const boundaryDates = [
      [firstWeek[0], '30 de agosto de 2026', '2026-08-30', '30'],
      [firstWeek[1], '31 de agosto de 2026', '2026-08-31', '31'],
      [lastWeek[4], '1 de outubro de 2026', '2026-10-01', '1'],
      [lastWeek[5], '2 de outubro de 2026', '2026-10-02', '2'],
      [lastWeek[6], '3 de outubro de 2026', '2026-10-03', '3'],
    ] as const;

    for (const [cell, label, date, day] of boundaryDates) {
      const time = within(cell).getByLabelText(new RegExp(label, 'i'));
      expect(time.tagName).toBe('TIME');
      expect(time).toHaveAttribute('datetime', date);
      expect(time).toHaveTextContent(new RegExp(`^${day}$`));
      expect(time).not.toHaveAttribute('aria-current');
    }
  });

  it('identifies only the demonstration date as today for assistive technology', () => {
    render(<App />);
    const calendar = screen.getByRole('table', { name: 'Setembro de 2026' });
    const today = within(calendar).getByLabelText(/24 de setembro de 2026/i);

    expect(today.tagName).toBe('TIME');
    expect(today).toHaveAttribute('datetime', '2026-09-24');
    expect(today).toHaveAttribute('aria-current', 'date');
    expect(calendar.querySelectorAll('[aria-current="date"]')).toHaveLength(1);
    expect(today).toHaveTextContent(/^24$/);
  });
});
