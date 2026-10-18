import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import CalendarView from './CalendarView';

afterEach(() => cleanup());

describe('agenda appointments', () => {
  it('renders the month appointments and filters them when the month changes', () => {
    render(<CalendarView />);

    expect(screen.getByRole('button', { name: /Rita Martins/ })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
    expect(screen.getByText('Outubro de 2026')).toBeInTheDocument();
    expect(screen.getByText('Não existem consultas neste mês.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Rita Martins/ })).not.toBeInTheDocument();
  });
});
