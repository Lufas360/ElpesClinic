import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ApiError, mayNotSee } from '../api/client';
import { useContactRecord } from '../api/queries';
import Dialog from '../ui/Dialog';
import Loaded from '../ui/Loaded';
import '../ui/workspace.css';
import './contact-record.css';
import ContactSummary from './ContactSummary';
import ContactWork from './ContactWork';
import EditContact from './EditContact';
import JourneyForm from './JourneyForm';
import JourneyHistory from './JourneyHistory';
import { sourceLabel } from './labels';

const views = [['summary', 'Resumo'], ['work', 'Tarefas e notas'], ['history', 'Histórico']] as const;
type View = (typeof views)[number][0];

/** Everything staff know about one person, the same wherever it is opened from. A link from before a
 * merge shows the contact that stayed, so what follows uses the id that came back. */
export default function ContactRecord({ contactId, view: first = 'summary', onClose }: {
  contactId: string;
  /** What to show first. */
  view?: View;
  onClose: () => void;
}) {
  const record = useContactRecord(contactId);
  const [view, setView] = useState<View>(first);
  // A view stays once it was opened, so that what was typed in it does too.
  const [opened, setOpened] = useState<readonly View[]>([first]);
  const [editing, setEditing] = useState(false);
  const [notice, setNotice] = useState('');
  const edit = useRef<HTMLButtonElement>(null);
  useEffect(() => editing ? () => edit.current?.focus() : undefined, [editing]);
  const missing = record.error instanceof ApiError && record.error.status === 404;

  function show(next: View) {
    setView(next);
    if (!opened.includes(next)) setOpened([...opened, next]);
  }

  return <Dialog eyebrow="CONTACTO" title={record.data && !mayNotSee(record.error) ? record.data.contact.display_name : 'Contacto'} onClose={onClose}>{(leave) =>
    <Loaded query={record} loading="A carregar o contacto…" failed={missing ? 'Este contacto não existe.' : 'Não foi possível carregar o contacto.'}>{({ contact, card, conversations, appointments }) => {
      const content: Record<View, ReactNode> = {
        summary: <>
          <JourneyForm card={card} contactId={contactId} />
          <ContactSummary contact={contact} conversations={conversations} appointments={appointments} readAt={record.dataUpdatedAt} edit={<>
            <p role="status">{notice}</p>
            <button ref={edit} className="text-action" type="button" onClick={() => { setNotice(''); setEditing(true); }}>Editar dados</button>
          </>} />
        </>,
        work: <ContactWork contactId={contact.id} />,
        history: <JourneyHistory cardId={card.id} />,
      };
      return <>
        <p>{card.service_of_interest?.label ?? 'Sem interesse indicado'} · {sourceLabel(contact.source)}</p>
        {editing && <EditContact contact={contact} recordId={contactId} leave={leave} onDone={(saved) => { setEditing(false); setNotice(saved ? 'Dados guardados.' : ''); }} />}
        <div hidden={editing}>
          <div className="segments" role="group" aria-label="O que mostrar">
            {views.map(([code, label]) => <button key={code} type="button" aria-pressed={view === code} onClick={() => show(code)}>{label}</button>)}
          </div>
          {views.map(([code]) => opened.includes(code) && <div key={code} className="record-view" hidden={view !== code}>{content[code]}</div>)}
        </div>
      </>;
    }}</Loaded>}
  </Dialog>;
}
