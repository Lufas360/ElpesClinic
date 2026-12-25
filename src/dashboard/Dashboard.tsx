import { useState, type ReactNode } from 'react';
import { lisbonInstant } from '../api/booking';
import { mayNotSee, type Schemas } from '../api/client';
import { useAppointments, useBoard, useOpenTasks, useUnreadConversations, type LeadSource } from '../api/queries';
import ContactRecord from '../contacts/ContactRecord';
import { sourceLabel, stageLabel } from '../contacts/labels';
import { initials } from '../ui/initials';
import { appointmentLink } from '../ui/links';
import { StaleNotice } from '../ui/Loaded';
import { Refused } from '../ui/refusal';
import { lisbonDay, nearDay, soon, timeOfDay, since } from '../ui/time';
import '../ui/workspace.css';
import './dashboard.css';

type Appointment = Schemas['Appointment'];
type Card = Schemas['Card'];

const DAY = 86_400_000;
const AHEAD = 60;
const channels: [LeadSource | '', string][] = [['', 'Todos'], ['WHATSAPP', 'WhatsApp'], ['INSTAGRAM', 'Instagram'], ['MESSENGER', 'Messenger']];

/** The day at a glance (RF-20). Each number comes from the same read as the page it leads to, so both
 * always agree. */
export default function Dashboard() {
  const now = Date.now(), today = lisbonDay(now);
  const start = lisbonInstant(today, '00:00');
  const appointments = useAppointments(start, new Date(Date.parse(start) + AHEAD * DAY).toISOString());
  const board = useBoard(), tasks = useOpenTasks(), unread = useUnreadConversations();
  const [opened, setOpened] = useState<{ contactId: string; view?: 'work' }>();

  const failed = [appointments, board, tasks, unread].filter((query) => query.isError);
  const refused = failed.map(({ error }) => error).find(mayNotSee);
  const again = { reading: failed.some(({ isFetching }) => isFetching), onRetry: () => failed.forEach((query) => { void query.refetch(); }) };

  const ofToday = appointments.data?.filter(({ state, starts_at }) => state !== 'CANCELLED' && lisbonDay(Date.parse(starts_at)) === today);
  const over = ({ ends_at }: Appointment) => Date.parse(ends_at) <= now;
  // Past its time and nobody said whether the person came: that is not attendance.
  const unrecorded = ofToday?.filter((row) => over(row) && (row.state === 'CONFIRMED' || row.state === 'EXPIRED')).length;
  const newcomers = board.data?.filter(({ stage }) => stage === 'NOVO_CONTACTO');
  const recent = newcomers?.filter(({ stage_entered_at }) => now - Date.parse(stage_entered_at) < 7 * DAY).length;
  const due = tasks.data?.results.filter(({ due_at }) => lisbonDay(Date.parse(due_at)) <= today).length;

  return <>
    <div className="page-heading">
      <div>
        <h1>Uma visão de cada cuidado.</h1>
        <p className="description">Acompanhe o dia, as conversas e o próximo passo de cada contacto.</p>
      </div>
      <a className="primary-button" href="#agenda"><span>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M4 5h16v16H4zM4 10h16M8 3v4M16 3v4" /></svg> Ver agenda</span></a>
    </div>
    {failed.length > 0 && <StaleNotice {...again}>
      {refused ? refused.message : failed.some(({ data }) => data === undefined)
        ? 'Não foi possível carregar todo o resumo.' : 'Não foi possível atualizar. O que vê pode estar desatualizado.'}</StaleNotice>}

    {!refused && <>
      <section className="stats" aria-label="Resumo do dia">
        <Stat label="Consultas hoje" page="agenda" query={appointments} value={ofToday?.length}>
          <b>{ofToday?.filter((row) => !over(row)).length} por realizar</b> · {unrecorded} por registar</Stat>
        <Stat label="Conversas pendentes" page="mensagens" query={unread} value={unread.data?.conversations}><b>por ler</b>, em todos os canais</Stat>
        <Stat label="Novos contactos" page="jornada" query={board} value={newcomers?.length}><b>{recent}</b> nos últimos 7 dias</Stat>
        <Stat label="Em acompanhamento" page="jornada" query={board} value={board.data?.filter(({ stage }) => stage === 'ACOMPANHAMENTO').length}>
          {due ? <><b>{due} {due === 1 ? 'tarefa' : 'tarefas'}</b> para hoje ou em atraso</> : due === 0 && 'sem tarefas para hoje'}</Stat>
      </section>

      <div className="dashboard-grid">
        <section aria-labelledby="next-appointment">
          <div className="section-heading"><h2 id="next-appointment">Próxima consulta</h2><a href="#agenda">Ver agenda ↗</a></div>
          <NextAppointment appointments={appointments.data} now={now} failed={appointments.isError} onOpen={(contactId) => setOpened({ contactId })} />
        </section>
        <section className="followup-panel" aria-labelledby="to-do">
          <div className="section-heading"><h2 id="to-do">A acompanhar</h2></div>
          <Tasks tasks={tasks.data?.results} now={now} failed={tasks.isError} onOpen={(contactId) => setOpened({ contactId, view: 'work' })} />
        </section>
      </div>
      <InMotion cards={board.data} now={now} failed={board.isError} onOpen={(contactId) => setOpened({ contactId })} />
    </>}
    {opened && <Refused.Provider value={refused && { reason: refused.message, ...again }}><ContactRecord {...opened} onClose={() => setOpened(undefined)} /></Refused.Provider>}
  </>;
}

