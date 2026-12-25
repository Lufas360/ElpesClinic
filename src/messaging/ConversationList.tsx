import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useRef, useState, type RefObject } from 'react';
import type { Schemas } from '../api/client';
import { queryKeys, useConversations, useMe } from '../api/queries';
import ContactRecord from '../contacts/ContactRecord';
import type { Link } from '../ui/links';
import { Retry } from '../ui/Loaded';
import { Refused, refusalOf } from '../ui/refusal';
import { MessageHistory } from './MessageHistory';
import ContactLinkDialog, { type ContactLinkContext } from './ContactLinkDialog';
import ContactUnlinkDialog from './ContactUnlinkDialog';
import AppointmentReplyDialog, { type AppointmentReplyContext } from './AppointmentReplyDialog';
import { channelLabel, waitingOnLabel, waitingOnShortLabel } from './labels';
import NewContactForConversation from './NewContactForConversation';
import { useReplyAttempts, type ReplyAttempts } from './useReplyAttempts';

type Conversation = Schemas['Conversation'];
type InboxDialog = { action: 'contact'; contactId: string }
  | { action: 'create'; conversation: Conversation }
  | { action: 'link' | 'unlink'; context: ContactLinkContext }
  | { action: 'reply'; context: AppointmentReplyContext };

const linkStateLabels: Record<string, string> = {
  LINKED: 'Ligado',
  UNLINKED: 'Sem contacto',
  NEEDS_REVIEW: 'Por rever',
};

const outboundStateLabels: Record<string, string> = {
  PENDING: 'A enviar',
  UNKNOWN: 'Resultado desconhecido',
  SENT: 'Enviada',
  DELIVERED: 'Entregue',
  READ: 'Lida',
  FAILED: 'Falhou',
};

function lastMessageStatus(conversation: Conversation) {
  if (!conversation.last_message) return 'Sem mensagens';
  const { direction, state } = conversation.last_message;
  return direction === 'INBOUND' ? 'Recebida' : (outboundStateLabels[state] ?? 'Resultado desconhecido');
}

function lastActivityTime(value: string | null) {
  if (!value) return '—';
  return new Intl.DateTimeFormat('pt-PT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Lisbon' }).format(new Date(value));
}

function ConversationRow({
  conversation,
  selected,
  staffId,
  onSelect,
}: {
  conversation: Conversation;
  selected: boolean;
  staffId: string | undefined;
  onSelect: () => void;
}) {
  const assignment = !conversation.assigned_to
    ? 'Sem atribuição'
    : !staffId
      ? 'A confirmar responsável'
      : conversation.assigned_to === staffId
        ? 'Atribuída a si'
        : 'Atribuída a outro membro';
  return (
    <button
      className={`conversation-row${selected ? ' active' : ''}`}
      type="button"
      aria-current={selected ? 'true' : undefined}
      onClick={onSelect}
    >
      <span className="conversation-row-heading">
        <strong>{conversation.display_name}</strong>
        {conversation.unread_count > 0 && (
          <span className="conversation-unread" aria-label={`${conversation.unread_count} mensagens não lidas`}>
            {conversation.unread_count}
          </span>
        )}
        <time className="conversation-time" dateTime={conversation.last_message_at ?? undefined}>
          {lastActivityTime(conversation.last_message_at)}
        </time>
      </span>
      <span className="conversation-row-meta">
        <span>{channelLabel(conversation.provider)}</span>
        <span aria-label={waitingOnLabel(conversation.waiting_on)}>{waitingOnShortLabel(conversation.waiting_on)}</span>
        <span>{linkStateLabels[conversation.link_state] ?? 'Sem contacto'}</span>
        <span>{assignment}</span>
        {conversation.last_message && <span>{lastMessageStatus(conversation)}</span>}
      </span>
      <span className="conversation-preview">{conversation.last_message?.preview ?? 'Sem mensagens'}</span>
    </button>
  );
}

/** Inbox sidebar backed only by the provider-neutral conversation endpoint. `opens` is the
 * conversation that a link asked for. */
