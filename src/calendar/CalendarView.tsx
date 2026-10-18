import { useEffect, useMemo, useRef, useState } from 'react';
import { AppointmentsList } from './AppointmentsList';
import type { Appointment } from './AppointmentsList';
import { NewAppointmentModal } from './NewAppointmentModal';
import { AppointmentDetails } from './AppointmentDetails';
import { queryKeys, useAppointments } from '../api/queries';
import { bookAppointment, lisbonInstant } from '../api/booking';
import { useQueryClient } from '@tanstack/react-query';

const stateLabels: Record<string, string> = { CONFIRMED: 'Confirmada', CANCELLED: 'Cancelado', ATTENDED: 'Compareceu', NO_SHOW: 'Não compareceu', EXPIRED: 'Expirado' };

function todayMonth() {
  const [year, month] = new Date().toLocaleDateString('sv-SE', { timeZone: 'Europe/Lisbon' }).split('-').map(Number);
  return new Date(year, month - 1, 1);
}

export default function CalendarView() {
  const queryClient = useQueryClient();
  const [agendaView, setAgendaView] = useState<'Mês' | 'Lista'>('Lista');
  const [isAppointmentModalOpen, setIsAppointmentModalOpen] = useState(false);
  const [selectedAppointment, setSelectedAppointment] = useState<Appointment | null>(null);
  const detailTrigger = useRef<HTMLButtonElement | null>(null);

  function closeDetails() {
    setSelectedAppointment(null);
    detailTrigger.current?.focus();
  }

  function changeView(view: 'Mês' | 'Lista') {
    setSelectedAppointment(null);
    setAgendaView(view);
  }
  const [localStates, setLocalStates] = useState<Record<string, string>>({});
  const [exampleStages, setExampleStages] = useState<Record<string, string>>({});
  const [currentDate, setCurrentDate] = useState(() => {
    const saved = localStorage.getItem('elpes-agenda-month');
    if (saved && /^\d{4}-(0[1-9]|1[0-2])$/.test(saved)) {
      const [year, month] = saved.split('-').map(Number);
      if (year >= 1900) return new Date(year, month - 1, 1);
    }
    return todayMonth();
  });
  useEffect(() => {
    localStorage.setItem('elpes-agenda-month', `${currentDate.getFullYear()}-${String(currentDate.getMonth() + 1).padStart(2, '0')}`);
  }, [currentDate]);
  const monthLabel = currentDate.toLocaleDateString('pt-PT', {
    month: 'long',
    year: 'numeric',
  });
  const formattedMonthLabel = monthLabel.charAt(0).toLocaleUpperCase('pt-PT') + monthLabel.slice(1);
  const start = lisbonInstant(`${currentDate.getFullYear()}-${String(currentDate.getMonth() + 1).padStart(2, '0')}-01`, '00:00');
  const nextMonth = new Date(currentDate.getFullYear(), currentDate.getMonth() + 1, 1);
  const end = lisbonInstant(`${nextMonth.getFullYear()}-${String(nextMonth.getMonth() + 1).padStart(2, '0')}-01`, '00:00');
  const agenda = useAppointments(start, end);
  const visibleAppointments = useMemo(() => (agenda.data ?? []).map((record): Appointment => {
    const instant = new Date(record.starts_at);
    return {
      id: record.id,
      contactId: record.contact,
      contactSource: record.contact_source,
      contactStage: exampleStages[record.contact] ?? record.contact_stage,
      date: instant.toLocaleDateString('sv-SE', { timeZone: 'Europe/Lisbon' }),
      time: instant.toLocaleTimeString('pt-PT', { timeZone: 'Europe/Lisbon', hour: '2-digit', minute: '2-digit' }),
      name: record.contact_name, service: record.service_name ?? 'Consulta',
      status: localStates[record.id] ?? (record.sync_state === 'SYNCED' ? stateLabels[record.state] : 'Sincronização por confirmar'),
      durationMinutes: (Date.parse(record.ends_at) - Date.parse(record.starts_at)) / 60000,
      calendar: record.calendar_name, owner: record.owner_name, guests: [record.contact_name],
    };
  }), [agenda.data, localStates, exampleStages]);

  function changeMonth(offset: number) {
    setSelectedAppointment(null);
    setCurrentDate((current) => new Date(current.getFullYear(), current.getMonth() + offset, 1));
  }

  function handleToday() {
    setSelectedAppointment(null);
    setCurrentDate(todayMonth());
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
          onClick={() => changeView('Mês')}
        >
          Vista de calendário
        </button>
        <button
          className={agendaView === 'Lista' ? 'active' : ''}
          onClick={() => changeView('Lista')}
        >
          Lista de compromissos
        </button>
      </div>

      <div className={`calendar-layout${selectedAppointment ? ' has-detail' : ''}`}>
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
                onChange={(event) => changeView(event.target.value as 'Mês' | 'Lista')}
              >
                <option value="Mês">Mês</option>
                <option value="Lista">Lista</option>
              </select>
            </label>
            <span className="calendar-key">
              <i className="dot" /> Consultas <span className="muted">· Europe/Lisbon</span>
            </span>
          </div>

          {agenda.isPending ? <p role="status">A carregar consultas…</p> : agenda.isError ? <p role="alert">Não foi possível carregar as consultas. <button type="button" onClick={() => void agenda.refetch()}>Tentar novamente</button></p> : agendaView === 'Mês' ? (
            <div className="month-scroll">
              <div style={{ padding: '20px', textAlign: 'center', color: 'var(--muted)' }}>
                [ Componente original da Vista de Calendário Mensal ]
              </div>
            </div>
          ) : (
            <AppointmentsList appointments={visibleAppointments} onSelect={(appointment, trigger) => {
              detailTrigger.current = trigger;
              setSelectedAppointment(appointment);
            }} />
          )}
        </section>
        {selectedAppointment && <AppointmentDetails appointment={selectedAppointment} onClose={closeDetails}
          onSaveContactStage={(stage) => {
            if (selectedAppointment.contactId) setExampleStages((current) => ({ ...current, [selectedAppointment.contactId!]: stage }));
            setSelectedAppointment({ ...selectedAppointment, contactStage: stage });
          }}
          onStatusChange={(status) => {
            const updated = { ...selectedAppointment, status };
            if (selectedAppointment.id) setLocalStates((current) => ({ ...current, [selectedAppointment.id!]: status }));
            setSelectedAppointment(updated);
          }} />}
      </div>
      <NewAppointmentModal
        isOpen={isAppointmentModalOpen}
        onClose={() => setIsAppointmentModalOpen(false)}
        onSave={async (appointment, calendarId, serviceId, requestKey) => {
          const startsAt = lisbonInstant(appointment.date, appointment.time);
          await bookAppointment({ contact_name: appointment.name, calendar: calendarId, service: serviceId,
            starts_at: startsAt, ends_at: new Date(Date.parse(startsAt) + 30 * 60000).toISOString(), client_request_key: requestKey });
          const [year, month] = appointment.date.split('-').map(Number);
          setCurrentDate(new Date(year, month - 1, 1));
          setAgendaView('Lista');
          setSelectedAppointment(null);
          await queryClient.invalidateQueries({ queryKey: queryKeys.appointments });
        }}
      />
    </>
  );
}
