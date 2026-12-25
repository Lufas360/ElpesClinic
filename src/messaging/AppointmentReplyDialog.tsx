import { useContext, useRef, useState } from 'react';
import { ApiError } from '../api/client';
import { lisbonInstant } from '../api/booking';
import { useAppointments, useHandleAppointmentReply, type HandleAppointmentReplyInput } from '../api/queries';
import NoAccess from '../ui/NoAccess';
import { Refused } from '../ui/refusal';
import { useModal } from '../ui/useModal';
import '../calendar/appointment-form.css';

type Reply = HandleAppointmentReplyInput['reply'];
export type AppointmentReplyContext = { messageId: string; contactId: string; staffId: string; receivedAt: string };

/** Staff intent only: booking changes always remain a separate explicit workflow. */
export default function AppointmentReplyDialog({ messageId, contactId, staffId, receivedAt, onDismiss }: AppointmentReplyContext & { onDismiss: () => void }) {
  const dialog = useModal(), refusal = useContext(Refused);
  const busy = useRef(false);
  const [month, setMonth] = useState(new Intl.DateTimeFormat('sv-SE', {year:'numeric', month:'2-digit', timeZone:'Europe/Lisbon'}).format(new Date(receivedAt)));
  const [appointmentId, setAppointmentId] = useState('');
  const [reply, setReply] = useState<Reply>('CONFIRMED');
  const [ownTask, setOwnTask] = useState(false);
  const [date, setDate] = useState(''), [time, setTime] = useState('');
  const [dirty, setDirty] = useState(false), [discard, setDiscard] = useState(false);
  const [intent, setIntent] = useState<HandleAppointmentReplyInput>();
  const [unknown, setUnknown] = useState(false), [success, setSuccess] = useState(false);
  const [feedback, setFeedback] = useState<string>();
  const [year, monthNumber] = month.split('-').map(Number);
  const next = new Date(Date.UTC(year, monthNumber, 1)).toISOString().slice(0, 10);
  const appointments = useAppointments(lisbonInstant(`${month}-01`, '00:00'), lisbonInstant(next, '00:00'));
  const available = (appointments.data ?? []).filter((item) => item.contact === contactId);
  const mutation = useHandleAppointmentReply();
  const locked = mutation.isPending || unknown || success;
  const needsTask = reply !== 'CONFIRMED';
  // Any write in the app has them read again, and that can fail: what was read counts meanwhile.
  const canSubmit = !locked && available.some((item) => item.id === appointmentId) &&
    (!needsTask || (ownTask && date && time));

  function dismiss() {
    if (busy.current || unknown) return;
    if (dirty && !success) { setDiscard(true); return; }
    finish();
  }

  function finish() {
    if (busy.current || unknown) return;
    onDismiss();
  }

  async function save(input: HandleAppointmentReplyInput) {
    if (busy.current || success) return;
    busy.current = true;
    setDiscard(false);
    setIntent(input);
    setFeedback(undefined);
    try {
      await mutation.mutateAsync(input);
      setUnknown(false);
      setSuccess(true);
      setFeedback(input.reply === 'CONFIRMED' ? 'Resposta registada.' : 'Resposta e tarefa registadas.');
    } catch (error) {
      const definitive = error instanceof ApiError && error.status >= 400 && error.status < 500 && error.status !== 408;
      setUnknown(!definitive);
      setFeedback(definitive ? error.message : 'Não foi possível confirmar o resultado. Confirme o mesmo pedido antes de continuar.');
    } finally { busy.current = false; }
  }

  function submit() {
    if (!canSubmit || busy.current) return;
    try {
      const input: HandleAppointmentReplyInput = reply === 'CONFIRMED'
        ? { messageId, appointmentId, reply }
        : { messageId, appointmentId, reply, followUpOwner: staffId, followUpDueAt: lisbonInstant(date, time) };
      void save(input);
    } catch (error) { setFeedback(error instanceof Error ? error.message : 'Prazo inválido.'); }
  }

  const question = discard && !locked && <div className="booking-notice message-discard-prompt" role="status">
    <p>Existem alterações por guardar.</p>
    <div className="booking-actions">
      <button type="button" className="secondary-button" onClick={() => setDiscard(false)}><span>Continuar a editar</span></button>
      <button type="button" className="secondary-button message-discard-action" onClick={finish}><span>Descartar alterações</span></button>
    </div>
  </div>;

  return <dialog ref={dialog} className="appointment-dialog message-reply-dialog frame" aria-labelledby="message-reply-title"
    onCancel={(event) => { event.preventDefault(); dismiss(); }}>
    {refusal && <NoAccess refusal={refusal} titleId="message-reply-title" busy={mutation.isPending || unknown} onLeave={dismiss}>{question}</NoAccess>}
    <div className="booking-inner" hidden={Boolean(refusal)}>
      <div className="sheet-handle" aria-hidden="true" />
      <button className="booking-close" type="button" aria-label="Fechar janela" disabled={mutation.isPending || unknown} onClick={dismiss}>×</button>
      <p className="eyebrow">ELPES CLINIC / MENSAGENS</p>
      <h2 id={refusal ? undefined : 'message-reply-title'}>Tratar resposta à marcação</h2>
      <p>Registe o que o cliente pediu. Esta ação não altera nem cancela a marcação.</p>
      <form className="booking-form" onSubmit={(event) => { event.preventDefault(); submit(); }} onChange={() => { setDirty(true); setDiscard(false); }}>
        <fieldset className="connected-booking-fields" disabled={locked}>
          <label>Mês das marcações<input type="month" min="1900-01" max="9998-12" value={month} onChange={(event) => {
            if (/^\d{4}-(0[1-9]|1[0-2])$/.test(event.target.value)) {
              try {
                lisbonInstant(`${event.target.value}-01`, '00:00');
                const [y, m] = event.target.value.split('-').map(Number);
                lisbonInstant(new Date(Date.UTC(y, m, 1)).toISOString().slice(0, 10), '00:00');
                setMonth(event.target.value); setAppointmentId('');
              } catch { setFeedback('Mês não suportado. Escolha um mês atual.'); }
            }
          }}/></label>
          {appointments.isPending && <p role="status">A carregar marcações…</p>}
          {appointments.isError && <p role="alert">Não foi possível carregar as marcações. <button type="button" className="secondary-button" onClick={() => { void appointments.refetch(); }}><span>Tentar novamente</span></button></p>}
          {!appointments.isPending && !appointments.isError && available.length === 0 && <p>Sem marcações para este contacto neste mês.</p>}
          <label>Marcação<select required value={appointmentId} onChange={(event) => setAppointmentId(event.target.value)}>
            <option value="">Selecione uma marcação</option>
            {available.map((item) => <option value={item.id} key={item.id}>{new Intl.DateTimeFormat('pt-PT', {
              day:'2-digit', month:'2-digit', year:'numeric', hour:'2-digit', minute:'2-digit', timeZone:'Europe/Lisbon',
            }).format(new Date(item.starts_at))} · {item.service_name ?? 'Consulta'}</option>)}
          </select></label>
          <label>Resposta do cliente<select value={reply} onChange={(event) => setReply(event.target.value as Reply)}>
            <option value="CONFIRMED">Confirmou a marcação</option>
            <option value="CHANGE_REQUEST">Pediu alteração</option>
            <option value="CANCEL_REQUEST">Pediu cancelamento</option>
          </select></label>
          {needsTask && <>
            <label className="message-task-owner"><input type="checkbox" checked={ownTask} onChange={(event) => setOwnTask(event.target.checked)}/>Atribuir o seguimento a mim</label>
            <div className="booking-row">
              <label>Data do prazo<input type="date" required value={date} onChange={(event) => setDate(event.target.value)}/></label>
              <label>Hora do prazo (Lisboa)<input type="time" required value={time} onChange={(event) => setTime(event.target.value)}/></label>
            </div>
          </>}
        </fieldset>
        {feedback && <p className="booking-notice" role="status">{feedback}</p>}
        {!refusal && question}
        <div className="booking-actions">
          <button type="button" className="secondary-button" disabled={mutation.isPending || unknown} onClick={dismiss}><span>Fechar</span></button>
          {unknown && intent
            ? <button className="primary-button" type="button" disabled={mutation.isPending} onClick={() => { void save(intent); }}><span>{mutation.isPending ? 'A confirmar…' : 'Confirmar o mesmo pedido'}</span></button>
            : !success && <button className="primary-button" type="submit" disabled={!canSubmit}><span>{mutation.isPending ? 'A registar…' : 'Registar resposta'}</span></button>}
        </div>
      </form>
    </div>
  </dialog>;
}
