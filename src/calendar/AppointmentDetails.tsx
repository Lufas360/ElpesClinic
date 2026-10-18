import { useEffect, useRef } from 'react';
import type { Appointment } from './AppointmentsList';
import { AppointmentContactDialog } from './AppointmentContactDialog';
import { useState } from 'react';

const iconPaths = {
  calendar: 'M4 5h16v16H4zM4 10h16M8 3v4M16 3v4',
  contact: 'M16 21v-3a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v3M9 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8M17 3a4 4 0 0 1 0 7M22 21v-3a4 4 0 0 0-3-4',
  room: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  origin: 'M3 4h5v16H3zM10 4h5v11h-5zM17 4h4v14h-4z',
};

function DetailField({ label, value, icon }: { label: string; value: string; icon: keyof typeof iconPaths }) {
  return <div className="detail-field">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={iconPaths[icon]} /></svg>
    <div><dt>{label}</dt><dd>{value}</dd></div>
  </div>;
}

export function AppointmentDetails({ appointment, onClose, onStatusChange, onSaveContactStage }: {
  appointment: Appointment;
  onClose: () => void;
  onStatusChange: (status: string) => void;
  onSaveContactStage: (stage: string) => void;
}) {
  const [contactOpen, setContactOpen] = useState(false);
  const contactTrigger = useRef<HTMLButtonElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  useEffect(() => { closeButton.current?.focus(); }, [appointment.name, appointment.date, appointment.time]);
  useEffect(() => {
    function handleEscape(event: KeyboardEvent) {
      if (event.key === 'Escape' && !document.querySelector('dialog[open]')) {
        event.preventDefault();
        onClose();
      }
    }
    document.addEventListener('keydown', handleEscape);
    return () => document.removeEventListener('keydown', handleEscape);
  }, [onClose]);

  return (
    <aside className="appointment-panel" aria-label="Detalhes da consulta">
      <header>
        <h3>Ver detalhes</h3>
        <button ref={closeButton} className="icon-button" type="button" aria-label="Fechar detalhes" onClick={onClose}>×</button>
      </header>
      <div className="panel-content">
        <span className="chip">Compromisso</span>
        <h2>{appointment.service}</h2>
        <dl>
          <DetailField icon="calendar" label="Hora do compromisso" value={`${new Date(`${appointment.date}T12:00:00`).toLocaleDateString('pt-PT')} · ${appointment.time}${appointment.durationMinutes ? ` · ${appointment.durationMinutes} min` : ''} · Europe/Lisbon`} />
          <DetailField icon="contact" label="Nome do contacto" value={appointment.name} />
          <DetailField icon="contact" label="Proprietário do compromisso" value={appointment.owner ?? 'Não indicado'} />
          <DetailField icon="calendar" label="Calendário" value={appointment.calendar ?? 'Não indicado'} />
          <DetailField icon="contact" label="Convidados" value={appointment.guests?.join(', ') || 'Não indicados'} />
          <DetailField icon="room" label="Gabinete" value={appointment.room ?? 'Não indicado'} />
          <DetailField icon="origin" label="Origem" value={appointment.origin ?? 'Não indicada'} />
        </dl>
        <label className="status-field">Estado
          <select value={appointment.status} onChange={(event) => onStatusChange(event.target.value)}>
            {[...new Set([appointment.status, 'Confirmada', 'Cancelado', 'Compareceu', 'Não compareceu', 'Expirado'])].map((status) => <option key={status}>{status}</option>)}
          </select>
        </label>
        <p className="muted panel-note" role="status">Exemplo local · Não altera calendários reais.</p>
      </div>
      <footer><button ref={contactTrigger} type="button" className="secondary-button" onClick={() => setContactOpen(true)}><span>Abrir contacto</span></button></footer>
      {contactOpen && <AppointmentContactDialog appointment={appointment} onSaveStage={onSaveContactStage} onClose={() => {
        setContactOpen(false);
        contactTrigger.current?.focus();
      }} />}
    </aside>
  );
}
