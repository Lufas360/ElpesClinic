import { useState, type ReactNode } from 'react';
import { mayNotSee, type Schemas } from '../api/client';
import { revealCitizenCard } from '../api/contacts';
import { useMe } from '../api/queries';
import { useSave } from '../api/useSave';
import { channelLabel, waitingOnLabel } from '../messaging/labels';
import { appointmentLink, conversationLink } from '../ui/links';
import { dayAndTime, lisbonDay, shownDay, since } from '../ui/time';
import { appointmentStateLabel } from './labels';

type Record = Schemas['ContactRecord'];

/** What is known about a contact, with their appointments and conversations. `edit` is the button
 * that opens the form for the details. */
export default function ContactSummary({ contact, conversations, appointments, readAt, edit }: Omit<Record, 'card'> & { readAt: number; edit: ReactNode }) {
  const facts: [string, ReactNode][] = [
    ['Telefone', contact.phone ?? 'Não indicado'],
    ['E-mail', contact.email ?? 'Não indicado'],
    ['Morada', contact.address ?? 'Não indicada'],
    ['Cartão de cidadão', contact.has_citizen_card ? <CitizenCard key={contact.version} contactId={contact.id} /> : 'Não indicado'],
    ['Entrada', shownDay(lisbonDay(Date.parse(contact.entered_at)))],
    ['Campanha', contact.campaign ?? 'Nenhuma'],
    ['Última atividade', since(contact.last_activity_at, readAt)],
  ];
  return <>
    <section aria-labelledby="record-details">
      <div className="record-heading"><h3 id="record-details">Dados</h3>{edit}</div>
      <dl className="facts">{facts.map(([term, value]) => <div key={term}><dt>{term}</dt><dd>{value}</dd></div>)}</dl>
    </section>
    <section aria-labelledby="record-appointments">
      <h3 id="record-appointments">Consultas</h3>
      {appointments.length ? <ul className="entries">{appointments.map((appointment) => <li key={appointment.id}>
        <strong>{dayAndTime(appointment.starts_at)}</strong>
        <span>{appointment.service_name || 'Consulta'} · {appointmentStateLabel(appointment.state)}</span>
        <a className="text-action" href={appointmentLink(appointment)} aria-label={`Ver na agenda: ${dayAndTime(appointment.starts_at)}`}>Ver na agenda ↗</a>
      </li>)}</ul> : <p className="booking-note">Sem consultas.</p>}
    </section>
    <section aria-labelledby="record-conversations">
      <h3 id="record-conversations">Conversas</h3>
      {conversations.length ? <ul className="entries">{conversations.map((conversation) => <li key={conversation.id}>
        <strong>{channelLabel(conversation.provider)}</strong>
        <span>{conversation.handle} · {waitingOnLabel(conversation.waiting_on)}</span>
        <a className="text-action" href={conversationLink(conversation.id)} aria-label={`Abrir conversa: ${channelLabel(conversation.provider)}, ${conversation.handle}`}>Abrir conversa ↗</a>
      </li>)}</ul> : <p className="booking-note">Sem conversas associadas.</p>}
    </section>
  </>;
}

/** The number is only here while an administrator looks at it: never in what the page keeps. */
function CitizenCard({ contactId }: { contactId: string }) {
  const me = useMe();
  const [number, setNumber] = useState<string>();
  const { save, pending, failure } = useSave();
  // After the session ended somebody else may sign in, and each look at the number is recorded.
  if (number !== undefined && mayNotSee(me.error)) setNumber(undefined);
  if (me.data?.role !== 'ADMIN') return <>Guardado</>;
  return <>
    {number ?? 'Guardado'}{' '}
    <button className="text-action" type="button" aria-disabled={pending} onClick={() => {
      if (number !== undefined) setNumber(undefined);
      else void save(async () => setNumber((await revealCitizenCard(contactId)).citizen_card ?? 'Não indicado'), async () => false);
    }}>{number === undefined ? 'Mostrar número' : 'Ocultar número'}</button>
    {failure && <span className="field-error" role="alert">Não foi possível mostrar o número.</span>}
  </>;
}
