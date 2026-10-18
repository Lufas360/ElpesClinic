import { cleanup, fireEvent, render as testingRender, screen, within } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import CalendarView from './CalendarView';
import { AppointmentContactDialog } from './AppointmentContactDialog';
import { ApiProvider } from '../api/provider';
import { agendaFixtures } from '../test/agenda-fixtures';
vi.mock('../api/queries', () => ({ queryKeys: { appointments: ['appointments'] },
  useAppointments: () => ({ data: agendaFixtures, isPending: false, isError: false }) }));
vi.mock('../api/booking', async (importOriginal) => ({ ...await importOriginal<typeof import('../api/booking')>(),
  bookingOptions: async () => ({ calendars: [], services: [], staffId: 'staff-test' }) }));
const render = (element: React.ReactNode) => testingRender(<ApiProvider>{element}</ApiProvider>);

afterEach(cleanup);

it('preserves an existing Acompanhamento stage until a supported example stage is explicitly chosen', () => {
  const save = vi.fn();
  render(<AppointmentContactDialog appointment={{ name: 'Contacto fictício', date: '2026-09-24', time: '09:00', service: 'Consulta', status: 'Confirmada', contactStage: 'ACOMPANHAMENTO' }} onClose={vi.fn()} onSaveStage={save} />);
  expect(screen.getByRole('combobox', { name: 'Etapa da jornada' })).toHaveValue('ACOMPANHAMENTO');
  expect(screen.getByRole('option', { name: 'Acompanhamento (etapa atual)' })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Guardar no exemplo' })).toBeDisabled();
  fireEvent.change(screen.getByRole('combobox', { name: 'Etapa da jornada' }), { target: { value: 'PENDENCIA' } });
  fireEvent.click(screen.getByRole('button', { name: 'Guardar no exemplo' }));
  expect(save).toHaveBeenCalledWith('PENDENCIA');
});

it('opens appointment details and returns focus when closed with Escape', () => {
  render(<CalendarView />);
  const trigger = screen.getByRole('button', { name: /Rita Martins/ });
  fireEvent.click(trigger);
  const panel = screen.getByRole('complementary', { name: 'Detalhes da consulta' });
  expect(within(panel).getByText('Consulta de avaliação')).toBeInTheDocument();
  expect(within(panel).getAllByText('Rita Martins').length).toBeGreaterThan(0);
  expect(within(panel).getByText(/24\/09\/2026.*09:00.*Europe\/Lisbon/)).toBeInTheDocument();
  expect(within(panel).getByRole('button', { name: 'Fechar detalhes' })).toHaveFocus();
  fireEvent.keyDown(panel, { key: 'Escape' });
  expect(screen.queryByRole('complementary')).not.toBeInTheDocument();
  expect(trigger).toHaveFocus();
});

it('shows the selected appointment and closes details when the month changes', () => {
  render(<CalendarView />);
  fireEvent.click(screen.getByRole('button', { name: /Rita Martins/ }));
  fireEvent.click(screen.getByRole('button', { name: /João Silva/ }));
  const panel = screen.getByRole('complementary', { name: 'Detalhes da consulta' });
  expect(within(panel).getAllByText('João Silva').length).toBeGreaterThan(0);
  expect(within(panel).queryByText('Rita Martins')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Mês seguinte' }));
  expect(screen.queryByRole('complementary')).not.toBeInTheDocument();
});

it('shows all operational fields from the appointment and updates its local state', () => {
  render(<CalendarView />);
  fireEvent.click(screen.getByRole('button', { name: /Rita Martins/ }));
  const panel = screen.getByRole('complementary');
  for (const label of ['Proprietário do compromisso', 'Calendário', 'Convidados', 'Gabinete', 'Origem']) {
    expect(within(panel).getByText(label)).toBeInTheDocument();
  }
  for (const value of ['Equipa clínica', 'Consultas · Google Calendar']) {
    expect(within(panel).getByText(value)).toBeInTheDocument();
  }
  expect(within(panel).getByText('Não indicado')).toBeInTheDocument();
  expect(within(panel).getByText('Não indicada')).toBeInTheDocument();
  expect(within(panel).getByText(/30 min/)).toBeInTheDocument();
  fireEvent.change(within(panel).getByRole('combobox', { name: 'Estado' }), { target: { value: 'Compareceu' } });
  expect(screen.getByRole('row', { name: /Rita Martins/ })).toHaveTextContent('Compareceu');
  fireEvent.click(within(panel).getByRole('button', { name: 'Fechar detalhes' }));
  fireEvent.click(screen.getByRole('button', { name: /Rita Martins/ }));
  expect(screen.getByRole('combobox', { name: 'Estado' })).toHaveValue('Compareceu');
});

it('opens the selected contact and returns to the panel when the contact dialog closes', () => {
  render(<CalendarView />);
  fireEvent.click(screen.getByRole('button', { name: /Rita Martins/ }));
  const openContact = screen.getByRole('button', { name: 'Abrir contacto' });
  fireEvent.click(openContact);
  const dialog = screen.getByRole('dialog', { name: 'Rita Martins' });
  expect(within(dialog).getByText('Consulta de avaliação · WhatsApp')).toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Fechar contacto' }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  expect(screen.getByRole('complementary')).toBeInTheDocument();
  expect(openContact).toHaveFocus();
});

it('matches the contact example with source, stage selection and explicit local save', () => {
  render(<CalendarView />);
  fireEvent.click(screen.getByRole('button', { name: /Rita Martins/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Abrir contacto' }));
  const dialog = screen.getByRole('dialog', { name: 'Rita Martins' });
  expect(within(dialog).getByText('CONTACTO / EXEMPLO')).toBeInTheDocument();
  expect(within(dialog).getByText('Consulta de avaliação · WhatsApp')).toBeInTheDocument();
  const stage = within(dialog).getByRole('combobox', { name: 'Etapa da jornada' });
  expect(stage).toHaveValue('NOVO_CONTACTO');
  expect(within(stage).getAllByRole('option').map((option) => option.textContent)).toEqual([
    'Novo contacto', 'Pendência', '1ª consulta marcada', 'Faltou à 1ª consulta', '1ª consulta realizada', 'Desistiu',
  ]);
  expect(within(dialog).getByText('Informação fictícia para avaliar o design.')).toBeInTheDocument();
  fireEvent.change(stage, { target: { value: 'PENDENCIA' } });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Guardar no exemplo' }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Abrir contacto' })).toHaveFocus();
  fireEvent.click(screen.getByRole('button', { name: 'Abrir contacto' }));
  expect(screen.getByRole('combobox', { name: 'Etapa da jornada' })).toHaveValue('PENDENCIA');
  fireEvent.change(screen.getByRole('combobox', { name: 'Etapa da jornada' }), { target: { value: 'DESISTIU' } });
  fireEvent.click(screen.getByRole('button', { name: 'Fechar contacto' }));
  fireEvent.click(screen.getByRole('button', { name: 'Abrir contacto' }));
  expect(screen.getByRole('combobox', { name: 'Etapa da jornada' })).toHaveValue('PENDENCIA');
});

it('returns focus to the selected name after closing with the button', () => {
  render(<CalendarView />);
  const trigger = screen.getByRole('button', { name: /Inês Costa/ });
  fireEvent.click(trigger);
  fireEvent.click(screen.getByRole('button', { name: 'Fechar detalhes' }));
  expect(screen.queryByRole('complementary')).not.toBeInTheDocument();
  expect(trigger).toHaveFocus();
});

it('dismisses with Escape when focus is outside the non-modal panel', () => {
  render(<CalendarView />);
  const trigger = screen.getByRole('button', { name: /Rita Martins/ });
  fireEvent.click(trigger);
  screen.getByRole('button', { name: 'Hoje' }).focus();
  fireEvent.keyDown(document.activeElement!, { key: 'Escape' });
  expect(screen.queryByRole('complementary')).not.toBeInTheDocument();
  expect(trigger).toHaveFocus();
});

it('leaves Escape to the booking dialog while it is open', async () => {
  render(<CalendarView />);
  fireEvent.click(screen.getByRole('button', { name: /Rita Martins/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Nova consulta' }));
  await screen.findByText('Não existem calendários ou serviços disponíveis para marcar consultas.');
  fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' });
  expect(screen.getByRole('complementary')).toBeInTheDocument();
});

it.each(['tab', 'select'])('closes stale details when changing views with %s', (control) => {
  render(<CalendarView />);
  fireEvent.click(screen.getByRole('button', { name: /Rita Martins/ }));
  const switcher = control === 'tab'
    ? screen.getByRole('button', { name: 'Vista de calendário' })
    : screen.getByRole('combobox', { name: 'Vista da agenda' });
  switcher.focus();
  if (control === 'tab') fireEvent.click(switcher);
  else fireEvent.change(switcher, { target: { value: 'Mês' } });
  expect(screen.queryByRole('complementary')).not.toBeInTheDocument();
  expect(switcher).toHaveFocus();
});
