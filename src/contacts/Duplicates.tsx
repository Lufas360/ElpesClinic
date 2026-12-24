import { useState } from 'react';
import { ApiError, type Schemas } from '../api/client';
import { useDuplicates } from '../api/queries';
import { initials } from '../ui/initials';
import Loaded from '../ui/Loaded';
import Pagination from '../ui/Pagination';
import { Refused, refusalOf } from '../ui/refusal';
import { since } from '../ui/time';
import { words } from '../ui/words';
import './duplicates.css';
import { sourceLabel, stageLabel } from './labels';
import ResolveDuplicateDialog from './ResolveDuplicateDialog';

type Pair = Schemas['Duplicate'];
type Contact = Pair['contact_a'];

const { label: reasonLabel } = words<Schemas['ReasonsEnum']>({
  PHONE: 'mesmo telefone', EMAIL: 'mesmo e-mail', NAME: 'mesmo nome', CHANNEL_IDENTITY: 'mesmo perfil',
}, 'dados em comum');

function sharedText(reasons: Pair['reasons']) {
  const text = reasons.map(reasonLabel).join(' e ') || 'dados em comum';
  return text[0].toUpperCase() + text.slice(1);
}

/** Contacts that may be the same person, in pairs, newest first. Only staff decide (RF-04). */
export default function Duplicates({ onOpen, onDecided }: { onOpen: (contactId: string) => void; onDecided: (notice?: string) => void }) {
  const [page, setPage] = useState(1);
  const pairs = useDuplicates(page);
  const [asking, setAsking] = useState<{ pair: Pair; keep?: string }>();
  // The last pairs of the page were decided.
  if (page > 1 && pairs.error instanceof ApiError && pairs.error.status === 404) setPage(1);

  async function done(notice?: string) {
    // The pair goes from the page, and with it the button that opened the question.
    if (notice) await pairs.refetch();
    setAsking(undefined);
    onDecided(notice);
  }

  return <>
    <Loaded query={pairs} loading="A carregar os possíveis duplicados…" failed="Não foi possível carregar os possíveis duplicados.">{(list) => <>
      {list.results.length ? <ul className="pairs" aria-label="Possíveis duplicados" aria-busy={pairs.isPlaceholderData} inert={pairs.isPlaceholderData}>{list.results.map((pair) => <li key={pair.id} className="pair frame">
        <div className="pair-heading">
          <strong>{sharedText(pair.reasons)}</strong>
          <button className="secondary-button" type="button" onClick={() => setAsking({ pair })}><span>São pessoas diferentes</span></button>
        </div>
        <div className="pair-sides">{[pair.contact_a, pair.contact_b].map((contact) =>
          <Side key={contact.id} contact={contact} readAt={list.readAt} onOpen={() => onOpen(contact.id)} onKeep={() => setAsking({ pair, keep: contact.id })} />)}</div>
      </li>)}</ul> : <p className="empty">Sem possíveis duplicados.</p>}
      <Pagination label="Páginas de possíveis duplicados" page={page} list={list} loading={pairs.isPlaceholderData} onChange={setPage} />
    </>}</Loaded>
    {asking && <Refused.Provider value={refusalOf(pairs)}><ResolveDuplicateDialog {...asking} onClose={() => setAsking(undefined)} onDone={(notice) => { void done(notice); }}
      readAgain={async () => { const now = await pairs.refetch(); return now.isSuccess ? now.data.results : undefined; }} /></Refused.Provider>}
  </>;
}

function Side({ contact, readAt, onOpen, onKeep }: { contact: Contact; readAt: number; onOpen: () => void; onKeep: () => void }) {
  const facts = [
    ['Telefone', contact.phone ?? 'Não indicado'],
    ['E-mail', contact.email ?? 'Não indicado'],
    ['Origem', sourceLabel(contact.source)],
    ['Interesse', contact.service_of_interest ?? 'Sem interesse indicado'],
    ['Etapa', stageLabel(contact.stage)],
    ['Última atividade', since(contact.last_activity_at, readAt)],
  ];
  return <div className="pair-side" role="group" aria-label={contact.display_name}>
    <button className="person" type="button" onClick={onOpen}>
      <span className="mini-avatar" aria-hidden="true">{initials(contact.display_name)}</span><span>{contact.display_name}</span></button>
    <dl className="facts">{facts.map(([term, value]) => <div key={term}><dt>{term}</dt><dd>{value}</dd></div>)}</dl>
    <button className="secondary-button" type="button" onClick={onKeep}><span>Manter {contact.display_name}</span></button>
  </div>;
}
