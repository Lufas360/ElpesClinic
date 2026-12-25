import { useEffect, useRef, useState } from 'react';
import { ApiError, mayNotSee, type Schemas } from '../api/client';
import {
  useClaimConversation,
  useConversationMessages,
  useMarkConversationRead,
  useReleaseConversation,
} from '../api/queries';
import type { AppointmentReplyContext } from './AppointmentReplyDialog';
import type { ContactLinkContext } from './ContactLinkDialog';
import { channelLabel } from './labels';
import { useReplyAttempts, type ReplyAttempt, type ReplyAttempts } from './useReplyAttempts';
import '../ui/workspace.css';

type Conversation = Schemas['Conversation'];
type Message = Schemas['Message'];
type MessageHistoryProps = {
  conversation: Conversation;
  /** Whether staff opened it, so its messages count as read. */
  chosen?: boolean;
  staffId?: string;
  refreshAssignmentState?: () => Promise<boolean>;
  assignmentRefreshVersion?: number;
  conversationRefreshVersion?: number;
  onContactOpen?: (contactId: string, trigger: HTMLButtonElement) => void;
  onContactCreate?: (conversation: Conversation, trigger: HTMLButtonElement) => void;
  onContactLink?: (context: ContactLinkContext, trigger: HTMLButtonElement) => void;
  onContactUnlink?: (context: ContactLinkContext, trigger: HTMLButtonElement) => void;
  contactLinkActive?: boolean;
  associationReadReady?: boolean;
  onHandleReply?: (context: AppointmentReplyContext, trigger: HTMLButtonElement) => void;
  appointmentReplyActive?: boolean;
  replyAttempts?: ReplyAttempts;
};

const messageStateLabels: Record<string, string> = {
  RECEIVED: 'Recebida',
  PENDING: 'A enviar',
  UNKNOWN: 'Resultado desconhecido',
  SENT: 'Enviada',
  DELIVERED: 'Entregue',
  READ: 'Lida',
  FAILED: 'Falhou',
};

function messageTime(value: string) {
  return new Intl.DateTimeFormat('pt-PT', {
    hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Lisbon',
  }).format(new Date(value));
}

const appointmentReplyLabels: Record<string, string> = {
  CONFIRMED: 'Confirmou a marcação',
  CHANGE_REQUEST: 'Pediu alteração',
  CANCEL_REQUEST: 'Pediu cancelamento',
  DELIVERY_FAILURE: 'Falha de entrega',
};

const followUpStateLabels: Record<string, string> = {
  OPEN: 'Tarefa aberta', DONE: 'Tarefa concluída', CANCELLED: 'Tarefa cancelada',
};

const failedMessageReasons = new Map<string, Map<string, string>>([
  ['INSTAGRAM', new Map([
    ['instagram_reply_window_expired', 'Janela de resposta do Instagram encerrada.'],
    ['instagram_message_permission_missing', 'Permissão de mensagens do Instagram indisponível.'],
    ['instagram_message_permission_revoked', 'Permissão de mensagens do Instagram revogada.'],
    ['instagram_professional_account_required', 'É necessária uma conta profissional do Instagram.'],
    ['instagram_recipient_initiation_required', 'É necessária uma mensagem inicial do contacto no Instagram.'],
    ['instagram_invalid_inbound_timestamp', 'Não foi possível validar a data da mensagem inicial do Instagram.'],
    ['instagram_unsupported_action', 'Este tipo de resposta não é suportado no Instagram.'],
    ['instagram_access_unavailable', 'Ligação de mensagens do Instagram indisponível.'],
  ])],
  ['MESSENGER', new Map([
    ['messenger_reply_window_expired', 'Janela de resposta do Messenger encerrada.'],
    ['messenger_message_permission_missing', 'Permissão de mensagens do Messenger indisponível.'],
    ['messenger_message_permission_revoked', 'Permissão de mensagens do Messenger revogada.'],
    ['messenger_page_required', 'É necessária uma Página do Facebook para usar o Messenger.'],
    ['messenger_recipient_initiation_required', 'É necessária uma mensagem inicial do contacto no Messenger.'],
    ['messenger_invalid_inbound_timestamp', 'Não foi possível validar a data da mensagem inicial do Messenger.'],
    ['messenger_unsupported_action', 'Este tipo de resposta não é suportado no Messenger.'],
    ['messenger_access_unavailable', 'Ligação de mensagens do Messenger indisponível.'],
  ])],
]);

