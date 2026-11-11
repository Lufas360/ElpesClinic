import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import CalendarView from './CalendarView';
import type { DemoAppointment } from './demoAppointments';

afterEach(cleanup);

const overnight: DemoAppointment = {
  id: 'fictional-overnight', contact: 'Contacto Teste', service: 'Consulta Teste',
  startsAt: '2026-09-30T22:30:00Z', durationMinutes: 90, status: 'Confirmado',
};

it('shows a consultation continuing into the visible month in both views', () => {
  render(<CalendarView today="2026-10-01" records={[overnight]} />);
  const day = screen.getByLabelText('1 de outubro de 2026').closest('td')!;
  expect(within(day).getByRole('button', { name: /Consulta Teste — Contacto Teste/ })).toBeInTheDocument();
  expect(screen.queryByText('Nenhuma consulta neste mês.')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Lista de compromissos' }));
  expect(screen.getAllByRole('button', { name: /Consulta Teste — Contacto Teste/ })).toHaveLength(1);
});

it('renders each occupied day but excludes the exclusive midnight end', () => {
  render(<CalendarView today="2026-09-24" records={[{ ...overnight, startsAt: '2026-09-23T22:30:00Z', durationMinutes: 1470 }]} />);
  for (const day of [23, 24]) {
    const cell = screen.getByLabelText(`${day} de setembro de 2026`).closest('td')!;
    expect(within(cell).getByRole('button', { name: /Consulta Teste — Contacto Teste/ })).toBeInTheDocument();
  }
  const next = screen.getByLabelText('25 de setembro de 2026').closest('td')!;
  expect(within(next).queryByRole('button')).not.toBeInTheDocument();
});

it('does not show an event ending exactly at the start of the month', () => {
  render(<CalendarView today="2026-10-01" records={[{ ...overnight, durationMinutes: 30 }]} />);
  expect(screen.queryByRole('article')).not.toBeInTheDocument();
  expect(screen.getByText('Nenhuma consulta neste mês.')).toBeInTheDocument();
});
