import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import { readFileSync } from 'node:fs';

// All contacts and appointment slots come from the synthetic design reference.
const septemberCards = [
  '09:00 Consulta de avaliação — Mariana Costa',
  '09:00 Pedido de informação — João Mendes',
  '11:00 Consulta de avaliação — Sofia Almeida',
  '09:00 Consulta de avaliação — Sofia Almeida',
  '11:00 Primeira consulta — Pedro Santos',
  '13:00 Consulta de seguimento — Beatriz Sousa',
  '09:00 Primeira consulta — Pedro Santos',
  '09:00 Consulta de seguimento — Beatriz Sousa',
  '11:00 Consulta de avaliação — Tiago Ferreira',
  '09:00 Consulta de avaliação — Tiago Ferreira',
  '11:00 Consulta de avaliação — Inês Martins',
  '13:00 Primeira consulta — Miguel Oliveira',
  '09:00 Consulta de avaliação — Inês Martins',
  '09:00 Primeira consulta — Miguel Oliveira',
  '11:00 Consulta de seguimento — Leonor Silva',
  '09:00 Consulta de seguimento — Leonor Silva',
  '11:00 Pedido de informação — Duarte Reis',
  '13:00 Primeira consulta — Clara Ramos',
  '09:00 Pedido de informação — Duarte Reis',
  '09:00 Consulta de avaliação — Mariana Costa',
  '10:00 Primeira consulta — João Mendes',
  '11:30 Consulta de avaliação — Sofia Almeida',
  '14:00 Consulta de seguimento — Beatriz Sousa',
  '09:00 Primeira consulta — Clara Ramos',
  '11:00 Consulta de avaliação — Mariana Costa',
  '09:00 Consulta de avaliação — Mariana Costa',
  '11:00 Pedido de informação — João Mendes',
  '13:00 Consulta de avaliação — Sofia Almeida',
];

function moveMonth(label: 'Mês anterior' | 'Mês seguinte', count = 1) {
  for (let step = 0; step < count; step += 1) {
    fireEvent.click(screen.getByRole('button', { name: label }));
  }
}

function dayCell(label: RegExp) {
  const cell = screen.getByLabelText(label).closest('td');
  if (!cell) throw new Error('Calendar date must belong to a day cell');
  return within(cell);
}

