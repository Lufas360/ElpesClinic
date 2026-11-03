import { useEffect, useRef, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { syncCalendars } from '../api/booking';
import { queryKeys, useAgendaOptions, useAppointments, useExternalEvents, useGoogleConnection, useMe, useReconciliationInventory } from '../api/queries';
import { lisbonInstant } from '../api/booking';
import { ApiError } from '../api/client';
import type { DemoAppointment } from './demoAppointments';
import { appointmentView, stateLabels } from './agendaView';
import CalendarView from './CalendarView';
import AppointmentDetails from './AppointmentDetails';
import ConnectedAppointmentDetails from './ConnectedAppointmentDetails';
import ConnectedBookingForm from './ConnectedBookingForm';
import CalendarConnectionDialog from './CalendarConnectionDialog';
import ReconciliationReviewDialog from './ReconciliationReviewDialog';

const differenceLabels: Record<string, string | undefined> = {
  BACKEND_ONLY: 'Só no backend', GOOGLE_ONLY: 'Só no Google · só leitura',
  UNVERIFIED: 'Por confirmar', MOVED_IN_GOOGLE: 'Alterada no Google',
  CANCELLED_IN_GOOGLE: 'Cancelada no Google', CANCELLED_IN_BACKEND: 'Cancelada no backend',
};

export default function ConnectedAgenda({ query = '' }: { query?: string }) {
  const client = useQueryClient();
  const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Lisbon' }).format(new Date());
  const [month, setMonth] = useState(today.slice(0, 7));
  const [showConnection, setShowConnection] = useState(false);
  const [showReview, setShowReview] = useState(false);
  const [oauthResult] = useState(() => new URLSearchParams(window.location.search).get('google_calendar'));
  const oauthMessage: Record<string, string> = {
    denied: 'A autorização Google foi recusada. Pode tentar ligar novamente.',
    invalid_state: 'A ligação expirou ou não corresponde a esta sessão. Tente ligar novamente.',
    authorization_required: 'A Google não concedeu o acesso necessário. Tente ligar novamente.',
    permissions_missing: 'Faltam permissões necessárias para ler os calendários Google. Volte a ligar e aceite todas as permissões pedidas.',
    offline_access_missing: 'A Google não concedeu acesso contínuo. Volte a ligar a conta para manter os calendários disponíveis.',
    temporarily_unavailable: 'A Google está temporariamente indisponível. Tente novamente mais tarde.',
  };
  const connectionTrigger = useRef<HTMLButtonElement>(null);
  const reviewTrigger = useRef<HTMLButtonElement>(null);
  const start = lisbonInstant(`${month}-01`, '00:00');
  const next = new Date(`${month}-01T12:00:00Z`); next.setUTCMonth(next.getUTCMonth() + 1);
  const end = lisbonInstant(next.toISOString().slice(0, 10), '00:00');
  const appointments = useAppointments(start, end), external = useExternalEvents(start, end), inventory = useReconciliationInventory(start, end), options = useAgendaOptions(), me = useMe();
  const googleConnection = useGoogleConnection();
  const personalConnected = googleConnection.data?.state === 'CONNECTED';
  const reconnectRequired = googleConnection.data?.state === 'RECONNECT_REQUIRED';
  const refresh = () => client.invalidateQueries({ queryKey: queryKeys.agenda });
  const sync = useMutation({ mutationFn: syncCalendars, onSuccess: refresh, retry: false });
  const initialized = useRef(false);
  const draft = useRef<{ fields: FormData | null; locked: boolean; name: string }>({ fields: null, locked: false, name: '' });
  const syncNow = sync.mutate;
  useEffect(() => { if (options.data && (options.data.connection_state !== 'DISCONNECTED' || personalConnected) && me.data && !initialized.current) { initialized.current = true; syncNow(); } }, [options.data, personalConnected, me.data, syncNow]);
  useEffect(() => {
    if (external.data?.personalReconnectRequired) {
      client.invalidateQueries({ queryKey: queryKeys.googleConnection });
    }
  }, [external.data?.personalReconnectRequired, client]);
  const error = appointments.error || external.error || inventory.error || options.error;
  const loading = appointments.isPending || external.isPending || inventory.isPending || options.isPending;
  const connectionError = !!external.data?.clinicAuthorizationRequired || [appointments.error, external.error, inventory.error, options.error, sync.error].some((failure) => failure instanceof ApiError && ['calendar_not_configured', 'calendar_authorization_required'].includes(failure.code));
  const disconnected = options.data?.connection_state === 'DISCONNECTED' || connectionError;
  const clinicIds = new Set(options.data?.calendars.map((calendar) => calendar.id) ?? []);
  const clinicRecords: DemoAppointment[] = (inventory.data?.items ?? []).map((item) => ({
    id: item.appointment_id ?? `external:${item.calendar}:${item.google_event_id}`,
    contact: item.contact_name ?? 'Evento Google', service: item.title,
    startsAt: item.starts_at, durationMinutes: (Date.parse(item.ends_at) - Date.parse(item.starts_at)) / 60000,
    status: item.appointment_state ? stateLabels[item.appointment_state as keyof typeof stateLabels] ?? 'Confirmado' : 'Confirmado',
    syncLabel: differenceLabels[item.status] ? `${differenceLabels[item.status]}${!item.calendar_active ? ' · Calendário inativo' : ''}` : undefined,
    calendar: item.calendar_name,
  }));
  const personalAppointments = (appointments.data ?? []).filter((item) => !item.calendar).map(appointmentView);
  const personalEvents: DemoAppointment[] = (external.data?.events ?? []).filter((item) => !clinicIds.has(item.calendar)).map((item) => ({
    id: `external:${item.calendar}:${item.id}`, contact: 'Evento Google', service: item.title,
    startsAt: item.starts_at, status: 'Confirmado' as const, syncLabel: 'Só leitura · Google',
    calendar: [...(options.data?.calendars ?? []), ...(options.data?.personal_calendars ?? [])].find((calendar) => calendar.id === item.calendar)?.label,
  }));
  const records = [...clinicRecords, ...personalAppointments, ...personalEvents];
  const reviewItems = inventory.data?.items.filter((item) => item.status !== 'MATCHED' && item.status !== 'CANCELLED') ?? [];
  const actionable = !inventory.data?.unavailable_calendars.length && reviewItems.some((item) => item.status === 'GOOGLE_ONLY' || (item.status === 'BACKEND_ONLY' && (item.sync_state === 'SYNCED' || item.sync_state === 'FAILED')));
  return <><CalendarView query={query} today={today} records={records} onMonthChange={setMonth}
    unavailable={loading || !!error || (!!disconnected && !personalConnected)}
    bookingUnavailable={loading || !!appointments.error || !!options.error || (!!disconnected && !personalConnected)}
    banner={<div className="connected-agenda-status">
      {oauthResult && <p role={oauthResult === 'connected' ? 'status' : 'alert'}>{oauthResult === 'connected' ? 'Conta Google ligada. Escolha os calendários que pretende ver.' : oauthMessage[oauthResult] ?? 'Não foi possível concluir a ligação Google. Tente novamente.'}</p>}
      {reconnectRequired && <p role="alert">A ligação Google pessoal perdeu a autorização. Volte a ligar a conta para recuperar os seus calendários.</p>}
      {external.data?.clinicUnavailable && <p role="alert">Não foi possível ler todos os eventos do calendário da clínica. Tente atualizar.</p>}
      {external.data?.personalUnavailable && <p role="alert">Não foi possível ler todos os eventos dos calendários pessoais. Tente atualizar.</p>}
      {!!inventory.data?.unavailable_calendars.length && <p role="alert">Não foi possível confirmar todas as consultas no Google Calendar. Tente atualizar.</p>}
      <p role={error || disconnected ? 'alert' : 'status'}>{disconnected ? personalConnected ? 'Calendário da clínica indisponível. Pode continuar no seu calendário Google pessoal.' : 'Calendário da clínica por configurar ou renovar. Contacte a administração.' : loading ? 'A carregar consultas…' : error ? 'Não foi possível carregar as consultas. Tente atualizar.' : options.data?.integrations === 'fake' ? 'Demonstração · dados guardados no backend.' : personalConnected ? 'Conta Google pessoal ligada · sincronização disponível.' : 'Calendário da clínica · dados guardados.'}</p>
      {actionable && !loading && !error && <button ref={reviewTrigger} type="button" className="secondary-button" onClick={() => setShowReview(true)}><span>Sincronizar consultas</span></button>}
      {options.data && <div className="agenda-connection">
        <span>{options.data.integrations === 'fake' ? 'Ligação pessoal indisponível na demonstração' : personalConnected ? 'Conta Google pessoal ligada' : reconnectRequired ? 'Conta Google pessoal por renovar' : 'Conta Google pessoal por ligar'}</span>
        <button ref={connectionTrigger} type="button" className="calendar-control" onClick={() => setShowConnection(true)}>{options.data.integrations === 'fake' ? 'Como ligar Google Calendar' : personalConnected ? 'Gerir Google Calendar' : reconnectRequired ? 'Voltar a ligar Google Calendar' : 'Ligar Google Calendar'}</button>
      </div>}
      <button className="calendar-control" disabled={sync.isPending} onClick={() => sync.mutate()}>{sync.isPending ? 'A atualizar…' : 'Atualizar agenda'}</button>
      {sync.error && <p role="alert">Não foi possível sincronizar o calendário. {sync.error.message}</p>}
    </div>}
    renderBooking={(dismiss, created) => <ConnectedBookingForm draft={draft.current} today={today} onDismiss={dismiss} onCreated={async (date) => { created(date); await refresh(); }} />}
    renderDetails={(appointment, close) => { const row = appointments.data?.find((item) => item.id === appointment.id); const clinicItem = inventory.data?.items.find((item) => item.appointment_id === appointment.id); const canRecover = clinicItem?.status === 'BACKEND_ONLY' && (row?.sync_state === 'FAILED' || row?.sync_state === 'PENDING'); return row && (!clinicItem || clinicItem.status === 'MATCHED' || canRecover) ? <ConnectedAppointmentDetails key={row.id} row={row} appointment={appointment} onClose={close} refresh={refresh} /> : <AppointmentDetails appointment={appointment} onClose={close} connected />; }}
  />{showConnection && <CalendarConnectionDialog demonstration={options.data?.integrations === 'fake'} connected={personalConnected} reconnectRequired={reconnectRequired} onDismiss={() => { setShowConnection(false); connectionTrigger.current?.focus(); }} />}
  {showReview && <ReconciliationReviewDialog items={reviewItems} contacts={options.data?.contacts ?? []} calendars={options.data?.calendars ?? []} onSaved={refresh} onDismiss={() => { setShowReview(false); reviewTrigger.current?.focus(); }} />}</>;
}
