import { useEffect, useRef, useState } from 'react';
import type { DemoAppointment } from './demoAppointments';
import { parseLisbonTime } from './lisbonTime';
import './appointment-form.css';

export default function AppointmentForm({ onDismiss, onCreate }: { onDismiss: () => void; onCreate: (appointment: DemoAppointment, date: string) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const name = useRef<HTMLInputElement>(null);
  const submitted = useRef(false);
  const [error, setError] = useState<{ field: string; message: string } | null>(null);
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

  function invalid(field: string, message: string) {
    setError({ field, message });
    (dialog.current?.querySelector(`[name="${field}"]`) as HTMLElement | null)?.focus();
  }
  function validation(field: string) {
    return { 'aria-invalid': error?.field === field || undefined, 'aria-describedby': error?.field === field ? 'booking-error' : undefined };
  }
  function fieldError(field: string) {
    return error?.field === field ? <p id="booking-error" className="booking-error" role="alert">{error.message}</p> : null;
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
        <form className="booking-form" noValidate onSubmit={(event) => {
          event.preventDefault();
          if (submitted.current) return;
          const data = new FormData(event.currentTarget);
          const contact = String(data.get('name') ?? '').trim();
          if (!contact || contact.length > 80) return invalid('name', 'Introduza um nome com 1 a 80 caracteres.');
          const date = String(data.get('date') ?? '');
          const result = parseLisbonTime(date, String(data.get('time') ?? ''));
          if ('error' in result) return result.error === 'date'
            ? invalid('date', 'Introduza uma data válida.')
            : invalid('time', result.error === 'transition' ? 'Esta hora não existe ou repete-se em Lisboa. Escolha outra hora.' : 'Introduza uma hora válida, com horas e minutos.');
          const service = String(data.get('service') ?? '');
          if (!['Consulta de avaliação', 'Consulta de seguimento'].includes(service)) return invalid('service', 'Escolha uma consulta disponível.');
          submitted.current = true;
          onCreate({ id: `demo-${crypto.randomUUID()}`, contact, service, startsAt: result.startsAt, status: 'Confirmado' }, date);
          dismiss();
        }}>
          <div><label>Nome<input ref={name} {...validation('name')} name="name" required maxLength={80} autoComplete="off" placeholder="Nome de demonstração" /></label>{fieldError('name')}</div>
          <div className="booking-row">
            <div><label>Data<input {...validation('date')} name="date" type="date" defaultValue="2026-09-24" required /></label>{fieldError('date')}</div>
            <div><label>Hora<input {...validation('time')} name="time" type="time" defaultValue="15:00" required /></label>{fieldError('time')}</div>
          </div>
          <div><label>Consulta<select {...validation('service')} name="service"><option>Consulta de avaliação</option><option>Consulta de seguimento</option></select></label>{fieldError('service')}</div>
          <p className="booking-note">Guardado apenas nesta sessão de demonstração. · Europe/Lisbon</p>
          <div className="booking-actions">
            <button type="button" className="secondary-button" onClick={dismiss}><span>Cancelar</span></button>
            <button type="submit" className="primary-button"><span>Guardar no exemplo</span></button>
          </div>
        </form>
      </div>
    </dialog>
  );
}
