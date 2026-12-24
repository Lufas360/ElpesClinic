import { useContext, useEffect, useId, useRef, useState, type ReactNode } from 'react';
import '../calendar/appointment-form.css';
import NoAccess from './NoAccess';
import { Refused } from './refusal';
import { useModal, useStay } from './useModal';

/** The standard dialog (docs/design/overlays.md): 520px, a bottom sheet on phones. It stays open
 * while `busy`, and asks before leaving while `dirty`. */
export default function Dialog({ eyebrow, title, onClose, busy = false, dirty = false, warning = 'Existem alterações por guardar.', children }: {
  eyebrow: string;
  title: string;
  onClose: () => void;
  busy?: boolean;
  dirty?: boolean;
  /** What leaving would lose. */
  warning?: string;
  children: (dismiss: () => void) => ReactNode;
}) {
  const stay = useRef<HTMLButtonElement>(null);
  const dialog = useModal(stay);
  const refusal = useContext(Refused);
  const titleId = useId();
  const [asking, setAsking] = useState(false);
  // With nothing left to lose, or while it is being saved, the question is over.
  if (asking && (busy || !dirty)) setAsking(false);
  useEffect(() => { if (asking) stay.current?.focus(); }, [asking]);
  useStay(busy || dirty);

  function dismiss() {
    if (busy) return;
    if (dirty) setAsking(true);
    else onClose();
  }

  const question = asking && <div className="booking-notice message-discard-prompt" role="status">
    <p>{warning}</p>
    <div className="booking-actions">
      <button ref={stay} className="secondary-button" type="button" onClick={() => setAsking(false)}><span>Continuar a editar</span></button>
      <button className="secondary-button message-discard-action" type="button" onClick={onClose}><span>Descartar alterações</span></button>
    </div>
  </div>;

  return <dialog ref={dialog} className="appointment-dialog shared-dialog frame" aria-labelledby={titleId}
    onCancel={(event) => { event.preventDefault(); dismiss(); }}>
    {refusal && <NoAccess refusal={refusal} titleId={titleId} busy={busy} onLeave={dismiss}>{question}</NoAccess>}
    <div className="booking-inner" hidden={Boolean(refusal)}>
      <div className="sheet-handle" aria-hidden="true" />
      <button className="booking-close" type="button" aria-label="Fechar janela" disabled={busy} onClick={dismiss}>×</button>
      <p className="eyebrow">{eyebrow}</p>
      <h2 id={refusal ? undefined : titleId}>{title}</h2>
      {children(dismiss)}
      {!refusal && question}
    </div>
  </dialog>;
}