export function ConversationList({ opens }: { opens?: Link }) {
  const replyAttempts = useReplyAttempts();
  const [activeDialog, setActiveDialog] = useState<InboxDialog>();
  const trigger = useRef<HTMLButtonElement>(null);
  const inbox = useRef<HTMLElement>(null);
  function openAssociation(context: ContactLinkContext, button: HTMLButtonElement, action: 'link' | 'unlink') {
    if (activeDialog) return;
    trigger.current = button; setActiveDialog({ context, action });
  }
  const dismissDialog = () => setActiveDialog(undefined);
  const refusal = refusalOf(useMe()); // the dialogs name people too
  // Once the dialog is gone: while it is open, nothing behind it can have the focus.
  const dialogOpen = Boolean(activeDialog);
  useEffect(() => dialogOpen ? () => {
    const target = trigger.current?.isConnected && !trigger.current.disabled ? trigger.current
      : inbox.current?.querySelector<HTMLElement>('.message-history-heading') ?? inbox.current;
    target?.focus();
  } : undefined, [dialogOpen]);
  return <>
    {Object.keys(replyAttempts.attempts).length > 0 && <p className="conversation-refresh-status" role="status">Envios por confirmar: {Object.keys(replyAttempts.attempts).length}. Consulte a respetiva conversa antes de tentar outro envio.</p>}
    <InboxContent opens={opens} inboxRef={inbox} contactLinkActive={Boolean(activeDialog)} replyAttempts={replyAttempts}
      onContactOpen={(contactId, button) => {
        if (activeDialog) return;
        trigger.current = button; setActiveDialog({ action: 'contact', contactId });
      }}
      onContactCreate={(conversation, button) => {
        if (activeDialog) return;
        trigger.current = button; setActiveDialog({ action: 'create', conversation });
      }}
      onContactLink={(context, button) => openAssociation(context, button, 'link')}
      onContactUnlink={(context, button) => openAssociation(context, button, 'unlink')}
      appointmentReplyActive={activeDialog?.action === 'reply'}
      onHandleReply={(context, button) => {
        if (activeDialog) return;
        trigger.current = button; setActiveDialog({ action: 'reply', context });
      }} />
    <Refused.Provider value={refusal}>
    {activeDialog?.action === 'contact' && <ContactRecord contactId={activeDialog.contactId} onClose={dismissDialog} />}
    {activeDialog?.action === 'create' && <NewContactForConversation conversation={activeDialog.conversation} onClose={dismissDialog}
      onCreated={(contactId) => {
        trigger.current = null; // "Criar contacto" goes as soon as the conversation is read again
        setActiveDialog({ action: 'contact', contactId });
      }} />}
    {activeDialog?.action === 'link' && <ContactLinkDialog {...activeDialog.context} onDismiss={dismissDialog} />}
    {activeDialog?.action === 'unlink' && <ContactUnlinkDialog {...activeDialog.context} onDismiss={dismissDialog} />}
    {activeDialog?.action === 'reply' && <AppointmentReplyDialog {...activeDialog.context} onDismiss={dismissDialog} />}
    </Refused.Provider>
  </>;
}

