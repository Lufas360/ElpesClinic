import { useEffect, useState } from 'react';
import type { Schemas } from '../api/client';
import { useConversations } from '../api/queries';

type Conversation = Schemas['Conversation'];

const providerLabels: Record<string, string> = {
  WHATSAPP: 'WhatsApp',
  INSTAGRAM: 'Instagram',
  MESSENGER: 'Messenger',
};

const linkStateLabels: Record<string, string> = {
  LINKED: 'Ligado',
  UNLINKED: 'Sem contacto',
  NEEDS_REVIEW: 'Por rever',
};

const waitingOnLabels: Record<string, string> = {
  CLINIC: 'Aguarda clínica',
  CONTACT: 'Aguarda contacto',
  NONE: 'Sem ação pendente',
};

const waitingOnCompactLabels: Record<string, string> = {
  CLINIC: 'Clínica',
  CONTACT: 'Contacto',
  NONE: 'Sem ação',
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
  onSelect,
}: {
  conversation: Conversation;
  selected: boolean;
  onSelect: () => void;
}) {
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
        <span>{providerLabels[conversation.provider] ?? 'Canal desconhecido'}</span>
        <span aria-label={waitingOnLabels[conversation.waiting_on] ?? 'Sem ação pendente'}>
          {waitingOnCompactLabels[conversation.waiting_on] ?? 'Sem ação'}
        </span>
        <span>{linkStateLabels[conversation.link_state] ?? 'Sem contacto'}</span>
        <span>{conversation.assigned_to ? 'Atribuída' : 'Sem atribuição'}</span>
        {conversation.last_message && <span>{lastMessageStatus(conversation)}</span>}
      </span>
      <span className="conversation-preview">{conversation.last_message?.preview ?? 'Sem mensagens'}</span>
    </button>
  );
}

/** Inbox sidebar backed only by the provider-neutral conversation endpoint. */
export function ConversationList() {
  const { data, isPending, isError, refetch } = useConversations();
  const conversations = data?.results;
  const [selectedId, setSelectedId] = useState<string>();

  useEffect(() => {
    if (!conversations?.length) {
      setSelectedId(undefined);
      return;
    }
    if (!conversations.some((conversation) => conversation.id === selectedId)) {
      setSelectedId(conversations[0].id);
    }
  }, [conversations, selectedId]);

  if (isPending) {
    return <section className="inbox inbox-status frame" aria-live="polite">A carregar conversas…</section>;
  }

  if (isError) {
    return (
      <section className="inbox inbox-status frame" aria-live="polite">
        <p>Não foi possível carregar as conversas.</p>
        <button className="secondary-button" type="button" onClick={() => void refetch()}><span>Tentar novamente</span></button>
      </section>
    );
  }

  if (!conversations?.length) {
    return <section className="inbox inbox-status frame">Não existem conversas abertas.</section>;
  }

  const selected = conversations.find((conversation) => conversation.id === selectedId) ?? conversations[0];

  return (
    <section className="inbox frame" aria-label="Caixa de entrada partilhada">
      <div className="conversation-list" aria-label="Conversas">
        {conversations.map((conversation) => (
          <ConversationRow
            conversation={conversation}
            key={conversation.id}
            selected={conversation.id === selected.id}
            onSelect={() => setSelectedId(conversation.id)}
          />
        ))}
      </div>
      <div className="conversation-stage" aria-live="polite">
        <p className="eyebrow">CONVERSA SELECIONADA</p>
        <h2>{selected.display_name}</h2>
        <p>O histórico e as respostas serão apresentados no próximo checkpoint.</p>
      </div>
    </section>
  );
}
