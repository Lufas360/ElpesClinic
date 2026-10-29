import { useEffect, useRef } from 'react';
import type { Schemas } from '../api/client';
import './appointment-form.css';

type Item = Schemas['ReconciliationItem'];
const labels: Record<Item['status'], string> = {
  MATCHED: 'Sincronizada', BACKEND_ONLY: 'Só no backend', GOOGLE_ONLY: 'Só no Google',
  UNVERIFIED: 'Por confirmar', MOVED_IN_GOOGLE: 'Alterada no Google',
  CANCELLED_IN_GOOGLE: 'Cancelada no Google', CANCELLED_IN_BACKEND: 'Cancelada no backend',
  CANCELLED: 'Cancelada',
};
const dateTime = new Intl.DateTimeFormat('pt-PT', {
  dateStyle: 'short', timeStyle: 'short', timeZone: 'Europe/Lisbon',
});

export default function ReconciliationReviewDialog({ items, onDismiss }: {
  items: readonly Item[]; onDismiss: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const close = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const node = dialog.current;
    node?.showModal();
    close.current?.focus();
    return () => node?.close();
  }, []);
  function dismiss() { dialog.current?.close(); onDismiss(); }
  return <dialog ref={dialog} className="appointment-dialog reconciliation-dialog frame" aria-labelledby="reconciliation-title"
    onCancel={(event) => { event.preventDefault(); dismiss(); }}
    onClick={(event) => { if (event.target === event.currentTarget) dismiss(); }}>
    <div className="booking-inner">
      <div className="sheet-handle" aria-hidden="true" />
      <button ref={close} type="button" className="booking-close" aria-label="Fechar janela" onClick={dismiss}>×</button>
      <p className="eyebrow">ELPES CLINIC / AGENDA</p>
      <h2 id="reconciliation-title">Sincronizar consultas</h2>
      <p>Reveja os registos abaixo. Esta revisão não altera os calendários.</p>
      <ul className="reconciliation-list" aria-label="Diferenças entre backend e Google Calendar">
        {items.map((item) => <li key={`${item.calendar}:${item.appointment_id ?? item.google_event_id}`}>
          <strong>{item.contact_name ?? item.title}</strong>
          <span>{dateTime.format(new Date(item.starts_at))} · {item.calendar_name}</span>
          <small>{labels[item.status]}{!item.calendar_active ? ' · Calendário inativo' : ''}</small>
        </li>)}
      </ul>
      <div className="booking-actions"><button type="button" className="secondary-button" onClick={dismiss}><span>Fechar</span></button></div>
    </div>
  </dialog>;
}
