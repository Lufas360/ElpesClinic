// One hook per backend read. Features add theirs here, named after the resource.
import { useQuery } from '@tanstack/react-query';
import { api, unwrap } from './client';

export const queryKeys = {
  me: ['me'] as const,
  agenda: ['agenda'] as const,
  googleConnection: ['google-connection'] as const,
};

export function useGoogleConnection() {
  return useQuery({ queryKey: queryKeys.googleConnection,
    queryFn: () => unwrap(api.GET('/api/v1/google-calendar/connection')), retry: false });
}

/** The signed-in staff member (GET /api/v1/me). */
export function useMe() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: () => unwrap(api.GET('/api/v1/me')),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}

export function useAgendaOptions() {
  return useQuery({ queryKey: [...queryKeys.agenda, 'options'], queryFn: () => unwrap(api.GET('/api/v1/agenda/options')), retry: false });
}
export function useAppointments(start: string, end: string) {
  return useQuery({ queryKey: [...queryKeys.agenda, 'appointments', start, end],
    queryFn: () => unwrap(api.GET('/api/v1/appointments', { params: { query: { start, end } } })), retry: false });
}
export function useReconciliationInventory(start: string, end: string) {
  return useQuery({ queryKey: [...queryKeys.agenda, 'reconciliation', start, end],
    queryFn: () => unwrap(api.GET('/api/v1/appointments/reconciliation', { params: { query: { start, end } } })), retry: false });
}
export function usePersonalReconciliationInventory(start: string, end: string, enabled: boolean) {
  return useQuery({ queryKey: [...queryKeys.agenda, 'personal-reconciliation', start, end],
    queryFn: () => unwrap(api.GET('/api/v1/appointments/reconciliation/personal', { params: { query: { start, end } } })),
    enabled, retry: false });
}
export function useExternalEvents(start: string, end: string) {
  return useQuery({ queryKey: [...queryKeys.agenda, 'external', start, end],
    queryFn: async () => {
      const call = await api.GET('/api/v1/calendar-events', { params: { query: { start, end } } });
      return {
        events: await unwrap(Promise.resolve(call)),
        clinicAuthorizationRequired: call.response.headers.get('X-Clinic-Calendar-Status') === 'authorization_required',
        clinicUnavailable: call.response.headers.get('X-Clinic-Calendar-Status') === 'unavailable',
        personalReconnectRequired: call.response.headers.get('X-Personal-Calendar-Status') === 'reconnect_required',
        personalUnavailable: call.response.headers.get('X-Personal-Calendar-Status') === 'unavailable',
      };
    }, retry: false });
}
