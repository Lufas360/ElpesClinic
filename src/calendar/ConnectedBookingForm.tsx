import { useEffect, useRef, useState } from 'react';
import { ApiError } from '../api/client';
import { bookAppointment, bookingRequest, lisbonInstant } from '../api/booking';
import { useAgendaOptions, useGoogleConnection, useMe } from '../api/queries';
import './appointment-form.css';

/** Keep the request identity stable across uncertain Google responses. */
export default function ConnectedBookingForm({ onDismiss, onCreated, draft, today }: {
  draft: { fields: FormData | null; locked: boolean; name: string };
  today: string;
  onDismiss: () => void; onCreated: (date: string) => Promise<void>;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const submitting = useRef(false);
  const savedFields = useRef<FormData | null>(draft.fields);
  const [pending, setPending] = useState(false);
  const [locked, setLocked] = useState(draft.locked);
  const [error, setError] = useState('');
  const [selectedContact, setSelectedContact] = useState(String(draft.fields?.get('existing-contact') ?? ''));
  const [newName, setNewName] = useState(draft.name || String(draft.fields?.get('name') ?? ''));
  const options = useAgendaOptions();
  const googleConnection = useGoogleConnection();
  const me = useMe();
  const personalConnected = googleConnection.data?.state === 'CONNECTED';
  const calendars = options.data?.calendars ?? [];
  const clinic = calendars.filter((item) => item.label.normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase() === 'clinica');
  const calendar = clinic.length === 1 ? clinic[0] : calendars.length === 1 ? calendars[0] : undefined;
  useEffect(() => { const element = dialog.current; element?.showModal(); input.current?.focus(); return () => element?.close(); }, []);
  const initial = (name: string) => String(draft.fields?.get(name) ?? '');
  function dismiss() { if (!submitting.current) onDismiss(); }
  const unavailable = (!personalConnected && (!calendar || options.data?.connection_state === 'DISCONNECTED')) || !options.data?.services.length || !me.data;
  return <dialog ref={dialog} className="appointment-dialog frame" aria-labelledby="connected-booking-title"
    onCancel={(event) => { event.preventDefault(); dismiss(); }}>
    <div className="booking-inner">
      <div className="sheet-handle" aria-hidden="true" />
      <button className="booking-close" aria-label="Fechar janela" type="button" disabled={pending} onClick={dismiss}>×</button>
      <p className="eyebrow">ELPES CLINIC / AGENDA</p><h2 id="connected-booking-title">Nova consulta</h2>
      <p>Um novo nome cria um novo contacto; não associa pessoas pelo nome.</p>
      {options.isPending && <p role="status">A carregar calendários e serviços…</p>}
      {(options.isError || me.isError) && <p role="alert">Não foi possível carregar os dados. Feche e tente novamente.</p>}
      {options.data && !options.data.services.length && <p role="alert">Não existe um serviço disponível. Contacte a administração.</p>}
      {options.data && !personalConnected && (!calendar || options.data.connection_state === 'DISCONNECTED') && <p role="alert">Ligue a sua conta Google ou contacte a administração para configurar o calendário da clínica.</p>}
      <form className="booking-form" onChange={(event) => { draft.fields = new FormData(event.currentTarget); }} onSubmit={async (event) => {
        event.preventDefault(); if (submitting.current || unavailable || !me.data || !options.data) return;
        const data = locked && savedFields.current ? savedFields.current : new FormData(event.currentTarget);
        savedFields.current = data;
        const date = String(data.get('date') ?? '');
        let startsAt: string;
        try { startsAt = lisbonInstant(date, String(data.get('time') ?? '')); } catch (failure) { setError((failure as Error).message); return; }
        const existingContact = String(data.get('existing-contact') ?? '');
        const name = String(data.get('name') ?? '').trim();
        if (!existingContact && !name) { setError('Introduza um nome.'); return; }
        const service = String(data.get('service') ?? '');
        submitting.current = true; setPending(true); setError('');
        try {
          const details = { ...(existingContact ? { contact: existingContact } : { contact_name: name }), service, starts_at: startsAt,
            ends_at: new Date(Date.parse(startsAt) + 30 * 60000).toISOString() };
          const legacy = calendar ? { fingerprint: JSON.stringify({ ...(existingContact ? { contact: existingContact } : { contact_name: name }), calendar: calendar.id, service, starts_at: startsAt, ends_at: details.ends_at }), calendar: calendar.id } : undefined;
          const request = await bookingRequest(JSON.stringify(details), me.data.id, personalConnected ? null : calendar!.id, legacy);
          const result = await bookAppointment({ ...details, ...(request.calendar ? { calendar: request.calendar } : {}), client_request_key: request.requestKey });
          if (result.sync_state !== 'SYNCED' || result.state !== 'CONFIRMED') throw new Error('A sincronização está por confirmar. Repita a mesma tentativa.');
          request.confirmed(); draft.fields = null; draft.locked = false; draft.name = ''; await onCreated(date); onDismiss();
        } catch (failure) {
          const definite = failure instanceof ApiError && ['validation_error', 'conflict', 'not_found', 'domain_error'].includes(failure.code);
          draft.locked = !definite; setLocked(!definite);
          setError(failure instanceof Error ? failure.message : 'Não foi possível guardar a consulta.');
        } finally { submitting.current = false; setPending(false); }
      }}>
        <fieldset className="connected-booking-fields" disabled={pending || locked}>
          {!!options.data?.contacts.length && <label>Contacto existente
            <select name="existing-contact" value={selectedContact} onChange={(event) => setSelectedContact(event.target.value)}>
              <option value="">Criar novo contacto</option>
              {options.data.contacts.map((contact) => <option key={contact.id} value={contact.id}>{contact.display_name}</option>)}
            </select>
          </label>}
          {!selectedContact && <label>Nome<input ref={input} name="name" value={newName} onChange={(event) => { setNewName(event.target.value); draft.name = event.target.value; }} autoComplete="off" maxLength={80} required /></label>}
          <div className="booking-row"><label>Data<input name="date" defaultValue={initial("date") || today} type="date" required /></label><label>Hora<input name="time" defaultValue={initial("time")} type="time" required /></label></div>
          <label>Consulta<select name="service" defaultValue={initial("service") || undefined} required>{options.data?.services.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label>
        </fieldset>
        {error && <p className="booking-error" role="alert">{error}</p>}
        {locked && <p className="booking-note">A tentativa anterior está por confirmar. Tente novamente com os mesmos dados.</p>}
        <p className="booking-note">Europe/Lisbon · {options.data?.integrations === 'fake' ? 'Demonstração com dados guardados.' : 'Confirmação pelo Google Calendar.'}</p>
        <div className="booking-actions"><button className="secondary-button" type="button" disabled={pending} onClick={dismiss}><span>Cancelar</span></button>
          <button className="primary-button" type="submit" disabled={pending || unavailable}><span>{pending ? 'A guardar…' : 'Guardar consulta'}</span></button></div>
      </form>
    </div>
  </dialog>;
}
