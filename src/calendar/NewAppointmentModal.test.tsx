import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { NewAppointmentModal } from './NewAppointmentModal';
import CalendarView from './CalendarView';

afterEach(() => cleanup());

describe('NewAppointmentModal', () => {
  it('shows the appointment form and closes from Cancel', () => {
    const onClose = vi.fn();
    const onSave = vi.fn();

    render(<NewAppointmentModal isOpen onClose={onClose} onSave={onSave} />);

    expect(screen.getByRole('dialog', { name: 'Nova consulta' })).toBeInTheDocument();
    expect(screen.getByLabelText('Nome')).toHaveAttribute('placeholder', 'Nome completo');
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }));
    expect(onClose).toHaveBeenCalledOnce();
    expect(onSave).not.toHaveBeenCalled();
  });

  it('submits the appointment to its owner and closes', () => {
    const onClose = vi.fn();
    const onSave = vi.fn();

    render(<NewAppointmentModal isOpen onClose={onClose} onSave={onSave} />);
    fireEvent.change(screen.getByLabelText('Nome'), { target: { value: 'Contacto de teste' } });
    fireEvent.change(screen.getByLabelText('Data'), { target: { value: '2026-10-01' } });
    fireEvent.change(screen.getByLabelText('Hora'), { target: { value: '16:30' } });
    fireEvent.click(screen.getByRole('button', { name: 'Guardar consulta' }));

    expect(onSave).toHaveBeenCalledWith({
      date: '2026-10-01',
      time: '16:30',
      name: 'Contacto de teste',
      service: 'Consulta de avaliação',
      status: 'Confirmada',
    });
    expect(onClose).toHaveBeenCalledOnce();
    expect(screen.queryByText(/agenda real ainda não está ligada/i)).not.toBeInTheDocument();
  });
});

describe('appointment creation from the agenda', () => {
  it('adds the submitted appointment to the visible month list', () => {
    render(<CalendarView />);

    fireEvent.click(screen.getByRole('button', { name: /nova consulta/i }));
    fireEvent.change(screen.getByLabelText('Nome'), { target: { value: 'Contacto de teste' } });
    fireEvent.change(screen.getByLabelText('Data'), { target: { value: '2026-09-30' } });
    fireEvent.change(screen.getByLabelText('Hora'), { target: { value: '16:30' } });
    fireEvent.click(screen.getByRole('button', { name: 'Guardar consulta' }));

    expect(screen.getByRole('button', { name: /Contacto de teste/ })).toBeInTheDocument();
    expect(screen.getByText('30/09/2026')).toBeInTheDocument();
    expect(screen.queryByText(/a agenda real ainda não está ligada/i)).not.toBeInTheDocument();
  });
});
