import { useEffect, useRef, useState } from 'react';
import type { Appointment } from './AppointmentsList';

const stages = [
  ['NOVO_CONTACTO', 'Novo contacto'], ['PENDENCIA', 'Pendência'],
  ['PRIMEIRA_CONSULTA_MARCADA', '1ª consulta marcada'],
  ['FALTOU', 'Faltou à 1ª consulta'], ['REALIZADA', '1ª consulta realizada'], ['DESISTIU', 'Desistiu'],
] as const;
const sources: Record<string, string> = {
  WHATSAPP: 'WhatsApp', INSTAGRAM: 'Instagram', MESSENGER: 'Messenger',
  WEBSITE_FORM: 'Formulário do site', META_LEAD_FORM: 'Formulário Meta',
  LANDING_PAGE: 'Landing page', MANUAL: 'Manual', GT_IMPORT: 'Importação GT',
};

export function AppointmentContactDialog({ appointment, onClose, onSaveStage }: {
  appointment: Appointment; onClose: () => void; onSaveStage: (stage: string) => void;
}) {
  const [stage, setStage] = useState(appointment.contactStage ?? '');
  const dialogRef = useRef<HTMLDialogElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const dialog = dialogRef.current;
    if (dialog && !dialog.open) {
      if (typeof dialog.showModal === 'function') dialog.showModal();
      else dialog.setAttribute('open', '');
    }
    closeRef.current?.focus();
  }, []);

  return <dialog ref={dialogRef} className="appointment-dialog contact-example-dialog" aria-labelledby="appointment-contact-title"
    onClose={onClose} onCancel={(event) => { event.preventDefault(); onClose(); }}
    onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}>
    <div className="dialog-inner">
      <div className="sheet-handle" aria-hidden="true" />
      <button ref={closeRef} type="button" className="icon-button dialog-close" aria-label="Fechar contacto" onClick={onClose}>×</button>
      <span className="eyebrow">CONTACTO / EXEMPLO</span>
      <h2 id="appointment-contact-title">{appointment.name}</h2>
      <p>{appointment.service} · {sources[appointment.contactSource ?? ''] ?? 'Origem não indicada'}</p>
      <form className="form" onSubmit={(event) => {
        event.preventDefault();
        if (!stages.some(([value]) => value === stage)) return;
        onSaveStage(stage);
        onClose();
      }}>
        <label>Etapa da jornada
          <select value={stage} onChange={(event) => setStage(event.target.value)} required>
            {!stages.some(([value]) => value === stage) && <option value={stage} disabled>{stage === 'ACOMPANHAMENTO' ? 'Acompanhamento (etapa atual)' : 'Etapa não indicada'}</option>}
            {stages.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <p>Informação fictícia para avaliar o design.</p>
        <div className="actions"><button type="submit" className="primary-button" disabled={!stages.some(([value]) => value === stage)}><span>Guardar no exemplo</span></button></div>
      </form>
    </div>
  </dialog>;
}
