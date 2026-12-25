import { useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import AppointmentForm from './AppointmentForm';
import { AppointmentsList } from './AppointmentsList';
import AppointmentDetails from './AppointmentDetails';
import ContactDetails from './ContactDetails';
import { type DemoContact, type JourneyStage } from './demoContacts';
import { type AppointmentStatus, type DemoAppointment } from './demoAppointments';
import type { Link } from '../ui/links';
import { Retry } from '../ui/Loaded';
import { Refused } from '../ui/refusal';
import './calendar.css';

// Fixed demonstration clock, shared with the design reference and app shell.
const demoToday = '2026-09-24';
const dateLabel = new Intl.DateTimeFormat('pt-PT', {
  day: 'numeric', month: 'long', year: 'numeric', timeZone: 'Europe/Lisbon',
});
const monthLabel = new Intl.DateTimeFormat('pt-PT', {
  month: 'long', year: 'numeric', timeZone: 'Europe/Lisbon',
});
const timeLabel = new Intl.DateTimeFormat('pt-PT', {
  hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Lisbon',
});
const dateKey = new Intl.DateTimeFormat('en-CA', {
  year: 'numeric', month: '2-digit', day: '2-digit', timeZone: 'Europe/Lisbon',
});
const localDate = (date: Date) => {
  const parts = Object.fromEntries(dateKey.formatToParts(date).map(({ type, value }) => [type, value]));
  return `${parts.year.padStart(4, '0')}-${parts.month}-${parts.day}`;
};
const displayAppointment = (appointment: DemoAppointment) => {
  const date = new Date(appointment.startsAt);
  // The end is exclusive: an event ending at midnight does not occupy the next day.
  const lastInstant = new Date(date.getTime() + (appointment.durationMinutes ?? 30) * 60000 - 1);
  return { ...appointment, date: localDate(date), lastDate: localDate(lastInstant), time: timeLabel.format(date) };
};

const normalizeSearch = (value: string) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('pt-PT').trim();

export default function CalendarView({ query = '', opens, records, contacts = [], onCreate, onStatusChange, onStageChange, today = demoToday, onMonthChange, renderBooking, renderDetails, unavailable = false, bookingUnavailable, banner }: {
  /** The appointment that a link asked for. */
  opens?: Link;
  today?: string; onMonthChange?: (month: string) => void; unavailable?: boolean; bookingUnavailable?: boolean; banner?: ReactNode;
  renderBooking?: (dismiss: () => void, created: (date: string) => void) => ReactNode;
  renderDetails?: (appointment: DemoAppointment & { date: string; time: string }, close: () => void) => ReactNode;
  query?: string; records: readonly DemoAppointment[]; onCreate?: (appointment: DemoAppointment) => void;
  onStatusChange?: (id: string, status: AppointmentStatus) => void;
  contacts?: readonly DemoContact[]; onStageChange?: (id: string, stage: JourneyStage) => void;
}) {
  const appointments = records.map(displayAppointment).sort((a, b) => a.startsAt.localeCompare(b.startsAt));
  const baseYear = Number(today.slice(0, 4)), baseMonth = Number(today.slice(5, 7)) - 1;
  const offsetOf = (date = today) => (Number(date.slice(0, 4)) - baseYear) * 12 + Number(date.slice(5, 7)) - baseMonth - 1;
  const [monthOffset, setMonthOffset] = useState(() => offsetOf(opens?.month));
  const [agendaView, setAgendaView] = useState<'Mês' | 'Lista'>('Mês');
  const [dialog, setDialog] = useState<'booking' | 'contact' | null>(null);
  const bookingTrigger = useRef<HTMLButtonElement>(null);
  const contactTrigger = useRef<HTMLButtonElement | null>(null);
  const [notice, setNotice] = useState('');
  const [contactNotice, setContactNotice] = useState('');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const detailTrigger = useRef<HTMLButtonElement | null>(null);
  const workspace = useRef<HTMLDivElement>(null);
  const [followed, setFollowed] = useState(opens);
  const [awaited, setAwaited] = useState(opens?.id);
  if (opens !== followed) {
    setFollowed(opens);
    setAwaited(opens?.id);
    if (opens) setMonthOffset(offsetOf(opens.month));
  }
  const firstDay = new Date(Date.UTC(baseYear, baseMonth + monthOffset, 1, 12));
  const visibleMonth = firstDay.toISOString().slice(0, 7);
  useEffect(() => { onMonthChange?.(visibleMonth); }, [visibleMonth, onMonthChange]);
  const month = firstDay.getUTCMonth();
  const firstWeekday = firstDay.getUTCDay();
  const lastDay = new Date(firstDay);
  lastDay.setUTCMonth(month + 1, 0);
  const weekCount = Math.ceil((firstWeekday + lastDay.getUTCDate()) / 7);
  const label = monthLabel.format(firstDay);
  const title = label.charAt(0).toUpperCase() + label.slice(1);
  const monthStart = firstDay.toISOString().slice(0, 10);
  const monthLast = lastDay.toISOString().slice(0, 10);
  const monthAppointments = appointments.filter((appointment) => appointment.date <= monthLast && appointment.lastDate >= monthStart);
  const search = normalizeSearch(query);
  const visibleAppointments = monthAppointments.filter((appointment) => normalizeSearch(`${appointment.contact} ${appointment.service}`).includes(search));
  // While staff may not see the appointments, what is open and typed stays, but nothing shows them.
  const refusal = useContext(Refused);
  const selectedAppointment = visibleAppointments.find((appointment) => appointment.id === selectedId);
  const visibleSelection = selectedAppointment?.id;
  if (awaited && visibleAppointments.some((appointment) => appointment.id === awaited)) {
    setAwaited(undefined);
    setSelectedId(awaited);
  }
  useEffect(() => {
    if (selectedId && !visibleSelection) {
      setSelectedId(null);
      if (dialog === 'contact') setDialog(null);
      if (document.activeElement === document.body) workspace.current?.focus();
    }
  }, [selectedId, visibleSelection, dialog]);
  function selectAppointment(id: string, trigger: HTMLButtonElement) {
    detailTrigger.current = trigger;
    setAwaited(undefined);
    setSelectedId(id);
  }
  function closeDetails() {
    setSelectedId(null);
    if (detailTrigger.current?.isConnected) detailTrigger.current.focus();
    else workspace.current?.focus();
  }
  function changeView(view: 'Mês' | 'Lista') {
    setSelectedId(null);
    setAgendaView(view);
  }
  const weeks = Array.from({ length: weekCount }, (_, week) =>
    Array.from({ length: 7 }, (_, weekday) => {
      const date = new Date(firstDay);
      date.setUTCDate(week * 7 + weekday - firstWeekday + 1);
      const key = date.toISOString().slice(0, 10);
      return {
        key, day: date.getUTCDate(), label: dateLabel.format(date),
        outside: date.getUTCMonth() !== month, today: key === today,
      };
    }),
  );
  return (
    <section className="agenda-page" aria-labelledby="agenda-heading">
      <div className="page-heading">
        <div>
          <h1 id="agenda-heading">Calendários</h1>
          <p className="description">Consultas, disponibilidade e acompanhamento da equipa.</p>
        </div>
        <button ref={bookingTrigger} className="primary-button" disabled={bookingUnavailable ?? unavailable} onClick={() => setDialog('booking')}>
          <span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M12 3v18M3 12h18" /></svg>Nova consulta</span>
        </button>
      </div>
      {banner}
      {dialog === 'booking' && (renderBooking ? renderBooking(() => { setDialog(null); bookingTrigger.current?.focus(); }, (date) => setMonthOffset(offsetOf(date))) : <AppointmentForm onDismiss={() => { setDialog(null); bookingTrigger.current?.focus(); }} onCreate={(appointment, date) => {
        onCreate?.(appointment);
        setMonthOffset(offsetOf(date));
        const hidden = !normalizeSearch(`${appointment.contact} ${appointment.service}`).includes(normalizeSearch(query));
        setNotice(`Consulta guardada nesta sessão.${hidden ? ' Limpe a pesquisa para a ver no calendário.' : ''}`);
      }} />)}
      {dialog === 'contact' && selectedAppointment && <ContactDetails contact={selectedAppointment.contact} service={selectedAppointment.service}
        record={contacts.find((contact) => contact.id === selectedAppointment.contactId)} onSave={onStageChange && ((id, stage) => {
          onStageChange(id, stage); setContactNotice(`Etapa ${stage} guardada nesta sessão de demonstração.`);
        })}
        onDismiss={() => { setDialog(null); contactTrigger.current?.focus(); }} />}
      {awaited && !unavailable && <p className="booking-notice" role="status">A consulta pedida não está na agenda deste mês. Pode ter mudado de data ou estar no calendário pessoal de um colega.</p>}
      {notice && <p className="booking-notice" role="status">{notice}</p>}
      {contactNotice && <p className="detail-feedback" role="status">{contactNotice}</p>}
      <div className="agenda-view-label" role="group" aria-label="Vistas da agenda">
        <button type="button" aria-pressed={agendaView === 'Mês'} onClick={() => changeView('Mês')}>Vista de calendário</button>
        <button type="button" aria-pressed={agendaView === 'Lista'} onClick={() => changeView('Lista')}>Lista de compromissos</button>
      </div>
      <div className="agenda-layout">
      <div className="agenda-workspace" ref={workspace} tabIndex={-1}>
      <div className="agenda-toolbar">
        <div className="calendar-navigation" aria-label="Navegação do calendário">
          <button className="calendar-control" onClick={() => setMonthOffset(0)}>Hoje</button>
          <button className="calendar-control" aria-label="Mês anterior" title="Mês anterior" onClick={() => setMonthOffset((offset) => offset - 1)}>‹</button>
          <h2 id="calendar-month" aria-live="polite" aria-atomic="true">{title}</h2>
          <button className="calendar-control" aria-label="Mês seguinte" title="Mês seguinte" onClick={() => setMonthOffset((offset) => offset + 1)}>›</button>
        </div>
        <label>
          <span className="sr-only">Vista da agenda</span>
          <select className="calendar-control" value={agendaView} onChange={(event) => changeView(event.target.value === 'Lista' ? 'Lista' : 'Mês')}>
            <option>Mês</option><option>Lista</option>
          </select>
        </label>
        <p><i className="status-dot" aria-hidden="true" />Consultas · Europe/Lisbon</p>
      </div>
      {refusal ? <div className="empty"><p role="alert">{refusal.reason}</p><Retry reading={refusal.reading} onRetry={refusal.onRetry} /></div>
        : agendaView === 'Lista' ? <AppointmentsList appointments={visibleAppointments} month={title} selectedId={selectedId} onSelect={selectAppointment} /> : <div className="month-scroll" role="region" aria-label="Calendário mensal, deslocável na horizontal" tabIndex={0}>
        <table className="month-calendar" aria-labelledby="calendar-month">
          <thead>
            <tr>{['Dom.', 'Seg.', 'Ter.', 'Qua.', 'Qui.', 'Sex.', 'Sáb.'].map((day) => (
              <th scope="col" key={day}>{day}</th>
            ))}</tr>
          </thead>
          <tbody>
            {weeks.map((week) => (
              <tr key={week[0].key}>
                {week.map((date) => (
                  <td key={date.key} className={`${date.outside ? 'outside' : ''}${date.today ? ' today' : ''}`}>
                    <div className="month-day">
                      <time dateTime={date.key} aria-label={date.label} aria-current={date.today ? 'date' : undefined}>
                        {date.day}
                      </time>
                      {!date.outside && visibleAppointments.filter((appointment) => appointment.date <= date.key && appointment.lastDate >= date.key).map((appointment) => (
                        <article className={`month-event${appointment.status === 'Compareceu' ? ' attended' : ''}${selectedId === appointment.id ? ' selected' : ''}`} key={appointment.id}
                          aria-label={`${appointment.date === date.key ? appointment.time : 'Continuação'} ${appointment.service} — ${appointment.contact}`}>
                          <button type="button" aria-label={`${appointment.date === date.key ? appointment.time : 'Continuação'} ${appointment.service} — ${appointment.contact}`}
                            aria-expanded={selectedId === appointment.id} aria-controls={selectedId === appointment.id ? 'appointment-details' : undefined}
                            onClick={(event) => selectAppointment(appointment.id, event.currentTarget)}>
                          {appointment.date === date.key ? <time dateTime={appointment.startsAt}>{appointment.time}</time> : <span>Continuação</span>} <span>{appointment.service}</span>
                          <small>
                            <span className="month-event-contact">{appointment.contact}</span>
                            <span className="month-event-status">{appointment.syncLabel ?? appointment.status}</span>
                          </small>
                          </button>
                        </article>
                      ))}
                    </div>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>}
      {!unavailable && monthAppointments.length === 0 && <p className={`agenda-empty${agendaView === 'Lista' ? ' agenda-list-empty' : ''}`}>Nenhuma consulta neste mês.</p>}
      {!unavailable && monthAppointments.length > 0 && visibleAppointments.length === 0 && <p className={`agenda-empty${agendaView === 'Lista' ? ' agenda-list-empty' : ''}`} role="status">Nenhuma consulta corresponde à pesquisa.</p>}
      </div>
      {selectedAppointment && (renderDetails ? renderDetails(selectedAppointment, closeDetails) : <AppointmentDetails key={selectedAppointment.id} appointment={selectedAppointment} onClose={closeDetails}
        onStatusChange={onStatusChange} onOpenContact={(trigger) => { contactTrigger.current = trigger; setDialog('contact'); }} />)}
      </div>
    </section>
  );
}
