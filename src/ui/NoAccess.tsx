import type { ReactNode } from 'react';
import { Retry } from './Loaded';
import type { Refusal } from './refusal';

/** In a dialog, in place of what staff may not see for now. That is still there, hidden, with what
 * was typed in it, so leaving can still ask first. */
export default function NoAccess({ refusal: { reason, reading, onRetry }, titleId, busy, onLeave, children }: {
  refusal: Refusal;
  titleId: string;
  busy: boolean;
  onLeave: () => void;
  children?: ReactNode;
}) {
  return <div className="booking-inner no-access">
    <div className="sheet-handle" aria-hidden="true" />
    <button className="booking-close" type="button" aria-label="Fechar janela" disabled={busy} onClick={onLeave}>×</button>
    <p className="eyebrow">ELPES CLINIC</p>
    <h2 id={titleId}>Sem acesso</h2>
    <p role="alert">{reason}</p>
    <p>Esta janela volta como estava quando tiver acesso.</p>
    <div className="booking-actions"><Retry reading={reading} onRetry={onRetry} data-autofocus /></div>
    {children}
  </div>;
}
