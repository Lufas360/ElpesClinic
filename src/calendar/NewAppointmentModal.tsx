import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import type { Appointment } from './AppointmentsList';
import { bookingOptions, bookingRequest } from '../api/booking';

interface NewAppointmentModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSave: (appointment: Appointment, calendarId: string, serviceId: string, requestKey: string) => Promise<void> | void;
}

export function NewAppointmentModal({ isOpen, onClose, onSave }: NewAppointmentModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [options, setOptions] = useState<Awaited<ReturnType<typeof bookingOptions>> | null>(null);
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  const submitting = useRef(false);
  const clinicCalendars = options?.calendars.filter((calendar) =>
    calendar.label.normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLocaleLowerCase('pt-PT') === 'clinica') ?? [];
  const defaultCalendar = clinicCalendars.length === 1 ? clinicCalendars[0]
    : options?.calendars.length === 1 ? options.calendars[0] : undefined;

  useEffect(() => {
    if (!isOpen) return;
    let active = true;
    setOptions(null);
    setError('');
    bookingOptions().then((result) => { if (active) setOptions(result); })
      .catch(() => { if (active) setError('Não foi possível carregar calendários e serviços. Feche e tente novamente.'); });
    return () => { active = false; };
  }, [isOpen]);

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
    if (submitting.current) return;
    const dialog = dialogRef.current;
    if (dialog && typeof dialog.close === 'function' && dialog.open) {
      dialog.close();
    } else {
      dialog?.removeAttribute('open');
      onClose();
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const formData = new FormData(form);
    const name = String(formData.get('name') ?? '').trim();
    const date = String(formData.get('date') ?? '');
    const time = String(formData.get('time') ?? '');
    const serviceId = String(formData.get('service') ?? '');
    const calendarId = defaultCalendar?.id ?? '';
    const service = options?.services.find((item) => item.id === serviceId)?.label ?? '';

    if (!name || !date || !time || !service || !calendarId || !options || submitting.current) return;

    const fingerprint = JSON.stringify([name, date, time, serviceId, calendarId]);
    submitting.current = true;
    setPending(true);
    setError('');
    try {
      const request = await bookingRequest(fingerprint, options.staffId);
      await onSave({ date, time, name, service, status: 'Confirmada' }, calendarId, serviceId, request.requestKey);
      request.confirmed();
      form.reset();
      submitting.current = false;
      dismiss();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Não foi possível guardar a consulta.');
    } finally {
      submitting.current = false;
      setPending(false);
    }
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
        <p><small>Hora de Lisboa (Europe/Lisbon). Um novo nome cria um novo contacto; não associa pessoas pelo nome.</small></p>
        {error && <p role="alert">{error}</p>}
        {!options && !error && <p role="status">A carregar calendários e serviços…</p>}

        <form className="form" onSubmit={handleSubmit}>
          <fieldset disabled={pending} className="booking-fields">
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
            <select name="service" required>
              {options?.services.map((service) => <option key={service.id} value={service.id}>{service.label}</option>)}
            </select>
          </label>
          </fieldset>
          {options && (!options.calendars.length || !options.services.length) && <p role="alert">Não existem calendários ou serviços disponíveis para marcar consultas.</p>}
          {options && options.calendars.length > 1 && !defaultCalendar && <p role="alert">Não foi possível identificar o calendário da clínica. Contacte a equipa responsável.</p>}
          <div className="actions">
            <button className="secondary-button" type="button" onClick={dismiss} disabled={pending}>
              <span>Cancelar</span>
            </button>
            <button className="primary-button" type="submit" disabled={pending || !defaultCalendar || !options?.services.length}>
              <span>{pending ? 'A guardar…' : 'Guardar consulta'}</span>
            </button>
          </div>
        </form>
      </div>
    </dialog>
  );
}