describe('demonstration calendar navigation and appointments', () => {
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

  it('exposes named native navigation buttons and moves in both directions', () => {
    render(<App />);

    for (const label of ['Mês anterior', 'Mês seguinte', 'Hoje']) {
      const button = screen.getByRole('button', { name: label });
      expect(button.tagName).toBe('BUTTON');
      button.focus();
      expect(button).toHaveFocus();
    }

    moveMonth('Mês anterior');
    expect(screen.getByRole('table', { name: 'Agosto de 2026' })).toBeInTheDocument();
    moveMonth('Mês seguinte');
    expect(screen.getByRole('table', { name: 'Setembro de 2026' })).toBeInTheDocument();
    moveMonth('Mês seguinte');
    expect(screen.getByRole('table', { name: 'Outubro de 2026' })).toBeInTheDocument();
  });

  it('crosses the December to January year boundary and returns correctly', () => {
    render(<App />);

    moveMonth('Mês seguinte', 3);
    expect(screen.getByRole('table', { name: 'Dezembro de 2026' })).toBeInTheDocument();
    moveMonth('Mês seguinte');
    expect(screen.getByRole('table', { name: 'Janeiro de 2027' })).toBeInTheDocument();
    expect(screen.getByLabelText(/^1 de janeiro de 2027$/i)).toHaveAttribute('datetime', '2027-01-01');
    moveMonth('Mês anterior');
    expect(screen.getByRole('table', { name: 'Dezembro de 2026' })).toBeInTheDocument();
  });

  it('places leap day in the Tuesday column without inventing February 30', () => {
    render(<App />);
    moveMonth('Mês seguinte', 17);

    const calendar = screen.getByRole('table', { name: 'Fevereiro de 2028' });
    const weeks = within(calendar).getAllByRole('row').slice(1);
    const finalWeek = within(weeks[weeks.length - 1]).getAllByRole('cell');
    const leapDay = within(finalWeek[2]).getByLabelText(/29 de fevereiro de 2028/i);
    expect(leapDay).toHaveAttribute('datetime', '2028-02-29');
    expect(leapDay).toHaveTextContent(/^29$/);
    expect(within(finalWeek[3]).getByLabelText(/1 de março de 2028/i)).toHaveAttribute('datetime', '2028-03-01');
    expect(within(calendar).queryByLabelText(/30 de fevereiro de 2028/i)).not.toBeInTheDocument();
    for (const week of weeks) expect(within(week).getAllByRole('cell')).toHaveLength(7);
  });

  it('returns to the fixed demonstration month and restores its only today marker', () => {
    render(<App />);
    moveMonth('Mês seguinte', 4);
    expect(screen.getByRole('table', { name: 'Janeiro de 2027' }).querySelector('[aria-current="date"]')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Hoje' }));
    const calendar = screen.getByRole('table', { name: 'Setembro de 2026' });
    expect(within(calendar).getByLabelText(/24 de setembro de 2026/i)).toHaveAttribute('aria-current', 'date');
    expect(calendar.querySelectorAll('[aria-current="date"]')).toHaveLength(1);
    expect(within(calendar).getAllByRole('article')).toHaveLength(28);
  });

  it('shows the reference appointments in date and time order with explicit attendance text', () => {
    render(<App />);
    const calendar = screen.getByRole('table', { name: 'Setembro de 2026' });
    const cards = within(calendar).getAllByRole('article');

    expect(cards).toHaveLength(septemberCards.length);
    cards.forEach((card, index) => {
      expect(card).toHaveAccessibleName(septemberCards[index]);
      expect(card).not.toHaveTextContent(/undefined|null/);
      expect(within(card).getByText(index === 0 ? 'Compareceu' : 'Confirmado')).toBeInTheDocument();
      expect(within(card).queryByRole('button')).not.toBeInTheDocument();
      expect(within(card).queryByRole('combobox')).not.toBeInTheDocument();
    });

    const firstDay = dayCell(/^1 de setembro de 2026$/i);
    const firstAppointment = firstDay.getByRole('article', { name: septemberCards[0] });
    expect(within(firstAppointment).getByText('09:00')).toBeInTheDocument();
    expect(within(firstAppointment).getByText('Consulta de avaliação')).toBeInTheDocument();
    expect(within(firstAppointment).getByText('Mariana Costa')).toBeInTheDocument();
    expect(screen.queryByText('Nenhuma consulta neste mês.')).not.toBeInTheDocument();
  });

  it('keeps every appointment state readable without distinguishing colors', () => {
    const style = document.createElement('style');
    style.textContent = readFileSync('src/calendar/calendar.css', 'utf8');
    document.head.append(style);
    try {
      render(<App />);
      screen.getAllByRole('article').forEach((card, index) => {
        const status = within(card).getByText(index === 0 ? 'Compareceu' : 'Confirmado');
        expect(status).toBeVisible();
        expect(['', 'none']).toContain(getComputedStyle(status).clipPath);
        expect(parseFloat(getComputedStyle(status).fontSize)).toBeGreaterThanOrEqual(10);
      });
    } finally {
      style.remove();
    }
  });

  it('groups all four September 24 appointments by Lisbon time from their UTC instants', () => {
    render(<App />);
    const today = dayCell(/24 de setembro de 2026/i);
    const cards = today.getAllByRole('article');
    const todayNames = septemberCards.slice(19, 23);

    expect(cards).toHaveLength(4);
    cards.forEach((card, index) => expect(card).toHaveAccessibleName(todayNames[index]));
    const sofia = today.getByRole('article', { name: '11:30 Consulta de avaliação — Sofia Almeida' });
    expect(within(sofia).getByText('11:30')).toHaveAttribute('datetime', '2026-09-24T10:30:00Z');
    expect(within(sofia).queryByText('10:30')).not.toBeInTheDocument();
    expect(within(screen.getByRole('main')).getByText(/Europe\/Lisbon/)).toBeInTheDocument();
  });

  it('leaves October empty even when September appointments appear in its boundary week', () => {
    render(<App />);
    moveMonth('Mês seguinte');

    const calendar = screen.getByRole('table', { name: 'Outubro de 2026' });
    expect(within(calendar).getByLabelText(/30 de setembro de 2026/i)).toBeInTheDocument();
    expect(within(calendar).queryByRole('article')).not.toBeInTheDocument();
    expect(screen.getByText('Nenhuma consulta neste mês.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Nova consulta/i })).not.toBeInTheDocument();

    moveMonth('Mês anterior');
    expect(screen.getByRole('table', { name: 'Setembro de 2026' })).toBeInTheDocument();
    expect(screen.getAllByRole('article')).toHaveLength(28);
    expect(screen.queryByText('Nenhuma consulta neste mês.')).not.toBeInTheDocument();
  });
});
