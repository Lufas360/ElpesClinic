import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';

interface NewAppointmentModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export function NewAppointmentModal({ isOpen, onClose }: NewAppointmentModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [saveError, setSaveError] = useState('');

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (isOpen && !dialog.open) {
      if (typeof dialog.showModal === 'function') dialog.showModal();
      else dialog.setAttribute('open', '');
    } else if (!isOpen && dialog.open) {
      if (typeof dialog.close === 'function') dialog.close();
      else dialog.removeAttribute('open');
    }
  }, [isOpen]);

  function dismiss() {
    const dialog = dialogRef.current;
    if (dialog && typeof dialog.close === 'function' && dialog.open) {
      dialog.close();
    } else {
      dialog?.removeAttribute('open');
      onClose();
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaveError('A agenda real ainda não está ligada. A consulta não foi guardada.');
  }

  return (
    <dialog
      ref={dialogRef}
      className="appointment-dialog"
      aria-labelledby="new-appointment-title"
      onClose={onClose}
      onCancel={(event) => {
        event.preventDefault();
        dismiss();
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) dismiss();
      }}
    >
      <div className="dialog-inner">
        <button className="icon-button dialog-close" type="button" onClick={dismiss} aria-label="Fechar">
          ×
        </button>
        <span className="eyebrow">ELPES CLINIC / AGENDA</span>
        <h2 id="new-appointment-title">Nova consulta</h2>
        <p>Preencha os dados da consulta.</p>

        <form className="form" onSubmit={handleSubmit}>
          <label>
            Nome
            <input autoFocus name="name" autoComplete="off" placeholder="Nome completo" required maxLength={80} />
          </label>
          <div className="form-row">
            <label>
              Data
              <input type="date" name="date" required />
            </label>
            <label>
              Hora
              <input type="time" name="time" required />
            </label>
          </div>
          <label>
            Consulta
            <select name="service" defaultValue="Consulta de avaliação">
              <option>Consulta de avaliação</option>
              <option>Consulta de seguimento</option>
              <option>Primeira consulta</option>
            </select>
          </label>
          <p className="dialog-note">A consulta só será guardada quando a agenda real estiver ligada.</p>
          {saveError && <p className="dialog-error" role="alert">{saveError}</p>}
          <div className="actions">
            <button className="secondary-button" type="button" onClick={dismiss}>
              <span>Cancelar</span>
            </button>
            <button className="primary-button" type="submit">
              <span>Guardar consulta</span>
            </button>
          </div>
        </form>
      </div>
    </dialog>
  );
}
