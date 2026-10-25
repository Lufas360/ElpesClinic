import { useEffect, useRef, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { syncCalendars } from '../api/booking';
import { queryKeys, useAgendaOptions, useAppointments, useExternalEvents, useGoogleConnection, useMe } from '../api/queries';
import { lisbonInstant } from '../api/booking';
import { ApiError } from '../api/client';
import type { DemoAppointment } from './demoAppointments';
import { appointmentView } from './agendaView';
import CalendarView from './CalendarView';
import AppointmentDetails from './AppointmentDetails';
import ConnectedAppointmentDetails from './ConnectedAppointmentDetails';
import ConnectedBookingForm from './ConnectedBookingForm';
import CalendarConnectionDialog from './CalendarConnectionDialog';

export default function ConnectedAgenda({ query = '' }: { query?: string }) {
  const client = useQueryClient();
  const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Lisbon' }).format(new Date());
  const [month, setMonth] = useState(today.slice(0, 7));
  const [showConnection, setShowConnection] = useState(false);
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
  const start = lisbonInstant(`${month}-01`, '00:00');
  const next = new Date(`${month}-01T12:00:00Z`); next.setUTCMonth(next.getUTCMonth() + 1);
  const end = lisbonInstant(next.toISOString().slice(0, 10), '00:00');
  const appointments = useAppointments(start, end), external = useExternalEvents(start, end), options = useAgendaOptions(), me = useMe();
  const googleConnection = useGoogleConnection();
  const personalConnected = googleConnection.data?.state === 'CONNECTED';
  const reconnectRequired = googleConnection.data?.state === 'RECONNECT_REQUIRED';
  const refresh = () => client.invalidateQueries({ queryKey: queryKeys.agenda });
  const sync = useMutation({ mutationFn: syncCalendars, onSuccess: refresh, retry: false });
  const initialized = useRef(false);
  const draft = useRef<{ fields: FormData | null; locked: boolean; name: string }>({ fields: null, locked: false, name: '' });
  const syncNow = sync.mutate;
  useEffect(() => { if (options.data && options.data.connection_state !== 'DISCONNECTED' && me.data && !initialized.current) { initialized.current = true; syncNow(); } }, [options.data, me.data, syncNow]);
  useEffect(() => {
    if (external.data?.personalReconnectRequired) {
      client.invalidateQueries({ queryKey: queryKeys.googleConnection });
    }
  }, [external.data?.personalReconnectRequired, client]);
  const error = appointments.error || external.error || options.error;
  const loading = appointments.isPending || external.isPending || options.isPending;
  const connectionError = !!external.data?.clinicAuthorizationRequired || [appointments.error, external.error, options.error, sync.error].some((failure) => failure instanceof ApiError && ['calendar_not_configured', 'calendar_authorization_required'].includes(failure.code));
  const disconnected = options.data?.connection_state === 'DISCONNECTED' || connectionError;
  const records: DemoAppointment[] = [...(appointments.data ?? []).map(appointmentView), ...(external.data?.events ?? []).map((item) => ({
    id: `external:${item.calendar}:${item.id}`, contact: 'Evento Google', service: item.title,
    startsAt: item.starts_at, status: 'Confirmado' as const, syncLabel: 'Só leitura · Google',
    calendar: [...(options.data?.calendars ?? []), ...(options.data?.personal_calendars ?? [])].find((calendar) => calendar.id === item.calendar)?.label,
  }))];
  return <><CalendarView query={query} today={today} records={records} onMonthChange={setMonth}
    unavailable={loading || !!error || (!!disconnected && !personalConnected)}
    bookingUnavailable={loading || !!appointments.error || !!options.error || !!disconnected}
    banner={<div className="connected-agenda-status">
      {oauthResult && <p role={oauthResult === 'connected' ? 'status' : 'alert'}>{oauthResult === 'connected' ? 'Conta Google ligada. Escolha os calendários que pretende ver.' : oauthMessage[oauthResult] ?? 'Não foi possível concluir a ligação Google. Tente novamente.'}</p>}
      {reconnectRequired && <p role="alert">A ligação Google pessoal perdeu a autorização. Volte a ligar a conta para recuperar os seus calendários.</p>}
      {external.data?.clinicUnavailable && <p role="alert">Não foi possível ler todos os eventos do calendário da clínica. Tente atualizar.</p>}
      {external.data?.personalUnavailable && <p role="alert">Não foi possível ler todos os eventos dos calendários pessoais. Tente atualizar.</p>}
      <p role={error || disconnected ? 'alert' : 'status'}>{disconnected ? 'Calendário da clínica por configurar ou renovar. Contacte a administração.' : loading ? 'A carregar consultas…' : error ? 'Não foi possível carregar as consultas. Tente atualizar.' : options.data?.integrations === 'fake' ? 'Demonstração · dados guardados no backend.' : 'Calendário da clínica · dados guardados.'}</p>
      {options.data && <div className="agenda-connection">
        <span>{options.data.integrations === 'fake' ? 'Ligação pessoal indisponível na demonstração' : personalConnected ? 'Conta Google pessoal ligada' : reconnectRequired ? 'Conta Google pessoal por renovar' : 'Conta Google pessoal por ligar'}</span>
        <button ref={connectionTrigger} type="button" className="calendar-control" onClick={() => setShowConnection(true)}>{options.data.integrations === 'fake' ? 'Como ligar Google Calendar' : personalConnected ? 'Gerir Google Calendar' : reconnectRequired ? 'Voltar a ligar Google Calendar' : 'Ligar Google Calendar'}</button>
      </div>}
      <button className="calendar-control" disabled={sync.isPending} onClick={() => sync.mutate()}>{sync.isPending ? 'A atualizar…' : 'Atualizar agenda'}</button>
      {sync.error && <p role="alert">Não foi possível sincronizar o calendário. {sync.error.message}</p>}
    </div>}
    renderBooking={(dismiss, created) => <ConnectedBookingForm draft={draft.current} onDismiss={dismiss} onCreated={async (date) => { created(date); await refresh(); }} />}
    renderDetails={(appointment, close) => { const row = appointments.data?.find((item) => item.id === appointment.id); return row ? <ConnectedAppointmentDetails key={row.id} row={row} appointment={appointment} onClose={close} refresh={refresh} /> : <AppointmentDetails appointment={appointment} onClose={close} connected />; }}
  />{showConnection && <CalendarConnectionDialog demonstration={options.data?.integrations === 'fake'} connected={personalConnected} reconnectRequired={reconnectRequired} onDismiss={() => { setShowConnection(false); connectionTrigger.current?.focus(); }} />}</>;
}