function HistoryMessage({ message, staffId, provider, onHandle }: { message: Message; staffId: string | undefined; provider: string; onHandle?: (trigger: HTMLButtonElement) => void }) {
  const isOutbound = message.direction === 'OUTBOUND';
  const state = messageStateLabels[message.state] ?? 'Resultado desconhecido';
  const task = message.follow_up;
  const requestWithoutTask = !task && (message.appointment_reply === 'CHANGE_REQUEST' || message.appointment_reply === 'CANCEL_REQUEST');
  const failureReason = isOutbound && message.state === 'FAILED'
    ? failedMessageReasons.get(provider)?.get(message.error_code ?? '') ?? 'Não foi possível enviar esta mensagem.' : undefined;

  return (
    <article className={`message-bubble${isOutbound ? ' outbound' : ''}`}>
      <p>{message.body || 'Mensagem não suportada'}</p>
      {failureReason && <p className="reply-feedback" role="status">{failureReason}</p>}
      {(message.appointment_reply || task) && (
        <div className="message-context" role="group" aria-label="Seguimento da mensagem">
          {message.appointment_reply && <span>Resposta à marcação: {appointmentReplyLabels[message.appointment_reply]}</span>}
          {task && <>
            <strong>{followUpStateLabels[task.state]}</strong>
            <span>Origem da tarefa: {appointmentReplyLabels[task.reason]}</span>
            <span>Prazo: <time dateTime={task.due_at}>{new Intl.DateTimeFormat('pt-PT', {
              day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Lisbon',
            }).format(new Date(task.due_at))}</time></span>
            <span>{!staffId ? 'Responsável atribuído' : task.owner === staffId ? 'Responsável: atribuída a si' : 'Responsável: outro membro da equipa'}</span>
          </>}
          {requestWithoutTask && <strong>Pedido registado sem tarefa. Necessita de seguimento.</strong>}
        </div>
      )}
      <footer>
        {message.media_type && <span>{message.media_type}</span>}
        <time dateTime={message.sent_at}>{messageTime(message.sent_at)}</time>
        <span>{state}</span>
      </footer>
      {onHandle && <button className="secondary-button message-handle-action" type="button" onClick={(event) => onHandle(event.currentTarget)}><span>Tratar resposta à marcação</span></button>}
    </article>
  );
}

