import { useRef, useState } from 'react';
import { ApiError } from '../api/client';
import { useSendMessage } from '../api/queries';

export type ReplyAttempt = { conversationId: string; body: string; clientRequestKey: string };
type ActiveAttempt = ReplyAttempt & { status: 'PENDING' | 'UNKNOWN' };
type Outcome = { feedback: string; body: string; clearDraftKey?: string };
type AttemptState = { attempts: Record<string, ActiveAttempt>; outcomes: Record<string, Outcome> };
const labels: Record<string, string> = { SENT: 'Enviada', DELIVERED: 'Entregue', READ: 'Lida', FAILED: 'Falhou' };

/** In-memory inbox lifetime only; never persist message bodies in browser storage. */
export function useReplyAttempts() {
  const [state, setState] = useState<AttemptState>({ attempts: {}, outcomes: {} });
  const current = useRef(state);
  const mutation = useSendMessage();
  function update(attempt: ReplyAttempt, active: ActiveAttempt | undefined, outcome: Outcome) {
    const attempts = { ...current.current.attempts };
    if (active) attempts[attempt.conversationId] = active;
    else delete attempts[attempt.conversationId];
    const next = { attempts, outcomes: { ...current.current.outcomes, [attempt.conversationId]: outcome } };
    current.current = next; setState(next);
  }
  async function send(attempt: ReplyAttempt) {
    const prior = current.current.attempts[attempt.conversationId];
    if (prior?.status === 'PENDING' || (prior && (prior.body !== attempt.body || prior.clientRequestKey !== attempt.clientRequestKey))) return;
    // Admission precedes HTTP. Observer unmounts cannot erase a request already sent.
    update(attempt, { ...attempt, status: 'PENDING' }, { feedback: 'A enviar…', body: attempt.body });
    try {
      const message = await mutation.mutateAsync(attempt);
      if (message.state === 'FAILED' || ['SENT', 'DELIVERED', 'READ'].includes(message.state)) {
        update(attempt, undefined, { feedback: labels[message.state], body: attempt.body,
          ...(message.state === 'FAILED' ? {} : { clearDraftKey: attempt.clientRequestKey }) });
      } else {
        update(attempt, { ...attempt, status: 'UNKNOWN' }, { feedback: message.state === 'PENDING' ? 'A enviar' : 'Resultado desconhecido', body: attempt.body });
      }
    } catch (error) {
      if (!prior && error instanceof ApiError && error.status >= 400 && error.status < 500 && error.status !== 408) {
        update(attempt, undefined, { feedback: error.message, body: attempt.body });
      } else {
        update(attempt, { ...attempt, status: 'UNKNOWN' }, { feedback: 'Não foi possível confirmar o envio. Confirme esta tentativa antes de editar ou enviar outra resposta.', body: attempt.body });
      }
    }
  }
  return { ...state, send };
}

export type ReplyAttempts = ReturnType<typeof useReplyAttempts>;
