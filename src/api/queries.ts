// One hook per backend read. Features add theirs here, named after the resource.
import { useQuery } from '@tanstack/react-query';
import { api, unwrap } from './client';

export const queryKeys = {
  me: ['me'] as const,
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