function SelectedMessageHistory({
  conversation,
  chosen = true,
  staffId,
  refreshAssignmentState = async () => true,
  assignmentRefreshVersion = 0,
  conversationRefreshVersion = 0,
  replyAttempts,
  onContactOpen,
  onContactCreate,
  onContactLink,
  onContactUnlink,
  contactLinkActive = false,
  associationReadReady = true,
  onHandleReply,
  appointmentReplyActive = false,
}: Omit<MessageHistoryProps, 'replyAttempts'> & { replyAttempts: ReplyAttempts }) {
  const unresolvedReply = replyAttempts.attempts[conversation.id];
  const outcome = replyAttempts.outcomes[conversation.id];
  const clearDraftKey = outcome?.clearDraftKey;
  const [page, setPage] = useState(1);
  const [draft, setDraft] = useState(clearDraftKey ? '' : outcome?.body ?? '');
  const [sendFeedback, setSendFeedback] = useState<string>();
  const [assignmentRefreshPending, setAssignmentRefreshPending] = useState(false);
  const [readRetryToken, setReadRetryToken] = useState(0);
  const [readFeedback, setReadFeedback] = useState<string>();
  const readRevisionAttempted = useRef<number | undefined>(undefined);
  const observedConversationRefresh = useRef(conversationRefreshVersion);
  const { data: read, isPending, isError, error, refetch } = useConversationMessages(conversation.id, { page, pageSize: 20 });
  const data = mayNotSee(error) ? undefined : read;
  const markRead = useMarkConversationRead();
  const sendPending = unresolvedReply?.status === 'PENDING';
  const claimConversation = useClaimConversation();
  const releaseConversation = useReleaseConversation();
  const assignmentPending = claimConversation.isPending || releaseConversation.isPending;
  const isOwner = Boolean(staffId && conversation.assigned_to === staffId);
  const isUnassigned = !conversation.assigned_to;
  const assignmentNeedsRefresh = assignmentRefreshPending;
  const canReply = isOwner && !assignmentPending && !assignmentNeedsRefresh;
  const unresolvedReplyHere = unresolvedReply?.conversationId === conversation.id;

  useEffect(() => { if (clearDraftKey) setDraft(''); }, [clearDraftKey]);

  const ownershipMessage = assignmentNeedsRefresh
    ? 'A confirmar a atribuição atual…'
    : !staffId
    ? 'A confirmar o responsável atual…'
    : isUnassigned
      ? 'Assuma esta conversa antes de responder.'
      : isOwner
        ? 'Esta conversa está atribuída a si.'
        : 'Esta conversa está atribuída a outro membro da equipa.';

  useEffect(() => setPage(1), [conversation.id]);

  useEffect(() => {
    if (assignmentRefreshVersion > 0) setAssignmentRefreshPending(false);
  }, [assignmentRefreshVersion]);

  useEffect(() => {
    if (!assignmentRefreshPending) {
      observedConversationRefresh.current = conversationRefreshVersion;
      return;
    }
    if (conversationRefreshVersion === observedConversationRefresh.current) return;
    observedConversationRefresh.current = conversationRefreshVersion;
    void refreshAssignmentState();
  }, [assignmentRefreshPending, conversationRefreshVersion, refreshAssignmentState]);

  useEffect(() => {
    if (!chosen || !data || conversation.unread_count === 0 || readRevisionAttempted.current === conversation.unread_revision) return;
    readRevisionAttempted.current = conversation.unread_revision;
    markRead.mutate({ conversationId: conversation.id, unreadRevision: conversation.unread_revision }, {
      onSuccess: () => setReadFeedback(undefined),
      onError: (error) => setReadFeedback(
        error instanceof ApiError && error.status === 409
          ? 'Chegou uma mensagem nova. Atualize a conversa e tente marcar como lida novamente.'
          : 'Não foi possível marcar a conversa como lida.',
      ),
    });
  }, [chosen, conversation.id, conversation.unread_count, conversation.unread_revision, data, markRead, readRetryToken]);

  function sendReply(attempt: ReplyAttempt) {
    setSendFeedback(undefined);
    void replyAttempts.send(attempt);
  }

  function submitReply(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = draft.trim();
    if (!body || !canReply || sendPending || unresolvedReplyHere) return;
    sendReply({ conversationId: conversation.id, body, clientRequestKey: crypto.randomUUID() });
  }

  function onAssignmentError(error: unknown) {
    setAssignmentRefreshPending(true);
    setSendFeedback(
      error instanceof ApiError && error.status === 409
        ? 'A atribuição mudou. Atualize a conversa antes de tentar novamente; o rascunho foi mantido.'
        : error instanceof Error ? error.message : 'Não foi possível atualizar a atribuição.',
    );
    void refreshAssignmentState();
  }

  function claim() {
    setSendFeedback(undefined);
    setAssignmentRefreshPending(false);
    claimConversation.mutate(
      { conversationId: conversation.id, assignmentVersion: conversation.assignment_version },
      { onError: onAssignmentError },
    );
  }

  function release() {
    setSendFeedback(undefined);
    setAssignmentRefreshPending(false);
    releaseConversation.mutate(
      { conversationId: conversation.id, assignmentVersion: conversation.assignment_version },
      { onError: onAssignmentError },
    );
  }

  return (
    <div className="conversation-stage" aria-live="polite">
      <header className="conversation-header">
        <div>
          <p className="eyebrow">CONVERSA SELECIONADA</p>
          <h2 className="message-history-heading" tabIndex={-1}>{conversation.display_name}</h2>
          {conversation.contact && onContactOpen && <button className="text-action" type="button" onClick={(event) => onContactOpen(conversation.contact!, event.currentTarget)}>Ver contacto</button>}
        </div>
        <div className="conversation-header-actions">
          <span className="conversation-provider">{channelLabel(conversation.provider)}</span>
          {staffId && onContactLink && <button className="secondary-button message-contact-action" type="button" disabled={appointmentReplyActive || !associationReadReady} onClick={(event) => onContactLink({ identityId: conversation.channel_identity, version: conversation.identity_version, displayName: conversation.display_name }, event.currentTarget)}>
            <span>{conversation.contact ? 'Alterar associação' : 'Associar contacto'}</span>
          </button>}
          {staffId && !conversation.contact && onContactCreate && <button className="secondary-button message-contact-action" type="button" onClick={(event) => onContactCreate(conversation, event.currentTarget)}>
            <span>Criar contacto</span>
          </button>}
          {staffId && conversation.contact && onContactUnlink && <button className="secondary-button message-contact-action" type="button" disabled={appointmentReplyActive || !associationReadReady} onClick={(event) => onContactUnlink({ identityId: conversation.channel_identity, version: conversation.identity_version, displayName: conversation.display_name }, event.currentTarget)}>
            <span>Remover associação</span>
          </button>}
          <div className="assignment-control">
            <span role="status">{ownershipMessage}</span>
            {isUnassigned && staffId && (
              <button className="secondary-button" type="button" disabled={assignmentPending} onClick={claim}>
                <span>{assignmentPending ? 'A atualizar…' : 'Assumir conversa'}</span>
              </button>
            )}
            {isOwner && (
              <button className="secondary-button" type="button" disabled={assignmentPending} onClick={release}>
                <span>{assignmentPending ? 'A atualizar…' : 'Libertar conversa'}</span>
              </button>
            )}
          </div>
        </div>
      </header>

      {conversation.provider === 'INSTAGRAM' && <p className="reply-mode">Histórico local do Instagram. Mensagens anteriores à ligação podem não estar disponíveis.</p>}
      {conversation.provider === 'MESSENGER' && <p className="reply-mode">Histórico local do Messenger. Mensagens anteriores à ligação podem não estar disponíveis.</p>}

      {isPending && <p className="history-status">A carregar histórico…</p>}

      {isError && (
        <div className="history-status">
          <p>{mayNotSee(error) ? error.message : 'Não foi possível carregar o histórico.'}</p>
          <button className="secondary-button" type="button" onClick={() => void refetch()}><span>Tentar novamente</span></button>
        </div>
      )}

      {data && data.results.length === 0 && <p className="history-status">Ainda não existem mensagens nesta conversa.</p>}

      {data && data.results.length > 0 && (
        <>
          <ol className="message-history" aria-label={`Histórico de ${conversation.display_name}`}>
            {data.results.map((message) => <li key={message.id}><HistoryMessage message={message} staffId={staffId} provider={conversation.provider}
                onHandle={message.direction === 'INBOUND' && conversation.contact && conversation.link_state === 'LINKED' && staffId && onHandleReply
                ? (trigger) => { if (!contactLinkActive) onHandleReply({ messageId: message.id, contactId: conversation.contact!, staffId, receivedAt: message.sent_at }, trigger); }
                : undefined} /></li>)}
          </ol>
          <nav className="history-pagination" aria-label="Paginação do histórico">
            <button
              className="secondary-button"
              type="button"
              disabled={!data.previous}
              onClick={() => setPage((current) => Math.max(1, current - 1))}
            ><span>Página anterior</span></button>
            <span>Página {page}</span>
            <button
              className="secondary-button"
              type="button"
              disabled={!data.next}
              onClick={() => setPage((current) => current + 1)}
            ><span>Página seguinte</span></button>
          </nav>
        </>
      )}

      {data && !isError && (
        <form className="reply-form" onSubmit={submitReply}>
          <label htmlFor="message-reply">Resposta</label>
          <textarea
            id="message-reply"
            value={unresolvedReply?.body ?? draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="Escreva uma resposta…"
            rows={3}
            disabled={!canReply || sendPending || unresolvedReplyHere}
          />
          <div className="reply-form-footer">
            <span className="reply-mode">{canReply ? 'A resposta utiliza o canal associado a esta conversa.' : ownershipMessage}</span>
            {unresolvedReplyHere ? (
              <button className="secondary-button" type="button" disabled={sendPending} onClick={() => sendReply(unresolvedReply)}>
                <span>{sendPending ? 'A confirmar…' : 'Tentar confirmar envio'}</span>
              </button>
            ) : (
              <button className="primary-button" type="submit" disabled={!draft.trim() || !canReply || sendPending}>
              <span>{sendPending ? 'A enviar…' : 'Enviar resposta'}</span>
              </button>
            )}
          </div>
          {(sendFeedback ?? outcome?.feedback) && <p className="reply-feedback" role="status">{sendFeedback ?? outcome?.feedback}</p>}
        </form>
      )}
      {readFeedback && (
        <div className="reply-feedback" role="status">
          <span>{readFeedback}</span>
          <button
            className="secondary-button"
            type="button"
            onClick={() => {
              readRevisionAttempted.current = undefined;
              setReadFeedback(undefined);
              setReadRetryToken((value) => value + 1);
            }}
          >
            <span>Tentar novamente</span>
          </button>
        </div>
      )}
    </div>
  );
}

/** Selected conversation history. It reads only through the provider-neutral messaging contract. */
export function MessageHistory(props: MessageHistoryProps) {
  if (!props.replyAttempts) return <SelfManagedHistory {...props} />;
  return <SelectedMessageHistory {...props} key={props.conversation.id} replyAttempts={props.replyAttempts} />;
}

/** Standalone consumers still get one owner outside the keyed history view. */
function SelfManagedHistory(props: Omit<MessageHistoryProps, 'replyAttempts'>) {
  const replyAttempts = useReplyAttempts();
  return <MessageHistory {...props} replyAttempts={replyAttempts} />;
}
