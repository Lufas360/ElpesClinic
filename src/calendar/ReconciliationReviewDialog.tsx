import { useContext, useState } from 'react';
import type { Schemas } from '../api/client';
import { exportReconciliation, importPersonalReconciliation, importReconciliation } from '../api/booking';
import NoAccess from '../ui/NoAccess';
import { Refused } from '../ui/refusal';
import { useModal } from '../ui/useModal';
import './appointment-form.css';

export type Item = Schemas['ReconciliationItem'] & { source?: 'personal' };
const labels: Record<Item['status'], string> = {
  MATCHED: 'Sincronizada', BACKEND_ONLY: 'Só no backend', GOOGLE_ONLY: 'Só no Google',
  UNVERIFIED: 'Por confirmar', MOVED_IN_GOOGLE: 'Alterada no Google',
  CANCELLED_IN_GOOGLE: 'Cancelada no Google', CANCELLED_IN_BACKEND: 'Cancelada no backend',
  CANCELLED: 'Cancelada',
};
const dateTime = new Intl.DateTimeFormat('pt-PT', {
  dateStyle: 'short', timeStyle: 'short', timeZone: 'Europe/Lisbon',
});

export default function ReconciliationReviewDialog({ items, contacts, calendars, onSaved, onDismiss }: {
  items: readonly Item[];
  contacts: readonly { id: string; display_name: string }[];
  calendars: readonly { id: string; label: string }[];
  onSaved: () => void | Promise<unknown>;
  onDismiss: () => void;
}) {
  const dialog = useModal(), refusal = useContext(Refused);
  const [choices, setChoices] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  function dismiss() { if (!busy) onDismiss(); }
  async function save(item: Item) {
    if (busy) return;
    const key = `${item.calendar}:${item.appointment_id ?? item.google_event_id}`;
    const selected = item.pending_export_target ?? choices[key];
    if (!selected) return;
    setBusy(true); setError('');
    try {
      if (item.status === 'GOOGLE_ONLY' && item.google_event_id && item.google_etag) {
        const body = { calendar: item.calendar, google_event_id: item.google_event_id, reviewed_etag: item.google_etag, contact: selected };
        if (item.source === 'personal') await importPersonalReconciliation(body);
        else await importReconciliation(body);
      } else if (item.status === 'BACKEND_ONLY' && item.appointment_id && typeof item.appointment_version === 'number') {
        await exportReconciliation(item.appointment_id, { version: item.appointment_version, target_calendar: selected });
      }
      await onSaved();
      onDismiss();
    } catch (failure) {
      await onSaved();
      setError(failure instanceof Error ? failure.message : 'Não foi possível sincronizar esta consulta.');
    } finally { setBusy(false); }
  }
  return <dialog ref={dialog} className="appointment-dialog reconciliation-dialog frame" aria-labelledby="reconciliation-title"
    onCancel={(event) => { event.preventDefault(); dismiss(); }}
    onClick={(event) => { if (event.target === event.currentTarget) dismiss(); }}>
    {refusal && <NoAccess refusal={refusal} titleId="reconciliation-title" busy={busy} onLeave={dismiss} />}
    <div className="booking-inner" hidden={Boolean(refusal)}>
      <div className="sheet-handle" aria-hidden="true" />
      <button type="button" className="booking-close" aria-label="Fechar janela" disabled={busy} onClick={dismiss}>×</button>
      <p className="eyebrow">ELPES CLINIC / AGENDA</p>
      <h2 id={refusal ? undefined : 'reconciliation-title'}>Sincronizar consultas</h2>
      <p>Escolha cada evento a sincronizar e confirme a operação.</p>
      <ul className="reconciliation-list" aria-label="Diferenças entre backend e Google Calendar">
        {items.map((item) => { const key = `${item.calendar}:${item.appointment_id ?? item.google_event_id}`; return <li key={key}>
          <strong>{item.contact_name ?? item.title}</strong>
          <span>{dateTime.format(new Date(item.starts_at))} · {item.calendar_name}</span>
          <small>{labels[item.status]}{!item.calendar_active ? ' · Calendário inativo' : ''}</small>
          {item.status === 'GOOGLE_ONLY' && item.google_event_id && item.google_etag && <>
            <label htmlFor={`choice-${key}`}>Contacto para {item.title}</label>
            <select id={`choice-${key}`} value={choices[key] ?? ''} disabled={busy} onChange={(event) => setChoices({ ...choices, [key]: event.target.value })}>
              <option value="">Escolher contacto</option>
              {contacts.map((contact) => <option key={contact.id} value={contact.id}>{contact.display_name}</option>)}
            </select>
            <button type="button" className="secondary-button" disabled={busy || !choices[key]} onClick={() => save(item)}><span>Importar {item.title}</span></button>
          </>}
          {item.status === 'BACKEND_ONLY' && item.appointment_id && typeof item.appointment_version === 'number' && (item.sync_state === 'SYNCED' || item.sync_state === 'FAILED') && <>
            <label htmlFor={`choice-${key}`}>Calendário de destino para {item.contact_name ?? item.title}</label>
            <select id={`choice-${key}`} value={item.pending_export_target ?? choices[key] ?? ''} disabled={busy || !!item.pending_export_target} onChange={(event) => setChoices({ ...choices, [key]: event.target.value })}>
              <option value="">Escolher calendário</option>
              {calendars.map((calendar) => <option key={calendar.id} value={calendar.id}>{calendar.label}</option>)}
            </select>
            <button type="button" className="secondary-button" disabled={busy || !(item.pending_export_target ?? choices[key])} onClick={() => save(item)}><span>{item.pending_export_target ? 'Retomar exportação' : `Exportar ${item.contact_name ?? item.title}`}</span></button>
          </>}
        </li>; })}
      </ul>
      {error && <p role="alert">{error}</p>}
      <div className="booking-actions"><button type="button" className="secondary-button" onClick={dismiss}><span>Fechar</span></button></div>
    </div>
  </dialog>;
}