/** The stable parent owns dialogs even when polling replaces the selected row. */
function InboxContent({ opens, inboxRef, contactLinkActive, onContactOpen, onContactCreate, onContactLink, onContactUnlink, onHandleReply, appointmentReplyActive, replyAttempts }: {
  opens?: Link;
  inboxRef: RefObject<HTMLElement | null>;
  contactLinkActive: boolean;
  onContactOpen: (contactId: string, trigger: HTMLButtonElement) => void;
  onContactCreate: (conversation: Conversation, trigger: HTMLButtonElement) => void;
  onContactLink: (context: ContactLinkContext, trigger: HTMLButtonElement) => void;
  onContactUnlink: (context: ContactLinkContext, trigger: HTMLButtonElement) => void;
  onHandleReply: (context: AppointmentReplyContext, trigger: HTMLButtonElement) => void;
  appointmentReplyActive: boolean;
  replyAttempts: ReplyAttempts;
}) {
  const [provider, setProvider] = useState<'' | 'WHATSAPP' | 'INSTAGRAM' | 'MESSENGER'>('');
  const [state, setState] = useState<'OPEN' | 'ARCHIVED'>('OPEN');
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [first, setFirst] = useState(opens?.id);
  const client = useQueryClient();
  const wanted = {
    provider: provider || undefined,
    state,
    unreadOnly: unreadOnly || undefined,
    page,
    pageSize: 20,
    first,
  };
  const inbox = useConversations(wanted);
  const { data, dataUpdatedAt, isPending, isError, fetchStatus, refetch } = inbox;
  const refusal = refusalOf(inbox);
  const me = useMe();
  const conversations = data?.results;
  const [selectedId, setSelectedId] = useState<string>();
  const selected = conversations?.find((conversation) => conversation.id === selectedId) ?? conversations?.[0];
  // The first conversation is shown by itself. Only choosing one tells the team that it was read, and
  // only until another one is shown: later it may come back by itself.
  const [chosenId, setChosenId] = useState(opens?.id);
  const bring = useCallback((selector: string) => { // phones have the conversation below the list
    const part = inboxRef.current?.querySelector(selector);
    if (part && part.getBoundingClientRect().top > window.innerHeight / 2) part.scrollIntoView({ block: 'start' });
  }, [inboxRef]);
  if (chosenId && conversations && chosenId !== selected?.id) setChosenId(undefined);
  function choose(id: string) {
    setSelectedId(id);
    setChosenId(id);
    bring('.conversation-stage');
    if (!unreadOnly || id === first) return;
    // Now that it is read it isn't among the unread any more, but it stays while staff look at it.
    client.setQueryData(queryKeys.conversations({ ...wanted, page: 1, first: id }), data);
    refilter(id);
  }
  // Following a link is choosing. The list is only asked for a conversation that it doesn't have, or
  // won't have once it is read.
  const [followed, setFollowed] = useState(opens);
  if (opens !== followed) {
    setFollowed(opens);
    if (opens) {
      setSelectedId(opens.id);
      setChosenId(opens.id);
      if (unreadOnly || !conversations?.some(({ id }) => id === opens.id)) refilter(opens.id);
    }
  }
  const brought = useRef<typeof opens>(undefined);
  useEffect(() => {
    if (!opens || !conversations || brought.current === opens) return;
    brought.current = opens;
    bring(conversations.some(({ id }) => id === opens.id) ? '.conversation-stage' : '.conversation-list');
  }, [opens, conversations, bring]);
  const [assignmentRefreshVersion, setAssignmentRefreshVersion] = useState(0);
  const [conversationRefreshVersion, setConversationRefreshVersion] = useState(0);
  const lastConversationDataUpdate = useRef(dataUpdatedAt);

  async function refreshAssignmentState() {
    const result = await refetch();
    if (result.isError) return false;
    setAssignmentRefreshVersion((version) => version + 1);
    return true;
  }

  useEffect(() => {
    if (!dataUpdatedAt || dataUpdatedAt === lastConversationDataUpdate.current) return;
    lastConversationDataUpdate.current = dataUpdatedAt;
    setConversationRefreshVersion((version) => version + 1);
  }, [dataUpdatedAt]);

  useEffect(() => {
    if (!conversations?.length) {
      setSelectedId(undefined);
      return;
    }
    if (!conversations.some((conversation) => conversation.id === selectedId)) {
      setSelectedId(conversations[0].id);
    }
  }, [conversations, selectedId]);

  function refilter(asked?: string) {
    setPage(1);
    setFirst(asked);
  }

  const hasFilters = Boolean(provider || state === 'ARCHIVED' || unreadOnly);
  function clearFilters() {
    setProvider('');
    setState('OPEN');
    setUnreadOnly(false);
    refilter();
  }

  const filters = (
    <div className="conversation-filters" aria-label="Filtros das conversas">
      <label>
        Canal
        <select
          value={provider}
          onChange={(event) => {
            setProvider(event.target.value as typeof provider);
            refilter();
          }}
        >
          <option value="">Todos os canais</option>
          <option value="WHATSAPP">WhatsApp</option>
          <option value="INSTAGRAM">Instagram</option>
          <option value="MESSENGER">Messenger</option>
        </select>
      </label>
      <label>
        Estado
        <select
          value={state}
          onChange={(event) => {
            setState(event.target.value as typeof state);
            refilter();
          }}
        >
          <option value="OPEN">Abertas</option>
          <option value="ARCHIVED">Arquivadas</option>
        </select>
      </label>
      <label className="conversation-unread-filter">
        <input
          type="checkbox"
          checked={unreadOnly}
          onChange={(event) => {
            setUnreadOnly(event.target.checked);
            refilter();
          }}
        />
        Apenas não lidas
      </label>
    </div>
  );

  if (isPending) {
    return <section ref={inboxRef} tabIndex={-1} className="inbox inbox-status frame" aria-live="polite">A carregar conversas…</section>;
  }

  if (isError && !conversations?.length) {
    return (
      <section ref={inboxRef} tabIndex={-1} className="inbox inbox-status frame" aria-live="polite">
        <p>{refusal?.reason ?? 'Não foi possível carregar as conversas.'}</p>
        <button className="secondary-button" type="button" onClick={() => void refreshAssignmentState()}><span>Tentar novamente</span></button>
      </section>
    );
  }

  if (!conversations || !selected) {
    return (
      <section ref={inboxRef} tabIndex={-1} className="inbox frame" aria-label="Caixa de entrada partilhada">
        <div className="conversation-list" aria-label="Conversas">
          {filters}
          <p className="history-status">{hasFilters ? 'Não existem conversas para estes filtros.' : 'Não existem conversas abertas.'}</p>
          {hasFilters && <button className="secondary-button" type="button" onClick={clearFilters}><span>Limpar filtros</span></button>}
        </div>
        <div className="conversation-stage">
          <h2>Sem conversa selecionada</h2>
          <p>{hasFilters ? 'Ajuste os filtros para encontrar uma conversa.' : 'Selecione um estado ou canal para procurar conversas arquivadas.'}</p>
        </div>
      </section>
    );
  }

  return <>
    {refusal && <div className="inbox inbox-status frame"><p role="alert">{refusal.reason}</p><Retry reading={refusal.reading} onRetry={refusal.onRetry} /></div>}
    <section ref={inboxRef} tabIndex={-1} className="inbox frame" aria-label="Caixa de entrada partilhada" hidden={Boolean(refusal)}>
      <div className="conversation-list" aria-label="Conversas">
        {filters}
        {me.isError && (
          <div className="conversation-refresh-status" role="status">
            <span>Não foi possível confirmar o responsável atual.</span>
            <button className="secondary-button" type="button" onClick={() => void me.refetch()}><span>Tentar novamente</span></button>
          </div>
        )}
        {isError && (
          <div className="conversation-refresh-status" role="status">
            <span>Não foi possível atualizar as conversas. O estado apresentado pode estar desatualizado.</span>
            <button className="secondary-button" type="button" onClick={() => void refreshAssignmentState()}><span>Tentar novamente</span></button>
          </div>
        )}
        {first && page === 1 && !conversations.some(({ id }) => id === first) && <p className="conversation-refresh-status" role="status">A conversa pedida já não existe.</p>}
        {conversations.map((conversation) => (
          <ConversationRow
            conversation={conversation}
            key={conversation.id}
            selected={conversation.id === selected.id}
            staffId={me.data?.id}
            onSelect={() => choose(conversation.id)}
          />
        ))}
        <nav className="history-pagination" aria-label="Paginação das conversas">
          <button className="secondary-button" type="button" disabled={!data?.previous} onClick={() => setPage((value) => Math.max(1, value - 1))}><span>Página anterior</span></button>
          <span>Página {page}</span>
          <button className="secondary-button" type="button" disabled={!data?.next} onClick={() => setPage((value) => value + 1)}><span>Página seguinte</span></button>
        </nav>
      </div>
      <MessageHistory
        conversation={selected}
        chosen={selected.id === chosenId}
        staffId={me.data?.id}
        assignmentRefreshVersion={assignmentRefreshVersion}
        conversationRefreshVersion={conversationRefreshVersion}
        refreshAssignmentState={refreshAssignmentState}
        onContactOpen={onContactOpen}
        onContactCreate={onContactCreate}
        onContactLink={onContactLink}
        onContactUnlink={onContactUnlink}
        contactLinkActive={contactLinkActive}
        associationReadReady={!isError && fetchStatus === 'idle'}
        onHandleReply={onHandleReply}
        appointmentReplyActive={appointmentReplyActive}
        replyAttempts={replyAttempts}
      />
    </section>
  </>;
}
