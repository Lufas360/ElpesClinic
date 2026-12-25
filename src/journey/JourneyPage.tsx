import { useEffect, useState, type ReactNode } from 'react';
import type { Schemas } from '../api/client';
import { useBoard, useOpenTasks, useStaff } from '../api/queries';
import ConnectedBookingForm from '../calendar/ConnectedBookingForm';
import { useBookingDrafts } from '../calendar/useBookingDrafts';
import ContactRecord from '../contacts/ContactRecord';
import { sourceLabel, sourceOptions, stageLabel, stageOptions } from '../contacts/labels';
import NewContactDialog from '../contacts/NewContactDialog';
import { initials } from '../ui/initials';
import { appointmentLink } from '../ui/links';
import Loaded from '../ui/Loaded';
import Options from '../ui/Options';
import { Refused, refusalOf } from '../ui/refusal';
import { lisbonDay, shownDay } from '../ui/time';
import '../ui/workspace.css';
import './journey.css';
import MoveDialog from './MoveDialog';
import OpportunityCard from './OpportunityCard';
import { useMoves } from './useMoves';

type Card = Schemas['Card'];
type Stage = Card['stage'];

const everything = { source: '', owner: '' };
const fold = (text: string) => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const howMany = (count: number) => `${count} ${count === 1 ? 'oportunidade' : 'oportunidades'}`;
const knownStages = new Set<string>(stageOptions.map(([code]) => code));

/** Everyone in the journey, by stage (RF-05 to RF-07). Cards move by dragging them, or with "Mover"
 * by keyboard and on phones. The search is the header's. */
