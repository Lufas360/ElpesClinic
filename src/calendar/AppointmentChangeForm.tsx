import { useContext, useRef, useState } from 'react';
import type { Schemas } from '../api/client';
import { ApiError } from '../api/client';
import { cancelAppointment, lisbonInstant, rescheduleAppointment } from '../api/booking';
import NoAccess from '../ui/NoAccess';
import { Refused } from '../ui/refusal';
import { useModal } from '../ui/useModal';

type Draft = { date: string; time: string; reason: string; uncertain: boolean; version: number; duration: number };
export default function AppointmentChangeForm({ row, action, draft, onDismiss, onSaved, onRefresh }: {
  row: Schemas['Appointment']; action: 'reschedule' | 'cancel'; draft: Draft;
  onDismiss: () => void; onSaved: () => Promise<void>; onRefresh: () => Promise<void>;
}) {
  const dialog = useModal(), refusal = useContext(Refused), busy = useRef(false);
  const [pending, setPending] = useState(false), [error, setError] = useState(''), [locked, setLocked] = useState(draft.uncertain);
  // Keep the version selected when opening; refreshes must never silently overwrite another edit.
  const version = useRef(draft.version);
  const dismiss = () => { if (!busy.current) onDismiss(); };
  return <dialog ref={dialog} className="appointment-dialog frame" aria-labelledby="change-title" onCancel={(event) => { event.preventDefault(); dismiss(); }}>
    {refusal && <NoAccess refusal={refusal} titleId="change-title" busy={pending} onLeave={dismiss} />}
    <div className="booking-inner" hidden={Boolean(refusal)}><div className="sheet-handle" aria-hidden="true" />
      <button className="booking-close" aria-label="Fechar janela" disabled={pending} onClick={dismiss}>×</button>
      <p className="eyebrow">ELPES CLINIC / AGENDA</p><h2 id={refusal ? undefined : 'change-title'}>{action === 'reschedule' ? 'Reagendar consulta' : 'Cancelar consulta'}</h2>
      <p>{row.contact_name} · {row.service_name}</p>
      {action === 'cancel' && <p>Cancelar este compromisso no calendário e na agenda da clínica.</p>}
      <form className="booking-form" onSubmit={async (event) => {
        event.preventDefault(); if (busy.current) return;
        let start = '', end = '';
        try { if (action === 'reschedule') { start = lisbonInstant(draft.date, draft.time); end = new Date(Date.parse(start) + draft.duration).toISOString(); } }
        catch (failure) { setError((failure as Error).message); return; }
        busy.current = true; setPending(true); setError('');
        try {
          const result = action === 'reschedule' ? await rescheduleAppointment(row.id, { version: version.current, starts_at: start, ends_at: end }) : await cancelAppointment(row.id, { version: version.current, reason: draft.reason });
          if (result.sync_state !== 'SYNCED') throw new Error('Sincronização por confirmar. Repita a mesma tentativa.');
          draft.uncertain = false; await onSaved(); onDismiss();
        } catch (failure) {
          const definite = failure instanceof ApiError && (failure.status === 409 || ['validation_error', 'not_found', 'domain_error'].includes(failure.code));
          draft.uncertain = !definite; setLocked(!definite);
          setError(failure instanceof Error ? failure.message : 'Não foi possível confirmar a alteração.');
          await onRefresh();
        } finally { busy.current = false; setPending(false); }
      }}>
        <fieldset className="connected-booking-fields" disabled={pending || locked}>
          {action === 'reschedule' ? <div className="booking-row">
            <label>Data<input data-autofocus type="date" required defaultValue={draft.date} onChange={(event) => { draft.date = event.target.value; }} /></label>
            <label>Hora<input type="time" required defaultValue={draft.time} onChange={(event) => { draft.time = event.target.value; }} /></label>
          </div> : <label>Motivo (opcional)<input data-autofocus defaultValue={draft.reason} maxLength={500} onChange={(event) => { draft.reason = event.target.value; }} /></label>}
        </fieldset>
        <p className="booking-note">Europe/Lisbon · confirmação pelo calendário.</p>
        {error && <p className="booking-error" role="alert">{error}</p>}
        {locked && <p className="booking-note">Tentativa por confirmar. Repita os mesmos dados ou feche e atualize a agenda.</p>}
        <div className="booking-actions"><button className="secondary-button" type="button" disabled={pending} onClick={dismiss}><span>Voltar</span></button>
          <button className="primary-button" disabled={pending} type="submit"><span>{pending ? 'A confirmar…' : action === 'reschedule' ? 'Guardar alterações' : 'Confirmar cancelamento'}</span></button></div>
      </form>
    </div>
  </dialog>;
}
