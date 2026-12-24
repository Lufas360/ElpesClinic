import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ApiError, mayNotSee, type Schemas } from '../api/client';
import { useContacts, useDuplicates, type LeadSource } from '../api/queries';
import ConnectedBookingForm, { type BookingDraft } from '../calendar/ConnectedBookingForm';
import { initials } from '../ui/initials';
import Loaded from '../ui/Loaded';
import Pagination from '../ui/Pagination';
import { Refused, refusalOf } from '../ui/refusal';
import { lisbonDay, shownDay, since } from '../ui/time';
import { useSettled } from '../ui/useSettled';
import '../ui/workspace.css';
import ContactRecord from './ContactRecord';
import Duplicates from './Duplicates';
import { sourceLabel, sourceOptions } from './labels';
import NewContactDialog from './NewContactDialog';

type Contact = Schemas['ContactSummary'];

/** Everyone the clinic knows, by name. The search is the header's. */
export default function ContactsPage({ query, onSearch }: { query: string; onSearch: (query: string) => void }) {
  const search = useSettled(query.trim());
  const [source, setSource] = useState<LeadSource>();
  // A page number only means something for the filters it was reached with.
  const filters = JSON.stringify([search, source]);
  const [position, setPosition] = useState({ filters, page: 1 });
  if (position.filters !== filters) setPosition({ filters, page: 1 });
  const page = position.filters === filters ? position.page : 1;
  const [added, setAdded] = useState<{ id: string; display_name: string }>();
  const contacts = useContacts({ q: search, source, page, first: added?.display_name === search ? added.id : undefined });
  // From the first key: what is still on screen doesn't answer what is being typed.
  const waiting = contacts.isPlaceholderData || query.trim() !== search;
  const [adding, setAdding] = useState(false);
  const [booking, setBooking] = useState<Contact>();
  const [opened, setOpened] = useState<string>();
  const bookingDrafts = useRef(new Map<string, BookingDraft>());
  const [notice, setNotice] = useState<ReactNode>();
  const everySource = useRef<HTMLButtonElement>(null);

  // A search is for the list, so typing one leaves the pairs until it is cleared.
  const [view, setView] = useState<'list' | 'pairs'>('list');
  const pairing = view === 'pairs' && !query.trim();
  const pairs = useDuplicates(1);
  const pairsTab = useRef<HTMLButtonElement>(null);
  const [decisions, setDecisions] = useState(0);
  useEffect(() => { if (decisions) pairsTab.current?.focus(); }, [decisions]);

  const list = mayNotSee(contacts.error) ? undefined : contacts.data;
  // Someone archived or merged the last contacts of the page.
  if (page > 1 && contacts.error instanceof ApiError && contacts.error.status === 404) setPosition({ filters, page: 1 });

  function draftFor({ id }: Contact) {
    const draft = bookingDrafts.current.get(id) ?? { fields: null, locked: false, name: '' };
    bookingDrafts.current.set(id, draft);
    return draft;
  }

  return <section className="work-page" aria-labelledby="contacts-heading">
    <div className="page-heading">
      <div>
        <h1 id="contacts-heading">Contactos</h1>
        <p className="description">Informações e próximos passos de cada contacto.</p>
      </div>
      <button className="primary-button" type="button" onClick={() => { setNotice(undefined); setAdding(true); }}>
        <span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M12 3v18M3 12h18" /></svg>Adicionar contacto</span>
      </button>
    </div>
    <div className="workspace-tabs" role="group" aria-label="Vista dos contactos">
      <button className={pairing ? undefined : 'active'} type="button" aria-pressed={!pairing} onClick={() => setView('list')}>Todos os contactos</button>
      <button ref={pairsTab} className={pairing ? 'active' : undefined} type="button" aria-pressed={pairing}
        onClick={() => { setNotice(undefined); setView('pairs'); onSearch(''); }}>Possíveis duplicados{pairs.data && !mayNotSee(pairs.error) && ` · ${pairs.data.count}`}</button>
    </div>
    {!pairing && <div className="work-toolbar">
      <div className="toolbar-count">
        <strong role="status">{waiting ? 'A carregar…' : list && `${list.count} ${list.count === 1 ? 'contacto' : 'contactos'}`}</strong>
        {(search || source) && <button className="text-action" type="button"
          onClick={() => { setSource(undefined); onSearch(''); everySource.current?.focus(); }}>Limpar filtros</button>}
      </div>
      <div className="segments" role="group" aria-label="Filtrar por origem">
        <button ref={everySource} type="button" aria-pressed={!source} onClick={() => setSource(undefined)}>Todos</button>
        {sourceOptions.map(([code, label]) => <button key={code} type="button" aria-pressed={source === code} onClick={(event) => {
          setSource(code);
          event.currentTarget.scrollIntoView({ block: 'nearest', inline: 'center' }); // on phones only some fit
        }}>{label}</button>)}
      </div>
    </div>}
    <div className="page-notice" role="status">{notice && <p className="booking-notice">{notice}</p>}</div>
    {pairing ? <Duplicates onOpen={setOpened} onDecided={(said) => { setNotice(said); setDecisions((count) => count + 1); }} /> : <Loaded query={contacts} loading="A carregar contactos…" failed="Não foi possível carregar os contactos.">{(shown) => <>
      <div className="records frame" role="region" aria-label="Lista de contactos, deslocável na horizontal" tabIndex={0} inert={waiting}>
        <table aria-label="Contactos" aria-busy={waiting}>
          <thead><tr>{['Nome', 'Interesse', 'Origem', 'Última atividade', 'Ações'].map((heading) => <th scope="col" key={heading}>{heading}</th>)}</tr></thead>
          <tbody>{shown.results.map((contact) => <tr key={contact.id}>
            <td><button className="person" type="button" onClick={() => { setNotice(undefined); setOpened(contact.id); }}>
              <span className="mini-avatar" aria-hidden="true">{initials(contact.display_name)}</span><span>{contact.display_name}</span></button></td>
            <td>{contact.service_of_interest ?? 'Sem interesse indicado'}</td>
            <td><span className="badge">{sourceLabel(contact.source)}</span></td>
            <td>{since(contact.last_activity_at, shown.readAt)}</td>
            <td><button className="text-action" type="button" aria-label={`Marcar consulta para ${contact.display_name}`}
              onClick={() => { setNotice(undefined); setBooking(contact); }}>Marcar consulta ↗</button></td>
          </tr>)}</tbody>
        </table>
        {!shown.results.length &&
          <p className="empty">{waiting ? 'A carregar contactos…' : search || source ? 'Nenhum contacto encontrado.' : 'Ainda não há contactos.'}</p>}
      </div>
      <Pagination label="Páginas de contactos" page={page} list={shown} loading={waiting}
        onChange={(next) => setPosition({ filters, page: next })} />
    </>}</Loaded>}
    <Refused.Provider value={refusalOf(contacts)}>{adding && <NewContactDialog onClose={() => setAdding(false)}
      onCreated={(contact) => {
        setAdding(false); setNotice('Contacto adicionado.');
        setSource(undefined); setAdded(contact); setPosition({ filters, page: 1 }); onSearch(contact.display_name);
      }} />}
    {opened && <ContactRecord contactId={opened} onClose={() => setOpened(undefined)} />}
    {booking && <ConnectedBookingForm key={booking.id} contact={booking} draft={draftFor(booking)} today={lisbonDay()}
      onDismiss={() => setBooking(undefined)}
      // The search goes with staff to the agenda, which only looks at names.
      onCreated={async (day) => setNotice(<>Consulta marcada para {shownDay(day)}. <a href="#agenda" onClick={() => onSearch('')}>Ver na agenda ↗</a></>)} />}</Refused.Provider>
  </section>;
}
