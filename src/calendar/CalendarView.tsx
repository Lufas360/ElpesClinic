import { useState } from 'react';
import { AppointmentsList } from './AppointmentsList';
import type { Appointment } from './AppointmentsList';
import { NewAppointmentModal } from './NewAppointmentModal';

export default function CalendarView() {
  // Estado para controlar que aba está selecionada
  const [agendaView, setAgendaView] = useState<'Mês' | 'Lista'>('Lista');
  const appointments: Appointment[] = [];
  const [isAppointmentModalOpen, setIsAppointmentModalOpen] = useState(false);

  const [currentDate, setCurrentDate] = useState(() => new Date(2026, 8, 1));
  const monthLabel = currentDate.toLocaleDateString('pt-PT', {
    month: 'long',
    year: 'numeric',
  });
  const formattedMonthLabel = monthLabel.charAt(0).toLocaleUpperCase('pt-PT') + monthLabel.slice(1);

  function changeMonth(offset: number) {
    setCurrentDate((current) => new Date(current.getFullYear(), current.getMonth() + offset, 1));
  }

  function handleToday() {
    setCurrentDate(new Date(2026, 8, 1));
  }

  const visibleAppointments = appointments.filter((appointment) => {
    const dateParts = appointment.date.includes('/')
      ? appointment.date.split('/').reverse()
      : appointment.date.split('-');
    const year = Number(dateParts[0]);
    const month = Number(dateParts[1]);
    return year === currentDate.getFullYear() && month === currentDate.getMonth() + 1;
  });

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

      {/* Abas superiores */}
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
          
          {/* Barra de Ferramentas (Toolbar) */}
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
                onChange={(e) => setAgendaView(e.target.value as 'Mês' | 'Lista')}
              >
                <option value="Mês">Mês</option>
                <option value="Lista">Lista</option>
              </select>
            </label>
            <span className="calendar-key">
              <i className="dot"></i> Consultas <span className="muted">· Europe/Lisbon</span>
            </span>
          </div>

          {/* Renderização Condicional */}
          {agendaView === 'Mês' ? (
            <div className="month-scroll">
              {/* O SEU CÓDIGO DA GRELHA MENSAL ENTRA AQUI */}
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
      />
    </>
  );
}