export default function JourneyPage({ query, onClearQuery }: { query: string; onClearQuery: () => void }) {
  const board = useBoard(), staff = useStaff(), tasks = useOpenTasks();
  const [view, setView] = useState<'board' | 'list'>('board');
  const [filters, setFilters] = useState(everything);
  const [byName, setByName] = useState(false);
  const [notice, setNotice] = useState<ReactNode>();
  const [adding, setAdding] = useState(false);
  const [opened, setOpened] = useState<string>();
  const [booking, setBooking] = useState<Card>();
  const [asking, setAsking] = useState<{ cardId: string; stage?: Stage }>();
  const [dragged, setDragged] = useState<string>();
  const [over, setOver] = useState<string>();
  const draftFor = useBookingDrafts();
  // A card that moved is somewhere else on the page, and the focus goes with it.
  const [landed, setLanded] = useState<string>();
  useEffect(() => { if (landed) { document.getElementById(`person-${landed}`)?.focus(); setLanded(undefined); } }, [landed]);

  const readAgain = async () => { const now = await board.refetch(); return now.isSuccess ? now.data : undefined; };
  const { moving, move, failure } = useMoves(readAgain, (stage) => setNotice(`Movido para ${stageLabel(stage)}.`));

  const words = fold(query.trim());
  const late = new Set((tasks.data?.results ?? []).filter((task) => Date.parse(task.due_at) < tasks.dataUpdatedAt).map((task) => task.contact));
  const matches = (card: Card) => (!words || fold(`${card.contact_name} ${card.service_of_interest?.label ?? ''}`).includes(words))
    && (!filters.source || card.contact_source === filters.source)
    && (!filters.owner || (card.owner ?? 'none') === filters.owner);
  function shown(cards: Card[]) {
    const waiting = cards.filter(({ id }) => !moving.has(id));
    const underway = cards.filter(({ id }) => moving.has(id)).map((card) => ({ ...card, stage: moving.get(card.id)! }));
    const found = [...waiting, ...underway].filter(matches);
    return byName ? found.sort((a, b) => a.contact_name.localeCompare(b.contact_name, 'pt-PT')) : found;
  }
  const filtering = Boolean(words || filters.source || filters.owner);
  function showEveryone() { setFilters(everything); onClearQuery(); }

  /** Someone who gives up needs a reason, so that asks first. */
  function drop(stage: Stage) {
    const card = board.data?.find(({ id }) => id === dragged);
    setDragged(undefined);
    setOver(undefined);
    if (!card || card.stage === stage) return;
    setNotice(undefined);
    if (stage === 'DESISTIU') setAsking({ cardId: card.id, stage });
    else void move(card, stage);
  }
  const actions = (card: Card) => ({
    onOpen: () => { setNotice(undefined); setOpened(card.contact); },
    onMove: () => { setNotice(undefined); setAsking({ cardId: card.id }); },
    onBook: () => { setNotice(undefined); setBooking(card); },
  });
  const asked = asking && board.data?.find(({ id }) => id === asking.cardId);

  return <section className="work-page" aria-labelledby="journey-heading">
    <div className="page-heading">
      <div>
        <h1 id="journey-heading">Oportunidades</h1>
        <p className="description">Acompanhe cada contacto ao longo da sua jornada.</p>
      </div>
      <button className="primary-button" type="button" onClick={() => { setNotice(undefined); setAdding(true); }}>
        <span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M12 3v18M3 12h18" /></svg>Adicionar contacto</span>
      </button>
    </div>
    <div className="workspace-tabs"><span className="active">Oportunidades potenciais</span><a href="#contactos">Contactos</a></div>
    <Loaded query={board} loading="A carregar o quadro…" failed="Não foi possível carregar o quadro.">{(all) => {
      const cards = shown(all);
      const lost = cards.filter(({ stage }) => !knownStages.has(stage));
      const columns: { code: string; label: string; cards: Card[] }[] = [
        ...stageOptions.map(([code, label]) => ({ code, label, cards: cards.filter((card) => card.stage === code) })),
        ...(lost.length ? [{ code: 'unknown', label: stageLabel('unknown'), cards: lost }] : []),
      ];
      return <>
        <div className="work-toolbar">
          <div className="toolbar-count"><strong role="status">{howMany(cards.length)}</strong></div>
          <div className="segments" role="group" aria-label="Ver como">
            <button type="button" aria-pressed={view === 'board'} onClick={() => setView('board')}>Quadro</button>
            <button type="button" aria-pressed={view === 'list'} onClick={() => setView('list')}>Lista</button>
          </div>
        </div>
        <div className="work-toolbar board-filters">
          <label>Origem <select value={filters.source} onChange={(event) => setFilters({ ...filters, source: event.target.value })}>
            <option value="">Todas</option>{sourceOptions.map(([code, label]) => <option key={code} value={code}>{label}</option>)}</select></label>
          <label>Responsável <select value={filters.owner} onChange={(event) => setFilters({ ...filters, owner: event.target.value })}>
            <Options chosen={filters.owner} fixed={[['', 'Todos'], ['none', 'Sem responsável']]} offered={staff.data?.map(({ id, display_name }) => [id, display_name])} /></select></label>
          <label>Ordenar <select value={byName ? 'name' : 'stage'} onChange={(event) => setByName(event.target.value === 'name')}>
            <option value="stage">Ordem de entrada</option><option value="name">Nome A–Z</option></select></label>
          {filtering && <button className="text-action" type="button" onClick={showEveryone}>Limpar filtros</button>}
        </div>
        <div className="page-notice" role="status">{notice && <p className="booking-notice">{notice}</p>}</div>
        {failure && <p className="booking-error board-failure" role="alert">{failure}</p>}
        {view === 'board' ? <div className="pipeline-board" role="region" aria-label="Quadro da jornada, deslocável na horizontal" tabIndex={0}>
          {columns.map(({ code, label, cards: inside }) => <section key={code} className={`pipeline-column${over === code ? ' over' : ''}`} aria-labelledby={`stage-${code}`}
            onDragOver={(event) => { if (dragged && code !== 'unknown') { event.preventDefault(); setOver(code); } }}
            onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(undefined); }}
            onDrop={(event) => { event.preventDefault(); if (code !== 'unknown') drop(code as Stage); }}>
            <header><h3 id={`stage-${code}`}><i className="stage-dot" data-stage={code} />{label}</h3><small>{howMany(inside.length)}</small></header>
            <div className="pipeline-cards">{inside.map((card) => <OpportunityCard key={card.id} card={card} busy={moving.has(card.id)} late={late.has(card.contact)} readAt={board.dataUpdatedAt} {...actions(card)}
              onDragStart={(event) => { event.dataTransfer.setData('text/plain', card.contact_name); event.dataTransfer.effectAllowed = 'move'; setDragged(card.id); }}
              onDragEnd={() => { setDragged(undefined); setOver(undefined); }} />)}
              {!inside.length && <p className="column-empty">Sem oportunidades</p>}</div>
          </section>)}
        </div> : <JourneyList cards={cards} busy={moving} actions={actions} empty={all.length ? 'Nenhuma oportunidade encontrada.' : 'Ainda não há contactos.'} />}
      </>;
    }}</Loaded>
    <Refused.Provider value={refusalOf(board)}>{adding && <NewContactDialog onClose={() => setAdding(false)} onCreated={() => { setAdding(false); setNotice('Contacto adicionado.'); showEveryone(); }} />}
    {opened && <ContactRecord contactId={opened} onClose={() => setOpened(undefined)} />}
    {asking && asked && <MoveDialog card={asked} stage={asking.stage} readAgain={readAgain} onClose={() => setAsking(undefined)}
      onMoved={(stage) => { setAsking(undefined); setNotice(`Movido para ${stageLabel(stage)}.`); void readAgain().then(() => setLanded(asked.id)); }} />}
    {booking && <ConnectedBookingForm key={booking.id} contact={{ id: booking.contact, display_name: booking.contact_name }} draft={draftFor(booking.contact)} today={lisbonDay()}
      onDismiss={() => setBooking(undefined)}
      onCreated={async (booked) => setNotice(<>Consulta marcada para {shownDay(lisbonDay(Date.parse(booked.starts_at)))}. <a href={appointmentLink(booked)}>Ver na agenda ↗</a></>)} />}</Refused.Provider>
  </section>;
}

