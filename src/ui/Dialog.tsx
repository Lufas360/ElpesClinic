import { useCallback, useContext, useEffect, useId, useRef, useState, type MouseEvent, type ReactNode } from 'react';
import '../calendar/appointment-form.css';
import { follow } from './back';
import NoAccess from './NoAccess';
import { Refused } from './refusal';
import { useModal, useStay } from './useModal';
import { Forms, type FormState } from './useUnsaved';

/** Leaves the dialog, or only goes to what `then` shows. It asks first if that loses something. */
export type Leave = (then?: () => void, loses?: boolean) => void;

/** The standard dialog (docs/design/overlays.md): 520px, a bottom sheet on phones. It stays open
 * while `busy`, and asks before leaving while `dirty`; forms inside it say so with `useUnsaved`. */
export default function Dialog({ eyebrow, title, onClose, busy: saving = false, dirty: changed = false, warning = 'Existem alterações por guardar.', children }: {
  eyebrow: string;
  title: string;
  onClose: () => void;
  busy?: boolean;
  dirty?: boolean;
  /** What leaving would lose. */
  warning?: string;
  children: (leave: Leave) => ReactNode;
}) {
  const stay = useRef<HTMLButtonElement>(null);
  const dialog = useModal(stay);
  const refusal = useContext(Refused);
  const titleId = useId();
  const [forms, setForms] = useState<ReadonlyMap<string, FormState>>(new Map());
  const report = useCallback((form: string, state?: FormState) => setForms((current) => {
    const next = new Map(current);
    if (state) next.set(form, state);
    else next.delete(form);
    return next;
  }), []);
  const busy = saving || [...forms.values()].some((form) => form.busy);
  const dirty = changed || [...forms.values()].some((form) => form.dirty);
  const [asking, setAsking] = useState<{ then: () => void }>();
  // With nothing left to lose, or while it is being saved, the question is over.
  if (asking && (busy || !dirty)) setAsking(undefined);
  useEffect(() => { if (asking) stay.current?.focus(); }, [asking]);
  useStay(busy || dirty);

  const leave: Leave = (then = onClose, loses = dirty) => {
    if (busy) return;
    if (loses) setAsking({ then });
    else then();
  };

  /** A link to a page leaves the dialog like anything else. The browser opens the other tabs. */
  function followLink(event: MouseEvent<HTMLElement>) {
    const link = (event.target as Element).closest<HTMLAnchorElement>('a[href^="#"]');
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    leave(() => { onClose(); follow(link.hash); });
  }

  const question = asking && <div className="booking-notice message-discard-prompt" role="status">
    <p>{warning}</p>
    <div className="booking-actions">
      <button ref={stay} className="secondary-button" type="button" onClick={() => setAsking(undefined)}><span>Continuar a editar</span></button>
      <button className="secondary-button message-discard-action" type="button" onClick={() => { setAsking(undefined); asking.then(); }}><span>Descartar alterações</span></button>
    </div>
  </div>;

  return <dialog ref={dialog} className="appointment-dialog shared-dialog frame" aria-labelledby={titleId}
    onCancel={(event) => { event.preventDefault(); leave(); }}>
    {refusal && <NoAccess refusal={refusal} titleId={titleId} busy={busy} onLeave={() => leave()}>{question}</NoAccess>}
    <div className="booking-inner" hidden={Boolean(refusal)}>
      <div className="sheet-handle" aria-hidden="true" />
      <button className="booking-close" type="button" aria-label="Fechar janela" disabled={busy} onClick={() => leave()}>×</button>
      <p className="eyebrow">{eyebrow}</p>
      <h2 id={refusal ? undefined : titleId}>{title}</h2>
      <div className="dialog-body" onClick={followLink}><Forms.Provider value={report}>{children(leave)}</Forms.Provider></div>
      {!refusal && question}
    </div>
  </dialog>;
}
