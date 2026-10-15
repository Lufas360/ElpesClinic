import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { NewAppointmentModal } from './NewAppointmentModal';
import CalendarView from './CalendarView';

afterEach(cleanup);

describe('NewAppointmentModal', () => {
  it('shows the appointment form and closes from Cancel', () => {
    const onClose = vi.fn();

    render(<NewAppointmentModal isOpen onClose={onClose} />);

    expect(screen.getByRole('dialog', { name: 'Nova consulta' })).toBeInTheDocument();
    expect(screen.getByLabelText('Nome')).toHaveAttribute('placeholder', 'Nome completo');
    expect(screen.getByLabelText('Data')).toHaveValue('');
    expect(screen.getByLabelText('Hora')).toHaveValue('');
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }));
    expect(onClose).toHaveBeenCalledOnce();
  });

  it('does not claim to save while the real calendar is disconnected', () => {
    const onClose = vi.fn();

    render(<NewAppointmentModal isOpen onClose={onClose} />);
    fireEvent.change(screen.getByLabelText('Nome'), { target: { value: 'Contacto de teste' } });
    fireEvent.change(screen.getByLabelText('Data'), { target: { value: '2026-10-01' } });
    fireEvent.change(screen.getByLabelText('Hora'), { target: { value: '16:30' } });
    fireEvent.change(screen.getByLabelText('Consulta'), { target: { value: 'Consulta de avaliação' } });
    fireEvent.click(screen.getByRole('button', { name: 'Guardar consulta' }));

    expect(screen.getByRole('alert')).toHaveTextContent('A agenda real ainda não está ligada. A consulta não foi guardada.');
    expect(onClose).not.toHaveBeenCalled();
  });
});

describe('appointment creation from the agenda', () => {
  it('opens from the Agenda button without showing fixture appointments', () => {
    render(<CalendarView />);

    fireEvent.click(screen.getByRole('button', { name: /nova consulta/i }));
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.getAllByRole('row')).toHaveLength(1);
  });
});