function JourneyList({ cards, busy, actions, empty }: {
  cards: Card[];
  busy: ReadonlyMap<string, Stage>;
  actions: (card: Card) => { onOpen: () => void; onMove: () => void; onBook: () => void };
  empty: string;
}) {
  return <div className="records frame" role="region" aria-label="Lista de oportunidades, deslocável na horizontal" tabIndex={0}>
    <table aria-label="Oportunidades">
      <thead><tr>{['Nome', 'Interesse', 'Origem', 'Etapa', 'Responsável', 'Ações'].map((heading) => <th scope="col" key={heading}>{heading}</th>)}</tr></thead>
      <tbody>{cards.map((card) => {
        const { onOpen, onMove, onBook } = actions(card);
        return <tr key={card.id}>
          <td><button id={`person-${card.id}`} className="person" type="button" onClick={onOpen}>
            <span className="mini-avatar" aria-hidden="true">{initials(card.contact_name)}</span><span>{card.contact_name}</span></button></td>
          <td>{card.service_of_interest?.label ?? 'Sem interesse indicado'}</td>
          <td><span className="badge">{sourceLabel(card.contact_source)}</span></td>
          <td>{stageLabel(card.stage)}</td>
          <td>{card.owner_name ?? 'Sem responsável'}</td>
          <td><button className="text-action" type="button" aria-label={`Mover ${card.contact_name}`} disabled={busy.has(card.id)} onClick={onMove}>Mover</button>
            <button className="text-action" type="button" aria-label={`Marcar consulta para ${card.contact_name}`} onClick={onBook}>Marcar consulta ↗</button></td>
        </tr>;
      })}</tbody>
    </table>
    {!cards.length && <p className="empty">{empty}</p>}
  </div>;
}
