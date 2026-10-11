import { useEffect, useRef } from 'react';
import './appointment-form.css';

export default function AppointmentForm({ onDismiss }: { onDismiss: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const name = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    name.current?.focus();
    return () => element?.close();
  }, []);

  function dismiss() {
    dialog.current?.close();
    onDismiss();
  }

  return (
    <dialog ref={dialog} className="appointment-dialog frame" aria-labelledby="booking-title"
      onCancel={(event) => { event.preventDefault(); dismiss(); }}
      onClick={(event) => {
        if (event.target !== event.currentTarget) return;
        const rect = event.currentTarget.getBoundingClientRect();
        if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dismiss();
      }}>
      <div className="booking-inner">
        <div className="sheet-handle" aria-hidden="true" />
        <button type="button" className="booking-close" aria-label="Fechar janela" onClick={dismiss}>×</button>
        <p className="eyebrow">ELPES CLINIC / EXEMPLO</p>
        <h2 id="booking-title">Nova consulta</h2>
        <p>Experimente o formulário com dados fictícios.</p>
        <form className="booking-form" onSubmit={(event) => event.preventDefault()}>
          <label>Nome<input ref={name} name="name" required maxLength={80} autoComplete="off" placeholder="Nome de demonstração" /></label>
          <div className="booking-row">
            <label>Data<input name="date" type="date" defaultValue="2026-09-24" required /></label>
            <label>Hora<input name="time" type="time" defaultValue="15:00" required /></label>
          </div>
          <label>Consulta<select name="service"><option>Consulta de avaliação</option><option>Consulta de seguimento</option></select></label>
          <p className="booking-note">Guardado apenas nesta sessão de demonstração. · Europe/Lisbon</p>
          <div className="booking-actions">
            <button type="button" className="secondary-button" onClick={dismiss}><span>Cancelar</span></button>
            <button type="submit" className="primary-button" disabled><span>Guardar no exemplo</span></button>
          </div>
        </form>
      </div>
    </dialog>
  );
}
