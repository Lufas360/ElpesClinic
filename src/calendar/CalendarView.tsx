import { useMemo, useState } from 'react';
import { AppointmentsList } from './AppointmentsList';
import type { Appointment } from './AppointmentsList';
import { NewAppointmentModal } from './NewAppointmentModal';

const sampleAppointments: Appointment[] = [
  { date: '2026-09-24', time: '09:00', name: 'Rita Martins', service: 'Consulta de avaliação', status: 'Confirmada' },
  { date: '2026-09-25', time: '11:30', name: 'João Silva', service: 'Consulta de seguimento', status: 'Confirmada' },
  { date: '2026-09-28', time: '15:00', name: 'Inês Costa', service: 'Primeira consulta', status: 'Confirmada' },
];

export default function CalendarView() {
  const [agendaView, setAgendaView] = useState<'Mês' | 'Lista'>('Lista');
  const [isAppointmentModalOpen, setIsAppointmentModalOpen] = useState(false);
  const [appointments, setAppointments] = useState<Appointment[]>(sampleAppointments);
  const [currentDate, setCurrentDate] = useState(() => new Date(2026, 8, 1));
  const monthLabel = currentDate.toLocaleDateString('pt-PT', {
    month: 'long',
    year: 'numeric',
  });
  const formattedMonthLabel = monthLabel.charAt(0).toLocaleUpperCase('pt-PT') + monthLabel.slice(1);
  const visibleAppointments = useMemo(() => {
    const monthPrefix = `${currentDate.getFullYear()}-${String(currentDate.getMonth() + 1).padStart(2, '0')}`;
    return appointments.filter((appointment) => appointment.date.startsWith(monthPrefix));
  }, [appointments, currentDate]);

  function changeMonth(offset: number) {
    setCurrentDate((current) => new Date(current.getFullYear(), current.getMonth() + offset, 1));
  }

  function handleToday() {
    setCurrentDate(new Date(2026, 8, 1));
  }

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Calendários</h1>
          <p className="description">Consultas, disponibilidade e acompanhamento da equipa.</p>
        </div>
        <button className="primary-button" type="button" onClick={() => setIsAppointmentModalOpen(true)}>
          <span><span aria-hidden="true">+</span> Nova consulta</span>
        </button>
      </div>

      <div className="workspace-tabs">
        <button
          className={agendaView === 'Mês' ? 'active' : ''}
          onClick={() => setAgendaView('Mês')}
        >
          Vista de calendário
        </button>
        <button
          className={agendaView === 'Lista' ? 'active' : ''}
          onClick={() => setAgendaView('Lista')}
        >
          Lista de compromissos
        </button>
      </div>

      <div className="calendar-layout">
        <section className="calendar-workspace">
          <div className="work-toolbar">
            <div className="toolbar-group">
              <button className="control" onClick={handleToday}>Hoje</button>
              <button className="control" aria-label="Mês anterior" onClick={() => changeMonth(-1)}>&lt;</button>
              <strong className="month-label" aria-live="polite">{formattedMonthLabel}</strong>
              <button className="control" aria-label="Mês seguinte" onClick={() => changeMonth(1)}>&gt;</button>
            </div>
            <label className="toolbar-group">
              <span className="sr-only">Vista da agenda</span>
              <select
                className="control"
                value={agendaView}
                onChange={(event) => setAgendaView(event.target.value as 'Mês' | 'Lista')}
              >
                <option value="Mês">Mês</option>
                <option value="Lista">Lista</option>
              </select>
            </label>
            <span className="calendar-key">
              <i className="dot" /> Consultas <span className="muted">· Europe/Lisbon</span>
            </span>
          </div>

          {agendaView === 'Mês' ? (
            <div className="month-scroll">
              <div style={{ padding: '20px', textAlign: 'center', color: 'var(--muted)' }}>
                [ Componente original da Vista de Calendário Mensal ]
              </div>
            </div>
          ) : (
            <AppointmentsList appointments={visibleAppointments} />
          )}
        </section>
      </div>
      <NewAppointmentModal
        isOpen={isAppointmentModalOpen}
        onClose={() => setIsAppointmentModalOpen(false)}
        onSave={(appointment) => setAppointments((current) => [appointment, ...current])}
      />
    </>
  );
}
