import { useRef, useState } from 'react';
import type { Schemas } from '../api/client';
import { useMessagingSession, useNotificationAttention, useRecheckNotificationFollowUp, type NotificationAttentionScope } from '../api/queries';
import { appointmentLink } from '../ui/links';
import '../ui/workspace.css';
import './notification-attention.css';

const reasons = new Map<string, string>([
  ['REMINDER_REVIEW_OBSOLETE', 'A marcação foi alterada ou cancelada; esta revisão é antiga.'],
  ['REMINDER_SCHEDULE_REVIEW', 'É necessário rever a hora do lembrete.'],
  ['REMINDER_REVIEW_OWNER_UNAVAILABLE', 'É necessário rever a hora do lembrete e indicar um responsável ativo.'],
  ['REMINDER_REVIEW_CONTACT_UNAVAILABLE', 'É necessário rever a hora do lembrete; o contacto está indisponível.'],
  ['UNKNOWN_OUTCOME', 'Resultado do envio por confirmar.'],
  ['DELIVERY_FAILED', 'Falha de envio registada.'],
  ['DELIVERY_RESOLVED', 'Entrega entretanto confirmada; acompanhamento ainda aberto.'],
  ['FOLLOW_UP_PENDING', 'A tarefa de acompanhamento ainda não está disponível.'],
  ['OWNER_UNAVAILABLE', 'É necessário um responsável ativo.'],
  ['CONTACT_UNAVAILABLE', 'Contacto indisponível para criar acompanhamento.'],
  ['NO_DESTINATION', 'É necessário confirmar o destino da notificação.'],
  ['TEMPLATE_UNAVAILABLE', 'É necessário configurar o modelo da notificação.'],
]);
const taskStates = new Map<string, string>([['OPEN', 'Tarefa aberta'], ['DONE', 'Tarefa concluída'], ['CANCELLED', 'Tarefa cancelada']]);
const lisbon = new Intl.DateTimeFormat('pt-PT', {
  day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Lisbon',
});

function dateLabel(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Data indisponível' : lisbon.format(date);
}

/** This parent never displays cached personal work after session confirmation fails. */
export default function NotificationAttention() {
  const me = useMessagingSession();
  const checking = me.isPending || me.fetchStatus !== 'idle';
  return <section className="notification-attention frame" aria-labelledby="notification-attention-title">
    <h2 id="notification-attention-title">Notificações a acompanhar</h2>
    {me.data?.id ? <AttentionContent key={me.data.id} staffId={me.data.id}
      confirmation={me.data.confirmation} sessionReady={!checking && !me.isError && Boolean(me.data.confirmation)}
      checking={checking} retrySession={() => void me.refetch()} />
      : <SessionNotice checking={checking} onRetry={() => void me.refetch()} />}
  </section>;
}

function SessionNotice({ checking, onRetry }: { checking: boolean; onRetry: () => void }) {
  return checking ? <p role="status">A confirmar sessão…</p> : <div role="status">
    <p>Não foi possível confirmar a sessão.</p>
    <button className="secondary-button" type="button" onClick={onRetry}><span>Tentar novamente</span></button>
  </div>;
}

