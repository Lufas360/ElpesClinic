import { useEffect, useState } from 'react';
import type { Schemas } from '../api/client';
import { useConversationMessages } from '../api/queries';

type Conversation = Schemas['Conversation'];
type Message = Schemas['Message'];

const providerLabels: Record<string, string> = {
  WHATSAPP: 'WhatsApp',
  INSTAGRAM: 'Instagram',
  MESSENGER: 'Messenger',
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

function HistoryMessage({ message }: { message: Message }) {
  const isOutbound = message.direction === 'OUTBOUND';
  const state = messageStateLabels[message.state] ?? 'Resultado desconhecido';

  return (
    <article className={`message-bubble${isOutbound ? ' outbound' : ''}`}>
      <p>{message.body || 'Mensagem não suportada'}</p>
      <footer>
        {message.media_type && <span>{message.media_type}</span>}
        <time dateTime={message.sent_at}>{messageTime(message.sent_at)}</time>
        <span>{state}</span>
      </footer>
    </article>
  );
}

function SelectedMessageHistory({ conversation }: { conversation: Conversation }) {
  const [page, setPage] = useState(1);
  const { data, isPending, isError, refetch } = useConversationMessages(conversation.id, { page, pageSize: 20 });

  useEffect(() => setPage(1), [conversation.id]);

  return (
    <div className="conversation-stage" aria-live="polite">
      <header className="conversation-header">
        <div>
          <p className="eyebrow">CONVERSA SELECIONADA</p>
          <h2>{conversation.display_name}</h2>
        </div>
        <span className="conversation-provider">{providerLabels[conversation.provider] ?? 'Canal desconhecido'}</span>
      </header>

      {isPending && <p className="history-status">A carregar histórico…</p>}

      {isError && (
        <div className="history-status">
          <p>Não foi possível carregar o histórico.</p>
          <button className="secondary-button" type="button" onClick={() => void refetch()}><span>Tentar novamente</span></button>
        </div>
      )}

      {data && data.results.length === 0 && <p className="history-status">Ainda não existem mensagens nesta conversa.</p>}

      {data && data.results.length > 0 && (
        <>
          <ol className="message-history" aria-label={`Histórico de ${conversation.display_name}`}>
            {data.results.map((message) => <li key={message.id}><HistoryMessage message={message} /></li>)}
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
    </div>
  );
}

/** Selected conversation history. It reads only through the provider-neutral messaging contract. */
export function MessageHistory({ conversation }: { conversation: Conversation }) {
  return <SelectedMessageHistory key={conversation.id} conversation={conversation} />;
}