function Stat({ label, page, query, value, children }: { label: string; page: string; query: { isError: boolean }; value?: number; children: ReactNode }) {
  return <a className="stat frame" href={`#${page}`}>
    <span className="stat-label">{label}<span aria-hidden="true">↗</span></span>
    <strong className="stat-value">{value === undefined ? query.isError ? '—' : '…' : String(value).padStart(2, '0')}</strong>
    <span className="stat-note">{value === undefined ? query.isError && 'Não foi possível carregar.' : children}</span>
  </a>;
}

const waiting = (failed: boolean) => <p className="empty" role={failed ? undefined : 'status'}>{failed ? 'Não foi possível carregar.' : 'A carregar…'}</p>;

function NextAppointment({ appointments, now, failed, onOpen }: { appointments?: Appointment[]; now: number; failed: boolean; onOpen: (contactId: string) => void }) {
  if (!appointments) return waiting(failed);
  const [next] = appointments.filter(({ state, ends_at }) => state === 'CONFIRMED' && Date.parse(ends_at) > now)
    .sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at));
  if (!next) return <div className="appointment none"><p>Sem consultas marcadas nos próximos {AHEAD} dias.</p>
    <a className="secondary-button" href="#agenda"><span>Abrir a agenda</span></a></div>;
  const synced = next.sync_state === 'SYNCED' && !next.has_pending_change;
  return <article className="appointment">
    <div className="appointment-top">
      <span className="badge"><i className="status-dot" aria-hidden="true" />{synced ? 'Confirmada' : 'Por confirmar'}</span>
      <span className="eyebrow">{nearDay(next.starts_at, now).toLocaleUpperCase('pt-PT')}</span>
    </div>
    <div className="appointment-content">
      <p className="appointment-time">{timeOfDay(next.starts_at)} <small>{(Date.parse(next.ends_at) - Date.parse(next.starts_at)) / 60_000} MIN · CONSULTA</small></p>
      <div>
        <h3><button type="button" onClick={() => onOpen(next.contact)}>{next.contact_name}</button></h3>
        <p>{next.service_name || 'Consulta'}</p>
        <p>{[next.owner_name, next.calendar_name].filter(Boolean).join(' · ')}</p>
      </div>
    </div>
    <div className="appointment-footer">
      <p>Google Calendar <small>{synced ? 'Sincronizada' : 'Por confirmar no Google Calendar'}</small></p>
      <a className="secondary-button" href={appointmentLink(next)}><span>Ver na agenda ↗</span></a>
    </div>
  </article>;
}

const FIRST = 5;

function Tasks({ tasks, now, failed, onOpen }: { tasks?: Schemas['FollowUp'][]; now: number; failed: boolean; onOpen: (contactId: string) => void }) {
  const [all, setAll] = useState(false);
  if (!tasks) return waiting(failed);
  if (!tasks.length) return <p className="empty">Sem tarefas por fazer.</p>;
  return <>
    <ol className="followups">{(all ? tasks : tasks.slice(0, FIRST)).map((task, index) => <li key={task.id}>
      <span className="followup-number" aria-hidden="true">{String(index + 1).padStart(2, '0')}</span>
      <div>
        <strong>{task.title}</strong>
        <p>{task.contact_name} · {Date.parse(task.due_at) < now && <span className="late">Em atraso · </span>}{soon(task.due_at, now)}</p>
      </div>
      <button type="button" aria-label={`Abrir: ${task.title}`} onClick={() => onOpen(task.contact)}>↗</button>
    </li>)}</ol>
    {tasks.length > FIRST && !all && <button className="text-action" type="button" onClick={() => setAll(true)}>Mostrar as {tasks.length}</button>}
  </>;
}

/** The latest to write, be booked, move or have a note. */
function InMotion({ cards, now, failed, onOpen }: { cards?: Card[]; now: number; failed: boolean; onOpen: (contactId: string) => void }) {
  const [channel, setChannel] = useState<LeadSource | ''>('');
  const latest = cards?.filter((card) => !channel || card.contact_source === channel)
    .sort((a, b) => Date.parse(b.last_activity_at) - Date.parse(a.last_activity_at)).slice(0, 6);
  return <section aria-labelledby="in-motion">
    <div className="section-heading motion-heading">
      <div><h2 id="in-motion">Contactos em movimento</h2><p>Da primeira mensagem ao próximo encontro.</p></div>
      <div className="segments" role="group" aria-label="Filtrar por canal">{channels.map(([code, label]) =>
        <button key={code} type="button" aria-pressed={channel === code} onClick={() => setChannel(code)}>{label}</button>)}</div>
    </div>
    {!latest ? waiting(failed) : latest.length ? <div className="cards">{latest.map((card) => <button key={card.id} className="contact-card frame" type="button" onClick={() => onOpen(card.contact)}>
      <span className="card-top"><span className="avatar" aria-hidden="true">{initials(card.contact_name)}</span>
        <span><strong>{card.contact_name}</strong><small>{card.service_of_interest?.label ?? 'Sem interesse indicado'}</small></span><span aria-hidden="true">↗</span></span>
      <span className="card-meta"><span className="badge">{sourceLabel(card.contact_source)}</span><span>{since(card.last_activity_at, now)}</span></span>
      <span className="card-meta">{stageLabel(card.stage)}<i className="status-dot" aria-hidden="true" /></span>
    </button>)}</div> : <p className="empty">{channel ? 'Nenhum contacto deste canal.' : 'Ainda não há contactos.'}</p>}
  </section>;
}
