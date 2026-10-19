import { useEffect, useRef, useState } from 'react';
import type { Schemas } from '../api/client';
import { recordAttendance, retryAppointment } from '../api/booking';
import AppointmentDetails from './AppointmentDetails';
import AppointmentChangeForm from './AppointmentChangeForm';
import { appointmentStates, type AppointmentStatus, type DemoAppointment } from './demoAppointments';

const stages: Record<string, string> = { NOVO_CONTACTO: 'Novo contacto', CONTACTADO: 'Contactado', PRIMEIRA_CONSULTA_MARCADA: 'Primeira consulta marcada', REALIZADA: 'Realizada', FALTOU: 'Faltou', DESISTIU: 'Desistiu', EM_TRATAMENTO: 'Em tratamento', CONCLUIDO: 'Concluído' };
const sourceLabels: Record<string, string> = { MANUAL: 'Manual', LANDING_PAGE: 'Página de campanha', WHATSAPP: 'WhatsApp', INSTAGRAM: 'Instagram', FACEBOOK: 'Facebook' };
export default function ConnectedAppointmentDetails({ row, appointment, onClose, refresh }: {
  row: Schemas['Appointment']; appointment: DemoAppointment & { date: string; time: string }; onClose: () => void; refresh: () => Promise<void>;
}) {
  const [modal, setModal] = useState<'reschedule' | 'cancel' | 'contact' | null>(null);
  const trigger = useRef<HTMLElement | null>(null), busy = useRef(false);
  const [pending, setPending] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState('');
  const drafts = useRef({ reschedule: { date: appointment.date, time: appointment.time, reason: '', uncertain: false, version: row.version, duration: Date.parse(row.ends_at) - Date.parse(row.starts_at) }, cancel: { date: '', time: '', reason: '', uncertain: false, version: row.version, duration: 0 } });
  const synced = row.sync_state === 'SYNCED' && !row.has_pending_change;
  const canRetrySync = row.sync_state === 'FAILED' || row.sync_state === 'PENDING';
  const canChange = row.state === 'CONFIRMED' && synced;
  const canAttend = ['CONFIRMED', 'EXPIRED'].includes(row.state) && synced && Date.parse(row.ends_at) <= Date.now();
  const canSelectStatus = canChange || canAttend;
  const disabledStatuses = appointmentStates.filter((status) => {
    if (status === appointment.status) return false;
    if (status === 'Cancelado') return !canChange;
    if (status === 'Compareceu' || status === 'Não compareceu') return !canAttend;
    return true;
  });
  const availability = row.sync_state === 'CONFLICT'
    ? 'Existe um conflito com o Google Calendar. Atualize a agenda antes de fazer outra alteração.'
    : !synced
      ? canRetrySync
        ? 'Esta consulta tem uma sincronização por confirmar. Retome a sincronização antes de fazer outra alteração.'
        : 'Esta consulta aguarda sincronização. Atualize a agenda antes de fazer outra alteração.'
    : row.state === 'CANCELLED'
      ? 'Esta consulta foi cancelada. Já não pode ser reagendada nem ter presença registada.'
      : ['ATTENDED', 'NO_SHOW'].includes(row.state)
        ? 'A presença já foi registada. Esta consulta já não permite outras alterações.'
        : Date.parse(row.ends_at) > Date.now()
          ? 'Pode reagendar ou cancelar agora. A presença fica disponível depois do fim da consulta.'
          : row.state === 'EXPIRED'
            ? 'A consulta terminou. Registe se a pessoa compareceu; uma consulta expirada já não pode ser reagendada.'
            : 'A consulta terminou. Pode reagendar, cancelar ou registar a presença.';
  function open(action: typeof modal, control: HTMLElement) { if (action && action !== 'contact') { const draft = drafts.current[action]; if (!draft.uncertain && draft.version !== row.version) { draft.version = row.version; draft.date = appointment.date; draft.time = appointment.time; draft.duration = Date.parse(row.ends_at) - Date.parse(row.starts_at); } } trigger.current = control; setModal(action); }
  useEffect(() => {
    if (modal !== null) return;
    if (!trigger.current) return;
    // Native dialog.close() restores focus during its cleanup; run after that restoration.
    const timer = window.setTimeout(() => {
      const target = trigger.current;
      const disabled = target instanceof HTMLButtonElement || target instanceof HTMLSelectElement ? target.disabled : false;
      if (target?.isConnected && !disabled) target.focus();
      else document.querySelector<HTMLButtonElement>('#appointment-details header button')?.focus();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [modal]);
  function closeModal() { setModal(null); }
  async function run(operation: () => Promise<Schemas['Appointment']>) {
    if (busy.current) return; busy.current = true; setPending(true); setError(''); setNotice('');
    try { const result = await operation(); if (result.sync_state !== 'SYNCED') throw new Error('A sincronização está por confirmar.'); await refresh(); setNotice('Consulta atualizada.'); }
    catch (failure) { setError(failure instanceof Error ? failure.message : 'Não foi possível guardar.'); await refresh(); }
    finally { busy.current = false; setPending(false); }
  }
  return <>
    <AppointmentDetails appointment={{ ...appointment, origin: sourceLabels[row.contact_source] ?? row.contact_source }} connected onClose={onClose}
      disabledStatuses={disabledStatuses}
      onStatusChange={canSelectStatus && !pending ? (_id, status: AppointmentStatus, control) => {
        trigger.current = control;
        if (status === 'Cancelado') open('cancel', control);
        else if (status === 'Compareceu') void run(() => recordAttendance(row.id, { version: row.version, attended: true }));
        else if (status === 'Não compareceu') void run(() => recordAttendance(row.id, { version: row.version, attended: false }));
      } : undefined}
      onOpenContact={(button) => open('contact', button)} actions={<div className="connected-detail-actions">
        {canRetrySync && <button className="calendar-control" disabled={pending} onClick={(event) => { trigger.current = event.currentTarget; void run(() => retryAppointment(row.id, row.version)); }}>Retomar sincronização</button>}
        <button className="calendar-control" aria-describedby="appointment-action-availability" disabled={!canChange || pending} onClick={(event) => open('reschedule', event.currentTarget)}>Reagendar consulta</button>
        <p id="appointment-action-availability" className="detail-availability">{availability}</p>
        <p className="detail-note">A presença é registada pela equipa. A primeira consulta atualiza a etapa correspondente da jornada.</p>
        {pending && <p role="status">A confirmar…</p>}{error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
      </div>} />
    {(modal === 'reschedule' || modal === 'cancel') && <AppointmentChangeForm key={modal} action={modal} draft={drafts.current[modal]} row={row} onDismiss={closeModal}
      onSaved={async () => { await refresh(); setNotice('Consulta atualizada.'); }} onRefresh={refresh} />}
    {modal === 'contact' && <ContactDialog row={row} onDismiss={closeModal} />}
  </>;
}
function ContactDialog({ row, onDismiss }: { row: Schemas['Appointment']; onDismiss: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { const node = dialog.current; node?.showModal(); return () => node?.close(); }, []);
  return <dialog ref={dialog} className="appointment-dialog frame" aria-labelledby="connected-contact-title" onCancel={(event) => { event.preventDefault(); onDismiss(); }}>
    <div className="booking-inner"><div className="sheet-handle" aria-hidden="true" /><button autoFocus className="booking-close" aria-label="Fechar janela" onClick={onDismiss}>×</button>
      <p className="eyebrow">CONTACTO / AGENDA</p><h2 id="connected-contact-title">{row.contact_name}</h2>
      <p>{row.service_name} · {sourceLabels[row.contact_source] ?? row.contact_source}</p>
      <p>Etapa da jornada: {stages[row.contact_stage ?? ''] ?? row.contact_stage ?? 'Não indicada'}</p>
      <p className="contact-note">Dados guardados no CRM. A presença pode atualizar a etapa da primeira consulta.</p>
      <div className="booking-actions"><button className="secondary-button" onClick={onDismiss}><span>Fechar</span></button></div>
    </div>
  </dialog>;
}
