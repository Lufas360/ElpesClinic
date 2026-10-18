import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { NewAppointmentModal } from './NewAppointmentModal';
import { bookingOptions } from '../api/booking';
vi.mock('../api/booking', async (importOriginal) => ({ ...await importOriginal<typeof import('../api/booking')>(), bookingOptions: vi.fn(async () => ({
  staffId: 'staff-test',
  calendars: [{ id: 'calendar', label: 'Consultas', time_zone: 'Europe/Lisbon' }],
  services: [{ id: 'service', label: 'Consulta de avaliação', code: 'avaliacao' }],
})) }));

afterEach(() => cleanup());

describe('NewAppointmentModal', () => {
  it('uses Clínica automatically when other calendars are available', async () => {
    vi.mocked(bookingOptions).mockResolvedValueOnce({ staffId: 'staff-test',
      calendars: [{ id: 'other', label: 'Outra agenda', time_zone: 'Europe/Lisbon' },
        { id: 'clinic', label: 'Clínica', time_zone: 'Europe/Lisbon' }],
      services: [{ id: 'service', code: 'avaliacao', label: 'Consulta de avaliação' }],
    });
    const onSave = vi.fn();
    render(<NewAppointmentModal isOpen onClose={vi.fn()} onSave={onSave} />);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Guardar consulta' })).toBeEnabled());
    expect(screen.queryByRole('combobox', { name: 'Calendário' })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Nome'), { target: { value: 'Contacto fictício' } });
    fireEvent.change(screen.getByLabelText('Data'), { target: { value: '2026-10-18' } });
    fireEvent.change(screen.getByLabelText('Hora'), { target: { value: '20:00' } });
    fireEvent.click(screen.getByRole('button', { name: 'Guardar consulta' }));
    await waitFor(() => expect(onSave).toHaveBeenCalledWith(expect.any(Object), 'clinic', 'service', expect.any(String)));
  });

  it('does not silently choose an unrelated calendar when the clinic is ambiguous', async () => {
    vi.mocked(bookingOptions).mockResolvedValueOnce({ staffId: 'staff-test',
      calendars: [{ id: 'a', label: 'Agenda A', time_zone: 'Europe/Lisbon' },
        { id: 'b', label: 'Agenda B', time_zone: 'Europe/Lisbon' }],
      services: [{ id: 'service', code: 'avaliacao', label: 'Consulta de avaliação' }],
    });
    render(<NewAppointmentModal isOpen onClose={vi.fn()} onSave={vi.fn()} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível identificar o calendário da clínica.');
    expect(screen.getByRole('button', { name: 'Guardar consulta' })).toBeDisabled();
  });
  it('shows the appointment form and closes from Cancel', async () => {
    const onClose = vi.fn();
    const onSave = vi.fn();

    render(<NewAppointmentModal isOpen onClose={onClose} onSave={onSave} />);

    expect(screen.getByRole('dialog', { name: 'Nova consulta' })).toBeInTheDocument();
    await screen.findByRole('option', { name: 'Consulta de avaliação' });
    expect(screen.getByLabelText('Nome')).toHaveAttribute('placeholder', 'Nome completo');
    expect(screen.queryByRole('combobox', { name: 'Calendário' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }));
    expect(onClose).toHaveBeenCalledOnce();
    expect(onSave).not.toHaveBeenCalled();
  });

  it('submits the appointment to its owner and closes after confirmation', async () => {
    const onClose = vi.fn();
    const onSave = vi.fn();

    render(<NewAppointmentModal isOpen onClose={onClose} onSave={onSave} />);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Guardar consulta' })).toBeEnabled());
    fireEvent.change(screen.getByLabelText('Nome'), { target: { value: 'Contacto de teste' } });
    fireEvent.change(screen.getByLabelText('Data'), { target: { value: '2026-10-01' } });
    fireEvent.change(screen.getByLabelText('Hora'), { target: { value: '16:30' } });
    fireEvent.click(screen.getByRole('button', { name: 'Guardar consulta' }));

    await waitFor(() => expect(onSave).toHaveBeenCalledWith({
      date: '2026-10-01',
      time: '16:30',
      name: 'Contacto de teste',
      service: 'Consulta de avaliação',
      status: 'Confirmada',
    }, 'calendar', 'service', expect.any(String)));
    await waitFor(() => expect(onClose).toHaveBeenCalledOnce());
    expect(screen.queryByText(/agenda real ainda não está ligada/i)).not.toBeInTheDocument();
  });
});

// End-to-end component coverage of creation and reload is in CalendarView.api.test.tsx.
