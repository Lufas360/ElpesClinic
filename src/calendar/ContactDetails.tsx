import { useEffect, useRef, useState } from 'react';
import { journeyStages, isJourneyStage, type DemoContact, type JourneyStage } from './demoContacts';
import './appointment-form.css';

export default function ContactDetails({ contact, service, record, onSave, onDismiss }: {
  contact: string; service: string; onDismiss: () => void;
  record?: DemoContact; onSave?: (id: string, stage: JourneyStage) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const [stage, setStage] = useState<string>(record?.stage ?? '');
  const [error, setError] = useState('');
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    closeButton.current?.focus();
    return () => element?.close();
  }, []);
  function dismiss() {
    dialog.current?.close();
    onDismiss();
  }
  return (
    <dialog ref={dialog} className="appointment-dialog frame" aria-labelledby="contact-title"
      onCancel={(event) => { event.preventDefault(); dismiss(); }}
      onKeyDown={(event) => {
        if (event.key !== 'Tab') return;
        const controls = event.currentTarget.querySelectorAll<HTMLElement>('button:not(:disabled), select:not(:disabled)');
        const first = controls[0], last = controls[controls.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault(); last?.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault(); first?.focus();
        }
      }}
      onClick={(event) => {
        if (event.target !== event.currentTarget) return;
        const rect = event.currentTarget.getBoundingClientRect();
        if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dismiss();
      }}>
      <div className="booking-inner">
        <div className="sheet-handle" aria-hidden="true" />
        <button ref={closeButton} type="button" className="booking-close" aria-label="Fechar janela" onClick={dismiss}>×</button>
        <p className="eyebrow">CONTACTO / EXEMPLO</p>
        <h2 id="contact-title">{record?.name ?? contact}</h2>
        <p>{record?.interest ?? service} · {record?.channel ?? 'Origem não indicada'}</p>
        <form className="booking-form" onSubmit={(event) => {
          event.preventDefault();
          if (!record || !onSave || !isJourneyStage(stage)) { setError('Escolha uma etapa disponível.'); return; }
          onSave(record.id, stage);
          dismiss();
        }}>
          <label>Etapa da jornada<select value={stage} disabled={!record || !onSave} onChange={(event) => { setStage(event.target.value); setError(''); }}>
            {!record && <option value="">Não indicada</option>}
            {journeyStages.map((stage) => <option key={stage}>{stage}</option>)}
          </select></label>
          <p className="contact-note">Informação fictícia para avaliar o design.</p>
          {error && <p role="alert" className="booking-error">{error}</p>}
          <div className="booking-actions"><button type="submit" className="primary-button" disabled={!record || !onSave}><span>Guardar no exemplo</span></button></div>
        </form>
      </div>
    </dialog>
  );
}
