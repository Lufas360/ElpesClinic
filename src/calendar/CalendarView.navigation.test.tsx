import { cleanup, fireEvent, render as testingRender, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import CalendarView from './CalendarView';
import { ApiProvider } from '../api/provider';
vi.mock('../api/queries', () => ({ queryKeys: { appointments: ['appointments'] },
  useAppointments: () => ({ data: [], isPending: false, isError: false }) }));
const render = (element: React.ReactNode) => testingRender(<ApiProvider>{element}</ApiProvider>);

afterEach(() => { cleanup(); vi.unstubAllEnvs(); });

function renderCalendarView() {
  render(<CalendarView />);
}

describe('agenda month navigation', () => {
  it('opens and returns to the Lisbon month at a boundary with another browser timezone', () => {
    vi.stubEnv('TZ', 'America/Los_Angeles');
    vi.setSystemTime(new Date('2026-09-30T23:30:00Z'));
    renderCalendarView();
    expect(screen.getByText('Outubro de 2026')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Mês anterior' }));
    expect(screen.getByText('Setembro de 2026')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Hoje' }));
    expect(screen.getByText('Outubro de 2026')).toBeInTheDocument();
  });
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
