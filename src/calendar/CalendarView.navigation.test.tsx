import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import CalendarView from './CalendarView';

afterEach(() => cleanup());

function renderCalendarView() {
  render(<CalendarView />);
}

describe('agenda month navigation', () => {
  it('shows September 2026 and navigates backward and forward one month', () => {
    renderCalendarView();

    expect(screen.getByText('Setembro de 2026')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Mês anterior' }));
    expect(screen.getByText('Agosto de 2026')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
    expect(screen.getByText('Setembro de 2026')).toBeInTheDocument();
  });

  it('wraps across years and Today returns to September 2026', () => {
    renderCalendarView();
    const previousMonth = screen.getByRole('button', { name: 'Mês anterior' });
    const nextMonth = screen.getByRole('button', { name: 'Mês seguinte' });

    for (let month = 0; month < 9; month += 1) fireEvent.click(previousMonth);
    expect(screen.getByText('Dezembro de 2025')).toBeInTheDocument();
    fireEvent.click(nextMonth);
    expect(screen.getByText('Janeiro de 2026')).toBeInTheDocument();
    fireEvent.click(previousMonth);
    fireEvent.click(screen.getByRole('button', { name: 'Hoje' }));
    expect(screen.getByText('Setembro de 2026')).toBeInTheDocument();
  });
});
