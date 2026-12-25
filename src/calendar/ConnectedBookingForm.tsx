import { useContext, useRef, useState } from 'react';
import { ApiError, type Schemas } from '../api/client';
import { bookAppointment, bookingRequest, lisbonInstant } from '../api/booking';
import { useAgendaOptions, useContact, useGoogleConnection, useMe } from '../api/queries';
import NoAccess from '../ui/NoAccess';
import Options from '../ui/Options';
import { Refused, refusalOf } from '../ui/refusal';
import { useModal, useStay } from '../ui/useModal';
import './appointment-form.css';

/** What was typed, kept by the page while the form is closed. */
export type BookingDraft = { fields: FormData | null; locked: boolean; name: string };

type Props = {
  contact?: { id: string; display_name: string };
  draft: BookingDraft;
  today: string;
  onDismiss: () => void; onCreated: (booked: Schemas['Appointment']) => Promise<void>;
};

/** With `contact`, books for that person only. The form names contacts by itself, so it is hidden
 * also when only what it reads was refused. */
export default function ConnectedBookingForm(props: Props) {
  const page = useContext(Refused), own = refusalOf(useAgendaOptions());
  return <Refused.Provider value={page ?? own}><BookingForm {...props} /></Refused.Provider>;
}

/** Keep the request identity stable across uncertain Google responses. */
function BookingForm({ contact, onDismiss, onCreated, draft, today }: Props) {
  const dialog = useModal();
  const refusal = useContext(Refused);
  const submitting = useRef(false);
  const savedFields = useRef<FormData | null>(draft.fields);
  const [pending, setPending] = useState(false);
  const [typed, setTyped] = useState(Boolean(draft.fields));
  useStay(pending || typed);
  const [locked, setLocked] = useState(draft.locked);
  const [error, setError] = useState('');
  const [selectedContact, setSelectedContact] = useState(String(draft.fields?.get('existing-contact') ?? ''));
  const [newName, setNewName] = useState(draft.name || String(draft.fields?.get('name') ?? ''));
  const options = useAgendaOptions();
  const googleConnection = useGoogleConnection();
  const me = useMe();
  const booked = useContact(contact?.id);
  const personalConnected = googleConnection.data?.state === 'CONNECTED';
  const calendars = options.data?.calendars ?? [];
  const clinic = calendars.filter((item) => item.label.normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase() === 'clinica');
  const calendar = clinic.length === 1 ? clinic[0] : calendars.length === 1 ? calendars[0] : undefined;
  const initial = (name: string) => String(draft.fields?.get(name) ?? '');
  const [service, setService] = useState(initial('service'));
  if (!service && options.data?.services.length) setService(options.data.services[0].id);
  function dismiss() { if (!submitting.current) onDismiss(); }
  const unavailable = (!personalConnected && (!calendar || options.data?.connection_state === 'DISCONNECTED')) || !options.data?.services.length || !me.data;
  return <dialog ref={dialog} className="appointment-dialog frame" aria-labelledby="connected-booking-title"
    onCancel={(event) => { event.preventDefault(); dismiss(); }}>
    {refusal && <NoAccess refusal={refusal} titleId="connected-booking-title" busy={pending} onLeave={dismiss} />}
    <div className="booking-inner" hidden={Boolean(refusal)}>
      <div className="sheet-handle" aria-hidden="true" />
      <button className="booking-close" aria-label="Fechar janela" type="button" disabled={pending} onClick={dismiss}>×</button>
      <p className="eyebrow">ELPES CLINIC / AGENDA</p><h2 id={refusal ? undefined : 'connected-booking-title'}>Nova consulta</h2>
      {contact ? <p>Contacto: <strong>{booked.data?.display_name ?? contact.display_name}</strong></p> : <p>Um novo nome cria um novo contacto; não associa pessoas pelo nome.</p>}
      {options.isPending && <p role="status">A carregar calendários e serviços…</p>}
      {(options.isLoadingError || me.isLoadingError) && <p role="alert">Não foi possível carregar os dados. Feche e tente novamente.</p>}
      {options.data && !options.data.services.length && <p role="alert">Não existe um serviço disponível. Contacte a administração.</p>}
      {options.data && !personalConnected && (!calendar || options.data.connection_state === 'DISCONNECTED') && <p role="alert">Ligue a sua conta Google ou contacte a administração para configurar o calendário da clínica.</p>}
      <form className="booking-form" onChange={(event) => { draft.fields = new FormData(event.currentTarget); setTyped(true); }} onSubmit={async (event) => {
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
          request.confirmed(); draft.fields = null; draft.locked = false; draft.name = ''; await onCreated(result); onDismiss();
        } catch (failure) {
          const definite = failure instanceof ApiError && ['validation_error', 'conflict', 'not_found', 'domain_error'].includes(failure.code);
          draft.locked = !definite; setLocked(!definite);
          setError(failure instanceof Error ? failure.message : 'Não foi possível guardar a consulta.');
        } finally { submitting.current = false; setPending(false); }
      }}>
        <fieldset className="connected-booking-fields" disabled={pending || locked}>
          {contact && <input type="hidden" name="existing-contact" value={contact.id} />}
          {!contact && Boolean(options.data?.contacts.length || selectedContact) && <label>Contacto existente
            <select name="existing-contact" value={selectedContact} onChange={(event) => setSelectedContact(event.target.value)}>
              <Options chosen={selectedContact} fixed={[['', 'Criar novo contacto']]} offered={options.data?.contacts.map(({ id, display_name }) => [id, display_name])} />
            </select>
          </label>}
          {!contact && !selectedContact && <label>Nome<input data-autofocus name="name" value={newName} onChange={(event) => { setNewName(event.target.value); draft.name = event.target.value; }} autoComplete="off" maxLength={80} required /></label>}
          <div className="booking-row"><label>Data<input data-autofocus={contact ? true : undefined} name="date" defaultValue={initial("date") || today} type="date" required /></label><label>Hora<input name="time" defaultValue={initial("time")} type="time" required /></label></div>
          <label>Consulta<select name="service" value={service} onChange={(event) => setService(event.target.value)} required><Options chosen={service} offered={options.data?.services.map(({ id, label }) => [id, label])} /></select></label>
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
