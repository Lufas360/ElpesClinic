// One hook per backend read. Features add theirs here, named after the resource.
import { useQuery } from '@tanstack/react-query';
import { api, unwrap } from './client';
import type { components } from './schema';

export type AppointmentRecord = components['schemas']['Appointment'];

export const queryKeys = {
  me: ['me'] as const,
  appointments: ['appointments'] as const,
};

/** The signed-in staff member (GET /api/v1/me). */
export function useMe() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: () => unwrap(api.GET('/api/v1/me')),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}

/** Appointments overlapping the selected month (GET /api/v1/appointments). */
export function useAppointments(start: string, end: string) {
  return useQuery({
    queryKey: [...queryKeys.appointments, start, end],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/appointments', {
          params: { query: { start, end } },
        }),
      ),
    retry: false,
  });
}
