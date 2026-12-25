import { useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { Refused } from '../ui/refusal';
import { appointmentStates, isAppointmentStatus, type AppointmentStatus, type DemoAppointment } from './demoAppointments';
import './appointment-details.css';

const icons = {
  calendar: 'M4 5h16v16H4zM4 10h16M8 3v4M16 3v4',
  contact: 'M16 21v-3a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v3M9 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8M17 3a4 4 0 0 1 0 7M22 21v-3a4 4 0 0 0-3-4',
  room: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  origin: 'M3 4h5v16H3zM10 4h5v11h-5zM17 4h4v14h-4z',
};
const indicated = (value?: string) => value?.trim() || 'Não indicado';

export default function AppointmentDetails({ appointment, onClose, onStatusChange, onOpenContact, connected = false, actions, disabledStatuses = [] }: {
  appointment: DemoAppointment & { date: string; time: string };
  onClose: () => void;
  onStatusChange?: (id: string, status: AppointmentStatus, trigger: HTMLSelectElement) => void;
  disabledStatuses?: readonly AppointmentStatus[];
  onOpenContact?: (trigger: HTMLButtonElement) => void;
  connected?: boolean; actions?: ReactNode;
}) {
  const closeButton = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLElement>(null);
  const [feedback, setFeedback] = useState('');
  const refused = useContext(Refused) !== undefined;
  useEffect(() => {
    closeButton.current?.focus();
    if (panel.current) panel.current.scrollTop = 0;
  }, [appointment.id]);
  useEffect(() => {
    function escape(event: KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented || document.querySelector('dialog[open]')) return;
      event.preventDefault();
      onClose();
    }
    document.addEventListener('keydown', escape);
    return () => document.removeEventListener('keydown', escape);
  }, [onClose]);
  const duration = appointment.durationMinutes && appointment.durationMinutes > 0 ? `${appointment.durationMinutes} min` : 'Não indicado';
  const fields = [
    ['calendar', 'Hora do compromisso', <>{appointment.date.split('-').reverse().join('/')} · {appointment.time} · <span aria-label={`Duração: ${duration}`}>{duration}</span></>],
    ['contact', 'Nome do contacto', indicated(appointment.contact)],
    ['contact', 'Proprietário do compromisso', indicated(appointment.owner)],
    ['calendar', 'Calendário', indicated(appointment.calendar)],
    ['contact', 'Convidados', indicated(appointment.guests?.filter((guest) => guest.trim()).join(', '))],
    ['room', 'Gabinete', indicated(appointment.room)],
    ['origin', 'Origem', indicated(appointment.origin)],
  ] as const;
  return (
    <aside ref={panel} id="appointment-details" className="appointment-details" aria-label="Detalhes da consulta" hidden={refused}>
      <header><h3>Ver detalhes</h3><button ref={closeButton} type="button" aria-label="Fechar detalhes" onClick={onClose}>×</button></header>
      <div className="detail-content">
        <span className="appointment-state">Compromisso</span>
        <h2>{appointment.service}</h2>
        <dl>{fields.map(([icon, label, value]) => (
          <div className="detail-field" key={label}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d={icons[icon]} /></svg>
            <div><dt>{label}</dt><dd>{value}</dd></div>
          </div>
        ))}</dl>
        <label className="detail-status">Estado
          <select value={appointment.status} disabled={!onStatusChange} onChange={(event) => {
            const status = event.target.value;
            if (!isAppointmentStatus(status) || status === appointment.status || !onStatusChange) return;
            onStatusChange(appointment.id, status, event.currentTarget);
            if (!connected) setFeedback(`Estado atualizado para ${status} nesta sessão de demonstração.`);
          }}>{appointmentStates.map((status) => <option key={status} disabled={disabledStatuses.includes(status)}>{status}</option>)}</select>
        </label>
        <p className="detail-note">{connected ? `${appointment.syncLabel ?? "Google Calendar"} · Europe/Lisbon` : "Exemplo local · Não altera calendários reais. · Europe/Lisbon"}</p>
        {actions}
        <p className="detail-feedback" role="status">{feedback}</p>
      </div>
      {onOpenContact && <footer><button type="button" className="secondary-button" onClick={(event) => onOpenContact(event.currentTarget)}><span>Abrir contacto</span></button></footer>}
    </aside>
  );
}