function AttentionContent({ staffId, confirmation, sessionReady, checking, retrySession }: {
  staffId: string; confirmation: string | undefined; sessionReady: boolean; checking: boolean; retrySession: () => void;
}) {
  const [scope, setScope] = useState<NotificationAttentionScope>('TEAM');
  const [page, setPage] = useState(1);
  const attention = useNotificationAttention(sessionReady ? staffId : undefined, scope, page, confirmation ?? null);
  const recheck = useRecheckNotificationFollowUp();
  const recovering = useRef(false);
  const [pendingJob, setPendingJob] = useState<string>();
  const data = attention.isError ? undefined : attention.data;
  function verifyTask(jobId: string) {
    if (recovering.current) return;
    recovering.current = true; setPendingJob(jobId);
    recheck.mutate(jobId, { onSettled: () => { recovering.current = false; setPendingJob(undefined); } });
  }
  function retryRead() {
    if (page !== 1) setPage(1); else void attention.refetch();
  }
  if (!sessionReady) return <SessionNotice checking={checking} onRetry={retrySession} />;
  return <>
    <div className="notification-attention-controls">
      <label>Mostrar avisos
        <select value={scope} disabled={Boolean(pendingJob)} onChange={(event) => {
          setScope(event.target.value as NotificationAttentionScope); setPage(1); recheck.reset();
        }}>
          <option value="TEAM">Da equipa</option><option value="MINE">Atribuídas a mim</option>
        </select>
      </label>
      {data && <p className="notification-attention-counts" role="status">
        <span>Equipa: {data.team_count}</span><span>Atribuídas a si: {data.mine_count}</span>
      </p>}
    </div>
    {attention.isError ? <div role="status">
      <p>Não foi possível atualizar os avisos.</p>
      <button className="secondary-button" type="button" onClick={retryRead}><span>Tentar novamente</span></button>
    </div> : attention.isPending ? <p role="status">A carregar avisos…</p> : data && <>
      {!data.results.length ? <p role="status">{scope === 'MINE'
        ? 'Não existem notificações atribuídas a si para acompanhar.' : 'Sem notificações por acompanhar.'}</p>
        : <ul className="notification-attention-list" aria-label="Notificações a acompanhar">
          {data.results.map((row) => <li key={row.id}>
            <h3>{row.contact_name}</h3>
            <p>{reasons.get(row.reason) ?? 'Esta notificação precisa de acompanhamento.'}</p>
            <p className="notification-attention-detail">Marcação: <time dateTime={row.starts_at}>{dateLabel(row.starts_at)}</time></p>
            {row.task && <p className="notification-attention-detail">
              {taskStates.get(row.task_state ?? '') ?? 'Tarefa registada'} · {ownerLabel(row, staffId)}
            </p>}
            {row.due_at && <p className="notification-attention-detail">Prazo: <time dateTime={row.due_at}>{dateLabel(row.due_at)}</time></p>}
            <div className="notification-attention-actions">
              {!Number.isNaN(Date.parse(row.starts_at)) && <a className="text-action" href={appointmentLink({ id: row.appointment, starts_at: row.starts_at })} aria-label={`Ver na agenda: marcação de ${row.contact_name}`}>Ver na agenda ↗</a>}
              {row.can_recheck && <button className="secondary-button" type="button"
                aria-label={`Verificar tarefa de ${row.contact_name}`}
                disabled={Boolean(pendingJob) || attention.fetchStatus !== 'idle'}
                onClick={() => verifyTask(row.id)}>
                <span>{pendingJob === row.id ? 'A verificar…' : 'Verificar tarefa'}</span>
              </button>}
            </div>
          </li>)}
        </ul>}
      <nav className="notification-attention-pagination history-pagination" aria-label="Paginação dos avisos">
        <button className="secondary-button" type="button" disabled={!data.previous || Boolean(pendingJob)}
          onClick={() => { setPage((value) => Math.max(1, value - 1)); recheck.reset(); }}><span>Página anterior</span></button>
        <span>Página {page}</span>
        <button className="secondary-button" type="button" disabled={!data.next || Boolean(pendingJob)}
          onClick={() => { setPage((value) => value + 1); recheck.reset(); }}><span>Página seguinte</span></button>
      </nav>
    </>}
    {recheck.isError && <p role="status">Não foi possível verificar a tarefa. Pode repetir a verificação.</p>}
  </>;
}

function ownerLabel(row: Schemas['NotificationAttention'], staffId: string) {
  if (!row.owner_active) return 'Responsável indisponível';
  return row.owner === staffId ? 'Atribuída a si' : 'Atribuída a outro membro';
}
