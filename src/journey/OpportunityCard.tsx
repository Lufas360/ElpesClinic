import type { DragEvent } from 'react';
import type { Schemas } from '../api/client';
import { sourceLabel } from '../contacts/labels';
import { initials } from '../ui/initials';
import { conversationLink } from '../ui/links';
import { since } from '../ui/time';

/** One contact on the board. The name opens the contact; the card can be dragged to another stage. */
export default function OpportunityCard({ card, busy, late, readAt, onOpen, onMove, onBook, onDragStart, onDragEnd }: {
  card: Schemas['Card'];
  /** On its way to another stage. */
  busy: boolean;
  late: boolean;
  readAt: number;
  onOpen: () => void;
  onMove: () => void;
  onBook: () => void;
  onDragStart: (event: DragEvent) => void;
  onDragEnd: () => void;
}) {
  const name = card.contact_name;
  return <article className="opportunity" aria-label={name} aria-busy={busy || undefined} draggable={!busy} onDragStart={onDragStart} onDragEnd={onDragEnd}>
    <button id={`person-${card.id}`} className="opportunity-name" type="button" onClick={onOpen}>{name}</button>
    <dl>
      <div className="opportunity-field"><dt>Interesse</dt><dd>{card.service_of_interest?.label ?? 'Sem interesse indicado'}</dd></div>
      <div className="opportunity-field"><dt>Origem</dt><dd>{sourceLabel(card.contact_source)}</dd></div>
      <div className="opportunity-field"><dt>Responsável</dt><dd>
        {card.owner_name && <span className="mini-avatar" aria-hidden="true">{initials(card.owner_name)}</span>}<span>{card.owner_name ?? 'Sem responsável'}</span></dd></div>
    </dl>
    {late && <p className="late">Tarefa em atraso</p>}
    <div className="opportunity-tools">
      <button type="button" title="Mover" aria-label={`Mover ${name}`} disabled={busy} onClick={onMove}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M3 12h17M14 6l6 6-6 6" /></svg></button>
      <button type="button" title="Marcar consulta" aria-label={`Marcar consulta para ${name}`} onClick={onBook}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M4 5h16v16H4zM4 10h16M8 3v4M16 3v4" /></svg></button>
      {card.conversation && <a href={conversationLink(card.conversation)} title="Abrir conversa" aria-label={`Abrir conversa com ${name}`} draggable={false}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M3 4h18v13H8l-5 4zM7 8h10M7 12h7" /></svg></a>}
      <span title="Última atividade">{since(card.last_activity_at, readAt)}</span>
    </div>
  </article>;
}
