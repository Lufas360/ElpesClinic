import { useContext, useRef, useState } from 'react';
import { ApiError } from '../api/client';
import { useUnlinkIdentity } from '../api/queries';
import NoAccess from '../ui/NoAccess';
import { Refused } from '../ui/refusal';
import { useModal } from '../ui/useModal';
import type { ContactLinkContext } from './ContactLinkDialog';
import '../calendar/appointment-form.css';

/** Remove only the observed channel association; retain the contact and history. */
export default function ContactUnlinkDialog({ identityId, version, displayName, onDismiss }: ContactLinkContext & { onDismiss: () => void }) {
  const [context] = useState(() => ({ identityId, version, displayName }));
  const dialog = useModal(), refusal = useContext(Refused), busy = useRef(false);
  const [unknown, setUnknown] = useState(false), [success, setSuccess] = useState(false);
  const [conflict, setConflict] = useState(false), [feedback, setFeedback] = useState<string>();
  const mutation = useUnlinkIdentity();
  const locked = mutation.isPending || unknown || success || conflict;

  function dismiss() {
    if (busy.current || unknown) return;
    onDismiss();
  }
  async function save() {
    if (busy.current || success || conflict) return;
    busy.current = true; setFeedback(undefined);
    try {
      await mutation.mutateAsync({ identityId: context.identityId, version: context.version });
      setUnknown(false); setSuccess(true); setFeedback('Associação removida.');
    } catch (error) {
      const definitive = error instanceof ApiError && error.status >= 400 && error.status < 500 && error.status !== 408;
      setUnknown(!definitive);
      if (error instanceof ApiError && error.status === 409) {
        setConflict(true);
        setFeedback('A associação mudou. Feche e volte a abrir para rever a associação atual.');
      } else setFeedback(definitive ? error.message : 'Não foi possível confirmar a remoção. Confirme o mesmo pedido antes de continuar.');
    } finally { busy.current = false; }
  }

  return <dialog ref={dialog} className="appointment-dialog message-reply-dialog message-contact-dialog frame" aria-labelledby="contact-unlink-title"
    onCancel={(event) => { event.preventDefault(); dismiss(); }}>
    {refusal && <NoAccess refusal={refusal} titleId="contact-unlink-title" busy={mutation.isPending || unknown} onLeave={dismiss} />}
    <div className="booking-inner" hidden={Boolean(refusal)}>
      <div className="sheet-handle" aria-hidden="true" />
      <button className="booking-close" type="button" aria-label="Fechar janela" disabled={mutation.isPending || unknown} onClick={dismiss}>×</button>
      <p className="eyebrow">ELPES CLINIC / MENSAGENS</p>
      <h2 id={refusal ? undefined : 'contact-unlink-title'}>Remover associação</h2>
      <p>Conversa: {context.displayName}. Remove apenas a ligação deste perfil ao contacto. O contacto e o histórico são mantidos.</p>
      <div className="booking-form">
        {feedback && <p className="booking-notice" role="status">{feedback}</p>}
        <div className="booking-actions">
          <button type="button" className="secondary-button" disabled={mutation.isPending || unknown} onClick={dismiss}><span>Fechar</span></button>
          {unknown
            ? <button className="secondary-button message-discard-action" type="button" disabled={mutation.isPending} onClick={() => { void save(); }}><span>{mutation.isPending ? 'A confirmar…' : 'Confirmar o mesmo pedido'}</span></button>
            : !success && <button className="secondary-button message-discard-action" type="button" disabled={locked} onClick={() => { void save(); }}><span>{mutation.isPending ? 'A remover…' : 'Confirmar remoção'}</span></button>}
        </div>
      </div>
    </div>
  </dialog>;
}
