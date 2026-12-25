import { useEffect, useRef, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { syncCalendars, syncPersonalCalendars } from '../api/booking';
import { queryKeys, useAgendaOptions, useAppointments, useExternalEvents, useGoogleConnection, useMe, usePersonalReconciliationInventory, useReconciliationInventory } from '../api/queries';
import { lisbonInstant } from '../api/booking';
import { ApiError } from '../api/client';
import type { Link } from '../ui/links';
import { Refused, refusalOf } from '../ui/refusal';
import { lisbonDay } from '../ui/time';
import type { DemoAppointment } from './demoAppointments';
import { appointmentView, stateLabels } from './agendaView';
import CalendarView from './CalendarView';
import AppointmentDetails from './AppointmentDetails';
import ConnectedAppointmentDetails from './ConnectedAppointmentDetails';
import ConnectedBookingForm from './ConnectedBookingForm';
import CalendarConnectionDialog from './CalendarConnectionDialog';
import ReconciliationReviewDialog, { type Item as ReviewItem } from './ReconciliationReviewDialog';

const differenceLabels: Record<string, string | undefined> = {
  BACKEND_ONLY: 'Só no backend', GOOGLE_ONLY: 'Só no Google · só leitura',
  UNVERIFIED: 'Por confirmar', MOVED_IN_GOOGLE: 'Alterada no Google',
  CANCELLED_IN_GOOGLE: 'Cancelada no Google', CANCELLED_IN_BACKEND: 'Cancelada no backend',
};

export default function ConnectedAgenda({ query = '', opens }: { query?: string; opens?: Link }) {
  const client = useQueryClient();
  const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Lisbon' }).format(new Date());
  const [month, setMonth] = useState(opens?.month ?? today.slice(0, 7));
  const [showConnection, setShowConnection] = useState(false);
  const [showReview, setShowReview] = useState(false);
  const [clinicSyncFailed, setClinicSyncFailed] = useState(false);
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
  const personalInventory = usePersonalReconciliationInventory(start, end, personalConnected);
  const refresh = () => client.invalidateQueries({ queryKey: queryKeys.agenda });
  const sync = useMutation({ mutationFn: async () => {
    if (!personalConnected) { setClinicSyncFailed(false); await syncCalendars(); return; }
    const [personal, clinic] = await Promise.allSettled([syncPersonalCalendars(), syncCalendars()]);
    setClinicSyncFailed(clinic.status === 'rejected');
    if (personal.status === 'rejected') throw personal.reason;
  }, onSettled: refresh, retry: false });
  const initialized = useRef(false);
  const draft = useRef<{ fields: FormData | null; locked: boolean; name: string }>({ fields: null, locked: false, name: '' });
  const syncNow = sync.mutate;
  useEffect(() => { if (!googleConnection.isPending && options.data && (options.data.connection_state !== 'DISCONNECTED' || personalConnected) && me.data && !initialized.current) { initialized.current = true; syncNow(); } }, [googleConnection.isPending, options.data, personalConnected, me.data, syncNow]);
  useEffect(() => {
    if (external.data?.personalReconnectRequired || personalInventory.data?.reconnect_required) {
      client.invalidateQueries({ queryKey: queryKeys.googleConnection });
    }
  }, [external.data?.personalReconnectRequired, personalInventory.data?.reconnect_required, client]);
  // What colleagues book is in our own rows first. The calendar is drawn from what Google says about
  // them, so that is asked again, but only when a row changed.
  const rows = appointments.data?.map(({ id, version, sync_state }) => `${id} ${version} ${sync_state}`).join();
  const drawn = useRef<{ start?: string; rows?: string }>({});
  useEffect(() => {
    if (rows === undefined) return;
    const before = drawn.current;
    drawn.current = { start, rows };
    if (before.start === start && before.rows !== rows) {
      void client.invalidateQueries({ queryKey: queryKeys.agenda, predicate: ({ queryKey }) => queryKey[1] !== 'appointments' }, { cancelRefetch: false });
    }
  }, [rows, start, client]);
  const error = appointments.error || external.error || options.error;
  const refusal = [appointments, external, options].map(refusalOf).find(Boolean);
  const loading = appointments.isPending || external.isPending || options.isPending || (personalConnected && personalInventory.isPending);
  const connectionError = !!external.data?.clinicAuthorizationRequired || [appointments.error, external.error, inventory.error, options.error, sync.error].some((failure) => failure instanceof ApiError && ['calendar_not_configured', 'calendar_authorization_required'].includes(failure.code));
  const disconnected = options.data?.connection_state === 'DISCONNECTED' || connectionError;
  const clinicIssue = !!(external.data?.clinicAuthorizationRequired || external.data?.clinicUnavailable || inventory.data?.unavailable_calendars.length || inventory.error || clinicSyncFailed || options.data?.connection_state === 'DISCONNECTED');
  const clinicIds = new Set(options.data?.calendars.map((calendar) => calendar.id) ?? []);
  // Our own rows know first what somebody is called now, or who they were merged with.
  const nameOf = new Map(appointments.data?.map((row) => [row.id, row.contact_name]));
  const clinicRecords: DemoAppointment[] = (inventory.data?.items ?? []).map((item) => ({
    id: item.appointment_id ?? `external:${item.calendar}:${item.google_event_id}`,
    contact: nameOf.get(item.appointment_id ?? '') ?? item.contact_name ?? 'Evento Google', service: item.title,
    startsAt: item.starts_at, durationMinutes: (Date.parse(item.ends_at) - Date.parse(item.starts_at)) / 60000,
    status: item.appointment_state ? stateLabels[item.appointment_state as keyof typeof stateLabels] ?? 'Confirmado' : 'Confirmado',
    syncLabel: differenceLabels[item.status] ? `${differenceLabels[item.status]}${!item.calendar_active ? ' · Calendário inativo' : ''}` : undefined,
    calendar: item.calendar_name,
  }));
  const personalAppointments = (appointments.data ?? []).filter((item) => !item.calendar).map(appointmentView);
  const personalEvents: DemoAppointment[] = (external.data?.events ?? []).filter((item) => !clinicIds.has(item.calendar)).map((item) => ({
    id: `external:${item.calendar}:${item.id}`, contact: 'Evento Google', service: item.title,
    startsAt: item.starts_at, durationMinutes: (Date.parse(item.ends_at) - Date.parse(item.starts_at)) / 60000,
    status: 'Confirmado' as const, syncLabel: 'Só leitura · Google',
    calendar: [...(options.data?.calendars ?? []), ...(options.data?.personal_calendars ?? [])].find((calendar) => calendar.id === item.calendar)?.label,
  }));
  const records = [...clinicRecords, ...personalAppointments, ...personalEvents];
  const clinicReviewItems = inventory.data?.unavailable_calendars.length || inventory.error ? [] : inventory.data?.items.filter((item) => item.status !== 'MATCHED' && item.status !== 'CANCELLED') ?? [];
  const verifiedPersonalItems = personalConnected && personalInventory.isSuccess && !personalInventory.isFetching && !personalInventory.data.reconnect_required ? personalInventory.data.items : [];
  const personalReviewItems: ReviewItem[] = verifiedPersonalItems.map((item) => ({
    ...item, source: 'personal', appointment_id: null, appointment_version: null,
    calendar_active: true, pending_export_target: null, appointment_state: null,
    sync_state: null, contact_name: null,
  }));
  const reviewItems: ReviewItem[] = [...clinicReviewItems, ...personalReviewItems];
  const actionable = reviewItems.some((item) => item.status === 'GOOGLE_ONLY' || (item.status === 'BACKEND_ONLY' && (item.sync_state === 'SYNCED' || item.sync_state === 'FAILED')));
  // The dialogs give the focus back to what had it. Safari doesn't focus a button that is clicked, and
  // the second one may be a new one by then.
  useEffect(() => showConnection ? () => connectionTrigger.current?.focus() : undefined, [showConnection]);
  useEffect(() => showReview ? () => reviewTrigger.current?.focus() : undefined, [showReview]);
  return <Refused.Provider value={refusal}><CalendarView query={query} opens={opens} today={today} records={records} onMonthChange={setMonth}
    unavailable={loading || !inventory.isSuccess || !!error || (!!disconnected && !personalConnected)}
    bookingUnavailable={loading || !!appointments.error || !!options.error || (!!disconnected && !personalConnected)}
    banner={<div className="connected-agenda-status">
      <div className="agenda-notices">{!refusal && <>
      {oauthResult && <p role={oauthResult === 'connected' ? 'status' : 'alert'}>{oauthResult === 'connected' ? 'Conta Google ligada. Escolha os calendários que pretende ver.' : oauthMessage[oauthResult] ?? 'Não foi possível concluir a ligação Google. Tente novamente.'}</p>}
      {reconnectRequired && <p role="alert">A ligação Google pessoal perdeu a autorização. Volte a ligar a conta para recuperar os seus calendários.</p>}
      {external.data?.clinicUnavailable && !personalConnected && <p role="alert">Não foi possível ler todos os eventos do calendário da clínica. Tente atualizar.</p>}
      {external.data?.personalUnavailable && <p role="alert">Não foi possível ler todos os eventos dos calendários pessoais. Tente atualizar.</p>}
      {!!inventory.data?.unavailable_calendars.length && !personalConnected && <p role="alert">Não foi possível confirmar as consultas da clínica no Google Calendar. Tente atualizar.</p>}
      {inventory.error && !personalConnected && <p role="alert">Não foi possível confirmar as consultas da clínica no Google Calendar. Tente atualizar.</p>}
      {!!personalInventory.data?.unavailable_calendars.length && <p role="alert">Não foi possível confirmar todos os calendários pessoais. Pode rever os eventos disponíveis.</p>}
      {personalInventory.error && <p role="alert">Não foi possível confirmar os eventos do Google Calendar pessoal. Tente atualizar.</p>}
      {clinicSyncFailed && !personalConnected && <p role="alert">Não foi possível atualizar o calendário da clínica.</p>}
      {personalConnected && clinicIssue && <p role="alert">Calendário da clínica indisponível. O calendário Google pessoal continua disponível.</p>}
      {sync.error && <p role="alert">Não foi possível atualizar {personalConnected ? 'o calendário Google pessoal' : 'o calendário da clínica'}. {sync.error.message}</p>}
      </>}</div>
      <div className="agenda-sync-row">
      {!refusal && <p role={error || (disconnected && !personalConnected) ? 'alert' : 'status'}>{disconnected && !personalConnected ? 'Calendário da clínica por configurar ou renovar. Contacte a administração.' : loading ? 'A carregar consultas…' : error ? 'Não foi possível carregar as consultas. Tente atualizar.' : options.data?.integrations === 'fake' ? 'Demonstração · dados guardados no backend.' : personalConnected ? 'Conta Google pessoal ligada · sincronização disponível.' : 'Calendário da clínica · dados guardados.'}</p>}
      {actionable && !loading && !error && <button ref={reviewTrigger} type="button" className="secondary-button" onClick={() => setShowReview(true)}><span>Sincronizar consultas</span></button>}
      </div>
      <div className="agenda-connection">
        {options.data && <>
        <span>{options.data.integrations === 'fake' ? 'Ligação pessoal indisponível na demonstração' : personalConnected ? 'Conta Google pessoal ligada' : reconnectRequired ? 'Conta Google pessoal por renovar' : 'Conta Google pessoal por ligar'}</span>
        <button ref={connectionTrigger} type="button" className="calendar-control" onClick={() => setShowConnection(true)}>{options.data.integrations === 'fake' ? 'Como ligar Google Calendar' : personalConnected ? 'Gerir Google Calendar' : reconnectRequired ? 'Voltar a ligar Google Calendar' : 'Ligar Google Calendar'}</button>
        </>}
        <button className="calendar-control" disabled={sync.isPending} onClick={() => sync.mutate()}>{sync.isPending ? 'A atualizar…' : 'Atualizar agenda'}</button>
      </div>
    </div>}
    renderBooking={(dismiss, created) => <ConnectedBookingForm draft={draft.current} today={today} onDismiss={dismiss} onCreated={async ({ starts_at }) => { created(lisbonDay(Date.parse(starts_at))); await refresh(); }} />}
    renderDetails={(appointment, close) => { const row = appointments.data?.find((item) => item.id === appointment.id); const clinicItem = inventory.data?.items.find((item) => item.appointment_id === appointment.id); const canRecover = clinicItem?.status === 'BACKEND_ONLY' && (row?.sync_state === 'FAILED' || row?.sync_state === 'PENDING'); return row && (!clinicItem || clinicItem.status === 'MATCHED' || canRecover) ? <ConnectedAppointmentDetails key={row.id} row={row} appointment={appointment} onClose={close} refresh={refresh} /> : <AppointmentDetails appointment={appointment} onClose={close} connected />; }}
  />{showConnection && <CalendarConnectionDialog demonstration={options.data?.integrations === 'fake'} connected={personalConnected} reconnectRequired={reconnectRequired} onDismiss={() => setShowConnection(false)} />}
  {showReview && <ReconciliationReviewDialog items={reviewItems} contacts={options.data?.contacts ?? []} calendars={options.data?.calendars ?? []} onSaved={refresh} onDismiss={() => setShowReview(false)} />}</Refused.Provider>;
}
